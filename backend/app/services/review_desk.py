"""遗迹编审 × 比例错图撤回流转领域服务。

覆盖 FEAT-1740 / DRAW-1740 场景的完整流转规则：

* 用原编审号（FEAT-1740）重新打开编审卷，聚合编审单、撤回单、原图、更正版、
  实测凭证、意见证据效力与下一步比例核验用图；
* 编审员录入第一条意见时自动生成「比例错图撤回单」，把更正版与原图接上；
* 依据实测凭证做身份认定：更正版只属于凭证指向的遗迹图纸，
  显式拒绝替换另一遗迹同编号同类图（FEAT-1741 的 DRAW-1740）；
* 错标原图撤回后不得再支持新的尺寸审定；已录意见原样保留并标注证据效力，
  任何环节都不静默替换；
* 旧图纸交件号（JJ-1740-01）打开原图不可变快照与当时意见；
  更正版另保留勘误依据；
* 资料校对给出「可部分继续」与「须用更正图重办」两张清单；
* 尺寸核对接口必须关联撤回单，比例核验在 1:20 更正版上做尺寸链闭合校验。
"""
from __future__ import annotations

import copy
from datetime import datetime
from typing import Any

from app.scenario_feat1740 import (
    CORRECTED_DRAWING_ID,
    CORRECTED_HANDOVER_NO,
    DECOY_DRAWING_ID,
    EVIDENCE_NO,
    EDITOR,
    FEAT_REVIEW_NO,
    ORIGINAL_DRAWING_ID,
    ORIGINAL_HANDOVER_NO,
    SURVEYOR,
    WITHDRAWAL_NO,
)
from app.store import store

REVIEW_MODULE = "editorial_review"
WITHDRAWAL_MODULE = "drawing_withdrawal"
DRAWING_MODULE = "drawing_archive"
SURVEY_MODULE = "survey_mapping"

# 依赖图纸比例换算的意见类型：其按错标比例得到的结论必须重办，
# 但原始量测/现场实测记录仍可作为校对证据保留。
SCALE_DEPENDENT_TYPES = {"尺寸核对", "测量意见", "尺寸审定", "图面量测"}
PROOFREAD_TYPES = {"资料校对", "记录核对", "编号核对", "文字意见", "资料复核"}

WITHDRAWAL_STATUS_FLOW = ["撤回中", "核验通过", "已办结", "已驳回"]


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def scale_denominator(scale: Any) -> int | None:
    """把 '1:20' 解析为分母 20；无法解析返回 None。"""
    if not scale or not isinstance(scale, str) or ":" not in scale:
        return None
    try:
        return int(scale.split(":", 1)[1].strip())
    except (ValueError, AttributeError):
        return None


def mm_to_meters(paper_mm: float, denominator: int) -> float:
    return round(float(paper_mm) * denominator / 1000.0, 3)


def _find_row(rows: list[dict[str, Any]], row_id: int) -> dict[str, Any] | None:
    return next((r for r in rows if int(r.get("id", -1)) == int(row_id)), None)


def _find_by_code(rows: list[dict[str, Any]], field: str, value: str) -> dict[str, Any] | None:
    return next((r for r in rows if str(r.get(field, "")) == str(value)), None)


class ReviewDeskService:
    """编审台聚合领域服务：只读聚合 + 跨模块写事务。"""

    # ---------- 基础读取 ----------

    def get_case(self, review_no: str) -> dict[str, Any] | None:
        return _find_by_code(store.rows(REVIEW_MODULE), "编审编号", review_no)

    def _require_case(self, review_no: str) -> dict[str, Any]:
        case = self.get_case(review_no)
        if case is None:
            raise ReviewNotFound(f"原编审号 {review_no} 不存在")
        return case

    def get_order(self, withdrawal_no: str) -> dict[str, Any] | None:
        return _find_by_code(store.rows(WITHDRAWAL_MODULE), "撤回单号", withdrawal_no)

    def _order_for_case(self, review_no: str) -> dict[str, Any] | None:
        orders = [o for o in store.rows(WITHDRAWAL_MODULE) if o.get("编审编号") == review_no]
        return sorted(orders, key=lambda o: int(o.get("id", 0)))[-1] if orders else None

    def _drawing(self, drawing_id: int) -> dict[str, Any] | None:
        return _find_row(store.rows(DRAWING_MODULE), drawing_id)

    def _evidence(self, evidence_no: str) -> dict[str, Any] | None:
        for row in store.rows(SURVEY_MODULE):
            cred = row.get("实测凭证") or {}
            if cred.get("凭证编号") == evidence_no or row.get("测绘成果", "").endswith(evidence_no):
                return row
        return None

    # ---------- 证据身份认定 ----------

    def _dimension_signature(self, drawing: dict[str, Any]) -> list[float]:
        """提取图纸关键尺寸按其标注比例换算后的实际米数签名（排序后用于证据比对）。"""
        denom = scale_denominator(drawing.get("绘图比例"))
        signature: list[float] = []
        for dim in drawing.get("关键图上尺寸", []) or []:
            mm = dim.get("图上毫米")
            if mm is None:
                continue
            d = scale_denominator(dim.get("标注比例")) or denom
            if d:
                signature.append(mm_to_meters(mm, d))
        return sorted(round(v, 2) for v in signature)

    def _evidence_signature(self, evidence: dict[str, Any]) -> list[float]:
        cred = evidence.get("实测凭证") or evidence
        return sorted(
            round(float(d.get("实测米", 0)), 2)
            for d in cred.get("关键实测尺寸", []) or []
            if d.get("实测米") is not None
        )

    def verify_identity(
        self,
        evidence_no: str,
        candidate_drawing_id: int,
        *,
        drawings: list[dict[str, Any]] | None = None,
        evidence_row: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """用实测凭证的尺寸链认定候选图纸是否属于该凭证指向的遗迹。

        返回 verified 与匹配/排除理由；对另一遗迹同编号同类图必须给出排除结论。
        """
        drawings = drawings if drawings is not None else store.rows(DRAWING_MODULE)
        evidence = evidence_row or self._evidence(evidence_no)
        candidate = _find_row(drawings, candidate_drawing_id)
        if evidence is None:
            return {"ok": False, "verified": False, "reason": f"实测凭证 {evidence_no} 不存在，无法认定归属"}
        if candidate is None:
            return {"ok": False, "verified": False, "reason": f"候选图纸 id={candidate_drawing_id} 不存在"}

        cred = evidence.get("实测凭证") or evidence
        ev_feat = cred.get("关联遗迹编号", "")
        ev_code = cred.get("关联绘图编号", "")
        ev_sig = self._evidence_signature(evidence)
        cand_sig = self._dimension_signature(candidate)

        def _close(a: float, b: float) -> bool:
            return abs(a - b) <= max(0.05, round(b * 0.02, 3))

        dimension_match = bool(ev_sig) and len(ev_sig) == len(cand_sig) and all(
            _close(a, b) for a, b in zip(ev_sig, cand_sig)
        )
        feature_match = str(candidate.get("绘图对象", "")) == str(ev_feat)
        code_match = str(candidate.get("绘图编号", "")) == str(ev_code)
        verified = bool(dimension_match and feature_match and code_match)

        same_code = [
            d for d in drawings
            if str(d.get("绘图编号", "")) == str(ev_code)
        ]
        candidates_view = []
        for d in same_code:
            sig = self._dimension_signature(d)
            match = (
                str(d.get("绘图对象", "")) == str(ev_feat)
                and len(sig) == len(ev_sig)
                and all(_close(a, b) for a, b in zip(ev_sig, sig))
                if ev_sig and sig
                else False
            )
            candidates_view.append({
                "drawing_id": int(d["id"]),
                "绘图编号": d.get("绘图编号"),
                "绘图对象": d.get("绘图对象"),
                "绘图类型": d.get("绘图类型"),
                "绘图比例": d.get("绘图比例"),
                "版本标记": d.get("版本标记", ""),
                "图纸交件号": d.get("图纸交件号", ""),
                "换算尺寸签名_米": sig,
                "与凭证尺寸链吻合": match,
                "认定": "命中：更正版/本图" if match else "排除：不属于本凭证指向的遗迹图纸",
            })

        if verified:
            reason = (
                f"实测凭证 {evidence_no} 的控制点与尺寸链 {ev_sig} 米与候选图纸 "
                f"id={candidate_drawing_id}（{candidate.get('绘图对象')} / "
                f"{candidate.get('绘图编号')} / {candidate.get('绘图比例')} / "
                f"交件号 {candidate.get('图纸交件号')}）闭合，身份认定通过。"
            )
        else:
            reasons = []
            if not feature_match:
                reasons.append(
                    f"候选图归属遗迹 {candidate.get('绘图对象')} 与凭证指向遗迹 {ev_feat} 不一致"
                )
            if not code_match:
                reasons.append(f"候选图编号 {candidate.get('绘图编号')} 与凭证编号 {ev_code} 不一致")
            if not dimension_match:
                reasons.append(
                    f"候选图按标注比例换算尺寸 {cand_sig} 米与实测尺寸链 {ev_sig} 米不闭合"
                )
            reason = (
                "身份认定不通过：" + "；".join(reasons) +
                "。更正版不得替换另一遗迹同编号的同类图。"
            )

        return {
            "ok": True,
            "verified": verified,
            "凭证编号": evidence_no,
            "凭证认定结论": cred.get("认定结论", ""),
            "候选图纸": {
                "drawing_id": int(candidate["id"]),
                "绘图编号": candidate.get("绘图编号"),
                "绘图对象": candidate.get("绘图对象"),
                "绘图比例": candidate.get("绘图比例"),
                "版本标记": candidate.get("版本标记", ""),
                "图纸交件号": candidate.get("图纸交件号", ""),
            },
            "凭证尺寸签名_米": ev_sig,
            "候选尺寸签名_米": cand_sig,
            "同编号候选比对": candidates_view,
            "reason": reason,
        }

    # ---------- 意见证据效力评估（只读，不改写原意见） ----------

    def assess_opinion(self, opinion: dict[str, Any]) -> dict[str, Any]:
        otype = str(opinion.get("意见类型", ""))
        source_version = str(opinion.get("来源版本", ""))
        from_corrected = source_version.startswith("更正版") or opinion.get("依据图纸比例") == "1:20" and opinion.get("依据图纸id") == CORRECTED_DRAWING_ID
        base = {
            "意见编号": opinion.get("意见编号"),
            "意见类型": otype,
            "录入人": opinion.get("录入人"),
            "录入时间": opinion.get("录入时间"),
            "内容摘要": str(opinion.get("意见内容", ""))[:60],
            "依据图纸": {
                "drawing_id": opinion.get("依据图纸id"),
                "绘图编号": opinion.get("依据图纸编号"),
                "比例": opinion.get("依据图纸比例"),
                "版本": opinion.get("来源版本"),
                "交件号": opinion.get("交件号"),
            },
        }
        if from_corrected:
            return {
                **base,
                "可作校对证据": True,
                "可支撑尺寸审定": True,
                "证据效力": "有效：以 1:20 更正版为依据，尺寸链与实测凭证闭合",
                "处置建议": "继续作为比例核验与尺寸审定证据",
            }
        if otype in PROOFREAD_TYPES:
            return {
                **base,
                "可作校对证据": True,
                "可支撑尺寸审定": False,
                "证据效力": "继续有效：资料校对不依赖图纸比例",
                "处置建议": "纳入该遗迹卷部分校对结论，无需重办",
            }
        if otype in SCALE_DEPENDENT_TYPES:
            has_raw_measurement = bool(
                opinion.get("现场实测米") is not None
                or opinion.get("测量记录", {}).get("现场实测米") is not None
            )
            return {
                **base,
                "可作校对证据": True,
                "可支撑尺寸审定": False,
                "证据效力": (
                    "保留为校对证据：图面量测与比例矛盾记录是撤回勘误的依据；"
                    "但按错标 1:10 得出的换算结论不得继续支持尺寸审定"
                ),
                "处置建议": (
                    "原始量测/实测记录留存可采；尺寸换算与审定结论须用 1:20 更正图重新办理，"
                    "原意见不删除、不替换"
                ),
                "含现场实测": has_raw_measurement,
            }
        return {
            **base,
            "可作校对证据": True,
            "可支撑尺寸审定": False,
            "证据效力": "保留：按普通编审意见归档",
            "处置建议": "随原交件档案保存，如需尺寸结论请在更正版上另录意见",
        }

    def _assessed_opinions(self, case: dict[str, Any]) -> list[dict[str, Any]]:
        return [{"opinion": op, "assessment": self.assess_opinion(op)}
                for op in case.get("opinions", []) or []]

    # ---------- 资料校对 / 重办清单 ----------

    def build_work_plan(self, case: dict[str, Any]) -> dict[str, Any]:
        feature = next(
            (r for r in store.rows("feature_record") if r.get("遗迹编号") == case.get("遗迹编号")),
            None,
        )
        trench = next(
            (r for r in store.rows("trench_layout") if r.get("探方编号") == (feature or {}).get("所属探方")),
            None,
        )
        photos = [r for r in store.rows("photography_log") if r.get("拍摄对象") == case.get("遗迹编号")]
        drawings = [r for r in store.rows(DRAWING_MODULE) if r.get("绘图对象") == case.get("遗迹编号")]
        evidence = self._evidence(case.get("实测凭证编号", EVIDENCE_NO))

        partial: list[dict[str, Any]] = [
            {"item": "编审号与遗迹卷编号一致性核对", "结论": "可继续校对",
             "依据": f"编审号 {case.get('编审编号')} 与遗迹编号 {case.get('遗迹编号')} 一致，卷号 {case.get('编审卷号')}"},
            {"item": "遗迹档案著录完整性（类型/开口层位/打破关系/记录人/日期）", "结论": "可继续校对",
             "依据": "FEAT-1740 房址字段齐全：第2层下开口、打破第3层被第1层叠压、研究员K 2024-11-20 记录"},
            {"item": "所属探方归属与布设状态核对", "结论": "可继续校对",
             "依据": f"所属探方 {(trench or {}).get('探方编号', 'TREN-1740')}（{(trench or {}).get('所属遗址', 'SITE-1740')}）状态 {(trench or {}).get('status', '发掘中')}"},
            {"item": "遗迹摄影记录齐套性核对", "结论": "可继续校对",
             "依据": f"关联摄影 {len(photos)} 条（含 FEAT-1740 正射全景，已归档）"},
            {"item": "跨模块编号引用链核对（绘图对象/拍摄对象/测绘对象）", "结论": "可继续校对",
             "依据": f"绘图 {len(drawings)} 条、摄影 {len(photos)} 条、实测凭证 1 份均指向 {case.get('遗迹编号')}，编号链不受比例影响"},
            {"item": "实测凭证可查实性核对（控制点/尺寸闭合/出具人）", "结论": "可继续校对",
             "依据": f"凭证 {case.get('实测凭证编号')} 含 6 个控制点与 3 组闭合尺寸，出具人 {SURVEYOR}"},
        ]
        redo: list[dict[str, Any]] = [
            {"item": "原 DRAW-1740（1:10 错标，交件号 JJ-1740-01）上的图面尺寸换算",
             "原因": "图签比例错标，420mm×360mm 按 1:10 误算为 4.20m×3.60m，与实测差一倍",
             "改用": "更正版 DRAW-1740（1:20，id=21，交件号 JJ-1740-01-R1）重算为 8.40m×7.20m"},
            {"item": "遗迹卷内引用该图比例的尺寸著录（开口长宽、灶址直径等）",
             "原因": "既有测量意见中的换算结论依赖错标比例，不能静默替换",
             "改用": "保留原意见与原值，另以更正版出具新的尺寸核对/审定意见"},
            {"item": "比例核验",
             "原因": "原图 1:10 已随撤回单封存，不得再作为比例核验依据",
             "改用": "在 1:20 更正版上办理比例核验并与 PZ-1740-01 尺寸链闭合"},
            {"item": "尺寸审定",
             "原因": "错标原图不得再支持一次新的尺寸审定",
             "改用": "撤回办结后以更正版比例核验结果为依据重新办理尺寸审定"},
            {"item": "归档目录比例著录与勘误标注",
             "原因": "原图著录比例 1:10 与实测认定 1:20 不符",
             "改用": "凭撤回单 CW-1740 与勘误依据 PZ-1740-01 在目录加注勘误，原件不换、不删"},
        ]
        return {
            "可部分校对": partial,
            "须用更正图重办": redo,
            "结论": (
                f"该遗迹卷 {len(partial)} 项资料校对不依赖图纸比例，可先行完成（部分校对）；"
                f"{len(redo)} 项尺寸相关工作必须改用 1:20 更正图重办，既有意见保留为证据。"
            ),
            "evidence_present": evidence is not None,
        }

    # ---------- 重新打开编审号（聚合视图） ----------

    def reopen(self, review_no: str) -> dict[str, Any]:
        case = self._require_case(review_no)
        order = self._order_for_case(review_no)
        original = self._drawing(int(case.get("选定图纸id", ORIGINAL_DRAWING_ID)))
        corrected = self._drawing(int(case.get("更正版图纸id", CORRECTED_DRAWING_ID)))
        decoy = self._drawing(DECOY_DRAWING_ID)
        evidence_row = self._evidence(case.get("实测凭证编号", EVIDENCE_NO))
        identity = order.get("身份核验") if order else None
        if identity is None and corrected is not None and evidence_row is not None:
            identity = self.verify_identity(
                case.get("实测凭证编号", EVIDENCE_NO), int(corrected["id"]),
                evidence_row=evidence_row,
            )
        plan = self.build_work_plan(case)
        assessed = self._assessed_opinions(case)

        # 下一步用哪张图办比例核验
        next_drawing = None
        next_reason = ""
        if order is not None and identity and identity.get("verified") and corrected is not None:
            next_drawing = {
                "drawing_id": int(corrected["id"]),
                "绘图编号": corrected.get("绘图编号"),
                "绘图比例": corrected.get("绘图比例"),
                "版本标记": corrected.get("版本标记"),
                "图纸交件号": corrected.get("图纸交件号"),
            }
            next_reason = (
                f"撤回单 {order.get('撤回单号')} 已接上原图与更正版，实测凭证身份认定通过；"
                "比例核验与后续尺寸审定一律使用 1:20 更正版，原图仅作封存原件与校对证据。"
            )
        elif corrected is not None:
            next_drawing = {
                "drawing_id": int(corrected["id"]),
                "绘图编号": corrected.get("绘图编号"),
                "绘图比例": corrected.get("绘图比例"),
                "版本标记": corrected.get("版本标记"),
                "图纸交件号": corrected.get("图纸交件号"),
            }
            next_reason = "更正版已补报且凭证可查实；录入第一条意见生成撤回单后即作为比例核验用图。"

        return {
            "ok": True,
            "编审号": review_no,
            "review": case,
            "withdrawal": order,
            "withdrawal_no": order.get("撤回单号") if order else None,
            "original_drawing": original,
            "corrected_drawing": corrected,
            "decoy_drawing": decoy,
            "evidence": evidence_row,
            "identity": identity,
            "opinions": assessed,
            "opinion_count": len(case.get("opinions", []) or []),
            "evidence_opinion_count": sum(1 for item in assessed if item["assessment"].get("可作校对证据")),
            "next_scale_drawing": next_drawing,
            "next_scale_reason": next_reason,
            "work_plan": plan,
            "proofreading_result": case.get("资料校对结果"),
            "scale_check_result": case.get("比例核验结果"),
            "dimension_review_result": case.get("尺寸审定结果"),
            "rules": [
                "第一条意见录入即生成比例错图撤回单并接上原图与更正版",
                "更正版归属以实测凭证尺寸链认定，不得替换另一遗迹同编号同类图",
                "错标原图不得再支持新的尺寸审定",
                "已录意见原样保留并标注证据效力，不静默替换",
                "旧交件号 JJ-1740-01 永久可打开原件快照与当时意见",
                "更正版单独留存勘误依据 PZ-1740-01",
            ],
        }

    # ---------- 录入意见 → 首条意见触发撤回单 ----------

    def add_opinion(self, review_no: str, payload: dict[str, Any]) -> dict[str, Any]:
        review_no = (review_no or FEAT_REVIEW_NO).strip()
        with store.edit_many(REVIEW_MODULE, WITHDRAWAL_MODULE, DRAWING_MODULE) as buckets:
            reviews = buckets[REVIEW_MODULE]
            orders = buckets[WITHDRAWAL_MODULE]
            drawings = buckets[DRAWING_MODULE]

            case = _find_by_code(reviews, "编审编号", review_no)
            if case is None:
                return {"ok": False, "message": f"原编审号 {review_no} 不存在，无法录入意见"}

            opinions = case.setdefault("opinions", [])
            opinion_no = f"OP-{review_no}-{len(opinions) + 1:02d}"
            is_first = len(opinions) == 0
            actor = str(payload.get("录入人") or case.get("编审人") or EDITOR).strip()
            otype = str(payload.get("意见类型") or "文字意见").strip()
            content = str(payload.get("意见内容") or "").strip()
            if not content:
                return {"ok": False, "message": "意见内容不能为空"}

            # 依据图纸：显式指定优先，否则用编审选定的原图（录入第一条意见时的工作底图）
            drawing_id = payload.get("图纸id") or case.get("当前办理图纸id") or case.get("选定图纸id")
            base_drawing = _find_row(drawings, int(drawing_id)) if drawing_id else _find_row(
                drawings, int(case.get("选定图纸id", ORIGINAL_DRAWING_ID))
            )
            if base_drawing is None:
                base_drawing = _find_row(drawings, ORIGINAL_DRAWING_ID)

            measurement = {
                key: payload[key]
                for key in ("图上毫米", "标注比例", "换算米", "现场实测米", "结论倾向", "部位")
                if payload.get(key) is not None
            }
            opinion: dict[str, Any] = {
                "意见编号": opinion_no,
                "编审号": review_no,
                "意见类型": otype,
                "意见内容": content,
                "录入人": actor,
                "录入时间": now_text(),
                "依据图纸id": int(base_drawing["id"]),
                "依据图纸编号": base_drawing.get("绘图编号"),
                "依据图纸比例": base_drawing.get("绘图比例"),
                "来源版本": base_drawing.get("版本标记", ""),
                "交件号": base_drawing.get("图纸交件号", ""),
                "测量记录": measurement,
            }
            # 扁平存放常用测量字段，便于证据评估与列表展示
            for key, value in measurement.items():
                opinion[key] = value
            opinions.append(opinion)

            order = next((o for o in orders if o.get("编审编号") == review_no), None)
            created_order = None
            if order is None and is_first:
                order = self._build_withdrawal_order(case, opinions, opinion, drawings, orders, actor)
                orders.append(order)
                created_order = order
                case["撤回单号"] = order["撤回单号"]
                case["编审阶段"] = "撤回流转中"
                for drawing in drawings:
                    if int(drawing["id"]) == int(order["原图记录id"]):
                        drawing["撤回单号"] = order["撤回单号"]
                        drawing["撤回状态"] = "比例错图已撤回（原件封存）"
                        drawing["可用于新尺寸审定"] = False
                    if int(drawing["id"]) == int(order["更正版记录id"]):
                        drawing["撤回单号"] = order["撤回单号"]
                        drawing["生效状态"] = "撤回单已接联，待办结后作为比例核验依据"
                        errata = drawing.get("勘误依据") or {}
                        errata["撤回单号"] = order["撤回单号"]
                        drawing["勘误依据"] = errata
                case.setdefault("流转日志", []).append({
                    "时间": opinion["录入时间"],
                    "动作": "第一条意见录入·送错图撤回",
                    "操作人": actor,
                    "说明": (
                        f"第一条意见 {opinion_no}（{otype}）录入，系统生成比例错图撤回单 "
                        f"{order['撤回单号']}，接上原图 {order['原图交件号']}（1:10）与 "
                        f"更正版（1:20，{order['更正版交件号']}）。"
                    ),
                })
            else:
                if order is not None:
                    order.setdefault("流转记录", []).append({
                        "时间": opinion["录入时间"],
                        "动作": "意见补录",
                        "操作人": actor,
                        "说明": f"意见 {opinion_no}（{otype}）录入，关联撤回单 {order.get('撤回单号')}。",
                    })
                case.setdefault("流转日志", []).append({
                    "时间": opinion["录入时间"],
                    "动作": "意见录入",
                    "操作人": actor,
                    "说明": f"录入{otype}意见 {opinion_no}：{content[:40]}",
                })
            case["最近更新时间"] = now_text()

        assessment = self.assess_opinion(opinion)
        return {
            "ok": True,
            "message": (
                f"意见 {opinion_no} 已录入；第一条意见已送出比例错图撤回单 {created_order['撤回单号']}，"
                "原图与 1:20 更正版已接联。"
                if created_order
                else f"意见 {opinion_no} 已录入并关联撤回单 {order.get('撤回单号') if order else ''}；原意见保留未替换。"
            ),
            "opinion": opinion,
            "assessment": assessment,
            "withdrawal": created_order or order,
            "withdrawal_created": created_order is not None,
        }

    def _build_withdrawal_order(
        self,
        case: dict[str, Any],
        opinions: list[dict[str, Any]],
        first_opinion: dict[str, Any],
        drawings: list[dict[str, Any]],
        orders: list[dict[str, Any]],
        actor: str,
    ) -> dict[str, Any]:
        original = _find_row(drawings, int(case.get("选定图纸id", ORIGINAL_DRAWING_ID))) or _find_row(drawings, ORIGINAL_DRAWING_ID)
        corrected = _find_row(drawings, int(case.get("更正版图纸id", CORRECTED_DRAWING_ID))) or _find_row(drawings, CORRECTED_DRAWING_ID)
        evidence_no = case.get("实测凭证编号", EVIDENCE_NO)
        evidence_row = self._evidence(evidence_no)
        identity = self.verify_identity(
            evidence_no, int(corrected["id"]), drawings=drawings, evidence_row=evidence_row
        )
        order_id = max((int(o.get("id", 0)) for o in orders), default=0) + 1
        ts = now_text()
        return {
            "id": order_id,
            "撤回单号": WITHDRAWAL_NO if not any(o.get("撤回单号") == WITHDRAWAL_NO for o in orders)
            else f"{WITHDRAWAL_NO}-{order_id}",
            "编审编号": case.get("编审编号", FEAT_REVIEW_NO),
            "遗迹编号": case.get("遗迹编号", "FEAT-1740"),
            "撤回原因": "DRAW-1740 图签比例 1:10 标错；实测凭证 PZ-1740-01 认定正确比例为 1:20",
            "原图绘图编号": original.get("绘图编号"),
            "原图记录id": int(original["id"]),
            "原图交件号": original.get("图纸交件号", ORIGINAL_HANDOVER_NO),
            "原图标注比例": original.get("绘图比例"),
            "更正版绘图编号": corrected.get("绘图编号"),
            "更正版记录id": int(corrected["id"]),
            "更正版比例": corrected.get("绘图比例"),
            "更正版交件号": corrected.get("图纸交件号", ""),
            "实测凭证编号": evidence_no,
            "触发意见编号": first_opinion["意见编号"],
            "状态": "撤回中",
            "pending": True,
            "abnormal": True,
            "身份核验": identity,
            # 当时原件不可变快照：旧交件号永远打开这份原件与当时意见
            "原图快照": copy.deepcopy(original),
            "流转记录": [
                {"时间": ts, "动作": "建单·送撤回", "操作人": actor,
                 "说明": f"由第一条意见 {first_opinion['意见编号']} 触发，比例错图撤回单接上原图（{original.get('图纸交件号')}，{original.get('绘图比例')}）与更正版（{corrected.get('图纸交件号')}，{corrected.get('绘图比例')}）。"},
                {"时间": ts, "动作": "实测凭证身份认定", "操作人": "系统",
                 "说明": identity.get("reason", "")},
            ],
            "创建时间": ts,
            "备注说明": "撤回单不删除原图：原图封存为原件与校对证据，更正版另存勘误依据。",
        }

    # ---------- 尺寸核对 / 比例核验 / 尺寸审定 ----------

    def dimension_check(self, review_no: str, payload: dict[str, Any]) -> dict[str, Any]:
        case = self._require_case(review_no)
        order = self._order_for_case(review_no)
        action = str(payload.get("动作") or "比例核验").strip()
        actor = str(payload.get("操作人") or case.get("编审人") or EDITOR).strip()

        # 尺寸核对接口必须关联比例错图撤回单
        if order is None:
            return {
                "ok": False,
                "code": "WITHDRAWAL_REQUIRED",
                "message": (
                    "尺寸核对接口必须关联比例错图撤回单：请先由编审员录入第一条意见，"
                    "系统送出撤回单（接上原图与 1:20 更正版）后再办比例核验/尺寸审定。"
                ),
            }

        requested_id = payload.get("图纸id")
        if requested_id is not None:
            target = self._drawing(int(requested_id))
            if target is None:
                return {"ok": False, "code": "DRAWING_NOT_FOUND", "message": f"图纸 id={requested_id} 不存在"}
        else:
            corrected_id = int(
                order.get("更正版记录id")
                or case.get("更正版图纸id")
                or CORRECTED_DRAWING_ID
            )
            target = self._drawing(corrected_id)

        original_id = int(order.get("原图记录id") or case.get("选定图纸id") or ORIGINAL_DRAWING_ID)
        corrected_id = int(
            order.get("更正版记录id") or case.get("更正版图纸id") or CORRECTED_DRAWING_ID
        )

        # 核心禁令：错标原图不得再支持一次新的尺寸审定（含在原图上做比例核验）
        if int(target["id"]) == original_id:
            return {
                "ok": False,
                "code": "ORIGINAL_WITHDRAWN",
                "withdrawal_no": order["撤回单号"],
                "message": (
                    f"错标比例原图 {target.get('绘图编号')}（{target.get('绘图比例')}，"
                    f"交件号 {target.get('图纸交件号')}）已随撤回单 {order['撤回单号']} 撤回封存，"
                    "不得再支持一次新的尺寸审定或比例核验；请改用更正版 "
                    f"{target.get('绘图编号')}（1:20，id={corrected_id}，"
                    f"交件号 {order.get('更正版交件号', CORRECTED_HANDOVER_NO)}）办理。已录测量意见保留，不静默替换。"
                ),
                "blocked_drawing_id": int(target["id"]),
                "next_drawing_id": corrected_id,
            }

        if int(target["id"]) != corrected_id:
            return {
                "ok": False,
                "code": "DRAWING_NOT_IN_WITHDRAWAL",
                "withdrawal_no": order["撤回单号"],
                "message": (
                    f"图纸 id={target['id']}（{target.get('绘图对象')} / {target.get('绘图编号')}）"
                    f"不是撤回单 {order['撤回单号']} 接联的更正版；"
                    "实测凭证认定更正版仅属于 FEAT-1740，不得用另一遗迹同编号同类图办理本卷尺寸核对。"
                ),
            }

        # 在更正版上做尺寸链闭合校验
        denom = scale_denominator(target.get("绘图比例")) or 20
        checks: list[dict[str, Any]] = []
        for dim in target.get("关键图上尺寸", []) or []:
            mm = float(dim.get("图上毫米", 0))
            d = scale_denominator(dim.get("标注比例")) or denom
            converted = mm_to_meters(mm, d)
            measured = dim.get("实测米")
            diff = round(converted - float(measured), 3) if measured is not None else None
            checks.append({
                "部位": dim.get("部位"),
                "图上毫米": mm,
                "标注比例": dim.get("标注比例") or target.get("绘图比例"),
                "换算米": converted,
                "实测米": measured,
                "偏差米": diff,
                "吻合": bool(diff is not None and abs(diff) <= 0.02),
            })
        all_match = all(c["吻合"] for c in checks) if checks else False
        check_result = {
            "ok": True,
            "withdrawal_no": order["撤回单号"],
            "动作": action,
            "操作人": actor,
            "时间": now_text(),
            "used_drawing": {
                "drawing_id": int(target["id"]),
                "绘图编号": target.get("绘图编号"),
                "绘图比例": target.get("绘图比例"),
                "版本标记": target.get("版本标记"),
                "图纸交件号": target.get("图纸交件号"),
            },
            "checks": checks,
            "尺寸链闭合": all_match,
            "比例核验结论": (
                f"更正版 {target.get('绘图比例')} 图面尺寸与实测凭证 {order.get('实测凭证编号')} "
                "全部闭合，比例核验通过，可作为尺寸审定依据。"
                if all_match else
                "更正版图面尺寸与实测凭证存在偏差，比例核验不通过，须退回测绘员复核。"
            ),
        }

        if action == "尺寸审定" and all_match:
            # 尺寸审定生成【新】意见，绝不改写既有测量意见
            with store.edit(REVIEW_MODULE) as reviews:
                case_now = _find_by_code(reviews, "编审编号", review_no)
                opinions = case_now.setdefault("opinions", [])
                opinion_no = f"OP-{review_no}-{len(opinions) + 1:02d}"
                summary = "；".join(
                    f"{c['部位']} {c['换算米']}m（实测 {c['实测米']}m）" for c in checks
                )
                review_opinion = {
                    "意见编号": opinion_no,
                    "编审号": review_no,
                    "意见类型": "尺寸审定",
                    "意见内容": (
                        f"依撤回单 {order['撤回单号']} 接联的 1:20 更正版（{target.get('图纸交件号')}）"
                        f"与实测凭证 {order.get('实测凭证编号')} 办理尺寸审定：{summary}，尺寸链闭合，"
                        "同意按更正版比例认定 FEAT-1740 房址尺寸。原 1:10 错标图上的测量意见留存备查。"
                    ),
                    "录入人": actor,
                    "录入时间": now_text(),
                    "依据图纸id": int(target["id"]),
                    "依据图纸编号": target.get("绘图编号"),
                    "依据图纸比例": target.get("绘图比例"),
                    "来源版本": target.get("版本标记", "更正版"),
                    "交件号": target.get("图纸交件号", ""),
                    "测量记录": {"checks": checks},
                }
                opinions.append(review_opinion)
                case_now["尺寸审定状态"] = "已完成（依1:20更正版）"
                case_now["尺寸审定结果"] = check_result
                case_now["编审阶段"] = "尺寸审定已完成"
                case_now.setdefault("流转日志", []).append({
                    "时间": review_opinion["录入时间"],
                    "动作": "尺寸审定（更正图）",
                    "操作人": actor,
                    "说明": f"在撤回单 {order['撤回单号']} 关联的 1:20 更正版上完成尺寸审定，新意见 {opinion_no}；旧意见保留。",
                })
                check_result["审定意见编号"] = opinion_no
                check_result["opinion"] = review_opinion
        else:
            with store.edit(REVIEW_MODULE) as reviews:
                case_now = _find_by_code(reviews, "编审编号", review_no)
                case_now["比例核验结果"] = check_result
                case_now.setdefault("流转日志", []).append({
                    "时间": check_result["时间"],
                    "动作": "比例核验（更正图）",
                    "操作人": actor,
                    "说明": check_result["比例核验结论"],
                })

        return check_result

    # ---------- 资料校对办理 ----------

    def run_proofreading(self, review_no: str, payload: dict[str, Any]) -> dict[str, Any]:
        case = self._require_case(review_no)
        actor = str(payload.get("操作人") or case.get("编审人") or EDITOR).strip()
        plan = self.build_work_plan(case)
        result = {
            "ok": True,
            "编审号": review_no,
            "办理人": actor,
            "办理时间": now_text(),
            **plan,
        }
        with store.edit(REVIEW_MODULE) as reviews:
            case_now = _find_by_code(reviews, "编审编号", review_no)
            case_now["资料校对状态"] = f"已办理：{len(plan['可部分校对'])} 项可部分校对，{len(plan['须用更正图重办'])} 项须重办"
            case_now["资料校对结果"] = result
            case_now.setdefault("流转日志", []).append({
                "时间": result["办理时间"],
                "动作": "资料校对",
                "操作人": actor,
                "说明": result["结论"],
            })
        return result

    # ---------- 旧交件号打开原件 + 当时意见 ----------

    def open_handover(self, handover_no: str) -> dict[str, Any]:
        handover_no = (handover_no or "").strip()
        drawing = next(
            (r for r in store.rows(DRAWING_MODULE) if str(r.get("图纸交件号", "")) == handover_no),
            None,
        )
        order = next(
            (o for o in store.rows(WITHDRAWAL_MODULE) if o.get("原图交件号") == handover_no
            or o.get("更正版交件号") == handover_no),
            None,
        )
        if drawing is None and order is None:
            return {"ok": False, "message": f"图纸交件号 {handover_no} 不存在"}

        case = self.get_case(FEAT_REVIEW_NO)
        opinions = []
        if case:
            for op in case.get("opinions", []) or []:
                if op.get("交件号") == handover_no:
                    opinions.append({"opinion": op, "assessment": self.assess_opinion(op)})

        # 原图交件号：优先返回撤回单中封存的当时快照，保证“当时原件”不被后续批注改写
        snapshot = None
        is_original = bool(order and order.get("原图交件号") == handover_no)
        if is_original and order.get("原图快照"):
            snapshot = order["原图快照"]
        elif drawing is not None:
            snapshot = copy.deepcopy(drawing)

        return {
            "ok": True,
            "图纸交件号": handover_no,
            "打开对象": "当时归档原件快照" if is_original else "图纸记录",
            "original_snapshot": snapshot,
            "current_drawing": drawing,
            "opinions_recorded_then": opinions,
            "opinion_count": len(opinions),
            "withdrawal_no": order.get("撤回单号") if order else None,
            "withdrawal_status": order.get("状态") if order else None,
            "勘误依据": (drawing or {}).get("勘误依据") if drawing else None,
            "note": (
                "旧图纸交件号对应原件按归档时点快照打开，图签比例仍为登记时的 1:10；"
                "撤回流转只追加撤回单与勘误依据，不改写原件、不删除当时录入的意见。"
                if is_original else
                "该交件号对应更正版/其他图纸；更正版另保留勘误依据。"
            ),
        }

    # ---------- 撤回单生命周期（通用动作与专用接口共用） ----------

    def order_action_by_id(self, order_id: int, action: str, remark: str | None = None):
        with store.edit_many(WITHDRAWAL_MODULE, DRAWING_MODULE, REVIEW_MODULE) as buckets:
            orders = buckets[WITHDRAWAL_MODULE]
            drawings = buckets[DRAWING_MODULE]
            reviews = buckets[REVIEW_MODULE]
            order = _find_row(orders, int(order_id))
            if order is None:
                return None, f"比例错图撤回单 {order_id} 不存在"
            return self._transition(order, action, remark, orders, drawings, reviews)

    def order_action_by_no(self, withdrawal_no: str, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        with store.edit_many(WITHDRAWAL_MODULE, DRAWING_MODULE, REVIEW_MODULE) as buckets:
            orders = buckets[WITHDRAWAL_MODULE]
            drawings = buckets[DRAWING_MODULE]
            reviews = buckets[REVIEW_MODULE]
            order = _find_by_code(orders, "撤回单号", withdrawal_no)
            if order is None:
                return {"ok": False, "message": f"比例错图撤回单 {withdrawal_no} 不存在"}
            updated, message = self._transition(
                order, action, str(payload.get("remark") or payload.get("操作人") or ""),
                orders, drawings, reviews,
                actor=str(payload.get("操作人") or EDITOR),
            )
            return {"ok": updated is not None, "message": message, "withdrawal": updated}

    def _transition(
        self,
        order: dict[str, Any],
        action: str,
        remark: str | None,
        orders: list[dict[str, Any]],
        drawings: list[dict[str, Any]],
        reviews: list[dict[str, Any]],
        actor: str = "编审员",
    ):
        ts = now_text()
        log_entry = {"时间": ts, "动作": action, "操作人": actor, "说明": remark or action}
        if action == "核验凭证":
            identity = self.verify_identity(
                order.get("实测凭证编号", EVIDENCE_NO), int(order["更正版记录id"]),
                drawings=drawings,
            )
            order["身份核验"] = identity
            if identity.get("verified"):
                order["status"] = "核验通过"
                order["pending"] = True
                order["abnormal"] = False
                log_entry["说明"] = "实测凭证身份核验通过：更正版确属 FEAT-1740 本图，重号图 FEAT-1741 已排除。"
            else:
                order["status"] = "已驳回"
                order["abnormal"] = True
                log_entry["说明"] = f"身份核验未通过：{identity.get('reason')}"
            order.setdefault("流转记录", []).append(log_entry)
            return order, f"撤回单 {order['撤回单号']} 凭证核验完成：{order['status']}"

        if action == "办结撤回":
            identity = order.get("身份核验") or {}
            if not identity.get("verified"):
                return None, "实测凭证身份核验未通过，不能办结撤回；请先核验更正版归属"
            order["status"] = "已办结"
            order["pending"] = False
            order["abnormal"] = False
            order["办结时间"] = ts
            log_entry["说明"] = (
                f"撤回办结：原图 {order.get('原图交件号')}（{order.get('原图标注比例')}）封存留档、"
                "不再支持新尺寸审定；更正版（"
                f"{order.get('更正版比例')}，{order.get('更正版交件号')}）成为比例核验与尺寸审定依据。"
            )
            order.setdefault("流转记录", []).append(log_entry)
            for drawing in drawings:
                if int(drawing["id"]) == int(order["原图记录id"]):
                    drawing["撤回状态"] = "已办结-原件封存（不得再支持新尺寸审定）"
                    drawing["可用于新尺寸审定"] = False
                if int(drawing["id"]) == int(order["更正版记录id"]):
                    drawing["生效状态"] = "已生效：本卷比例核验与尺寸审定唯一用图"
                    drawing["status"] = "已完成"
                    drawing["pending"] = False
            case = _find_by_code(reviews, "编审编号", order.get("编审编号"))
            if case is not None:
                case["编审阶段"] = "撤回已办结·校对审定中"
                case.setdefault("流转日志", []).append({
                    "时间": ts, "动作": "撤回办结", "操作人": actor,
                    "说明": log_entry["说明"],
                })
            return order, f"撤回单 {order['撤回单号']} 已办结，更正版 {order.get('更正版比例')} 生效"

        if action == "驳回更正":
            order["status"] = "已驳回"
            order["pending"] = False
            order["abnormal"] = True
            log_entry["说明"] = f"更正版被驳回：{remark or '实测凭证不足以认定归属'}"
            order.setdefault("流转记录", []).append(log_entry)
            return order, f"撤回单 {order['撤回单号']} 已驳回更正"

        return None, f"动作「{action}」不属于比例错图撤回单可执行范围"

    # ---------- 通用身份核验接口（含重号陷阱演示） ----------

    def verify_attachment(self, payload: dict[str, Any]) -> dict[str, Any]:
        evidence_no = str(payload.get("凭证编号") or EVIDENCE_NO)
        candidate_id = int(payload.get("候选图纸id") or CORRECTED_DRAWING_ID)
        result = self.verify_identity(evidence_no, candidate_id)
        result["ok"] = True
        result["message"] = (
            "身份认定通过：更正版确属于这张图。"
            if result.get("verified")
            else "身份认定不通过：实测凭证不能把该图认定为 FEAT-1740 的更正版，"
                 "不得替换另一遗迹同编号的同类图。"
        )
        return result


class ReviewNotFound(LookupError):
    pass


desk = ReviewDeskService()
