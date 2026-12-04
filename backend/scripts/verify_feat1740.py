#!/usr/bin/env python3
"""FEAT-1740 比例错图撤回流转 —— 端到端验收脚本（仅用标准库）。

用法：
  1. 启动后端：cd backend && ./run.sh   （或 .venv/bin/uvicorn app.main:app --port 8000）
  2. 运行：.venv/bin/python scripts/verify_feat1740.py [BASE_URL]

脚本按任务叙述的验收顺序驱动真实 HTTP 接口，并断言：
  - 种子场景锚点 FEAT-1740 / DRAW-1740(1:10) / 1:20 更正版 / 重号陷阱图齐备；
  - 录入第一条意见即生成比例错图撤回单 CW-1740，接上原图与更正版；
  - 实测凭证身份认定通过，且拒绝把更正版挂到另一遗迹同编号同类图；
  - 资料校对给出部分校对清单与更正图重办清单；
  - 错标原图被禁止发起新的尺寸审定；更正版比例核验闭合；
  - 办结后在更正版上办理尺寸审定，生成新意见而旧测量意见原样保留；
  - 原编审号重开可见意见证据效力与下一步用图；
  - 旧交件号 JJ-1740-01 仍打开 1:10 原件快照与当时意见；更正版保留勘误依据；
  - 通用资源接口 /api/drawing_withdrawal、/api/editorial_review 可查到数据。
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
PASS = 0
FAIL = 0


def call(method: str, path: str, body: dict | None = None, expect_status: int = 200):
    url = BASE + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            status = resp.status
    except urllib.error.HTTPError as exc:
        status = exc.code
        payload = json.loads(exc.read().decode("utf-8"))
    if status != expect_status:
        raise AssertionError(f"{method} {path} 期望 HTTP {expect_status}，实际 {status}：{payload}")
    return payload


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL += 1
        print(f"  ❌ {name} {detail}")


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> int:
    # 0. 健康检查
    health = call("GET", "/api/health")
    check("后端健康", health.get("ok") is True, str(health))
    check("新模块已注册（20 个模块）", health.get("modules") == 20, str(health))

    # 1. 用原编审号重新打开初始场景
    section("1. 原编审号 FEAT-1740 重开（触发前初始态）")
    reopen0 = call("GET", "/api/review-desk/review/FEAT-1740")
    check("编审单存在", reopen0.get("ok") and reopen0["review"]["编审编号"] == "FEAT-1740")
    check("尚无撤回单", reopen0.get("withdrawal") is None)
    orig = reopen0["original_drawing"]
    corr = reopen0["corrected_drawing"]
    decoy = reopen0["decoy_drawing"]
    check("原图 DRAW-1740 为 1:10（id=19，交件号 JJ-1740-01）",
          orig["id"] == 19 and orig["绘图比例"] == "1:10" and orig["图纸交件号"] == "JJ-1740-01",
          str({k: orig.get(k) for k in ("id", "绘图比例", "图纸交件号")}))
    check("更正版为 1:20（id=21，JJ-1740-01-R1）",
          corr["id"] == 21 and corr["绘图比例"] == "1:20" and "更正版" in corr["版本标记"])
    check("重号陷阱图属于另一遗迹 FEAT-1741（id=20，JJ-1741-02）",
          decoy["id"] == 20 and decoy["绘图对象"] == "FEAT-1741"
          and decoy["绘图编号"] == "DRAW-1740" and decoy["图纸交件号"] == "JJ-1741-02")
    check("触发前凭证身份认定即通过（更正版命中 FEAT-1740）",
          reopen0["identity"]["verified"] is True
          and reopen0["identity"]["候选图纸"]["drawing_id"] == 21)
    check("重号候选被比对并排除",
          any(c["drawing_id"] == 20 and c["与凭证尺寸链吻合"] is False
              for c in reopen0["identity"]["同编号候选比对"]))
    check("下一步比例核验用图=1:20 更正版 id=21",
          reopen0["next_scale_drawing"]["drawing_id"] == 21
          and reopen0["next_scale_drawing"]["绘图比例"] == "1:20")

    # 触发前尺寸核对接口必须因缺少撤回单而拒绝
    guard0 = call("POST", "/api/review-desk/review/FEAT-1740/dimension-check",
                  {"动作": "比例核验", "图纸id": 21})
    check("无撤回单时尺寸核对接口拒绝（必须关联撤回单）",
          guard0.get("ok") is False and guard0.get("code") == "WITHDRAWAL_REQUIRED",
          str(guard0)[:200])

    # 2. 录入第一条意见 → 自动送撤回
    section("2. 编审员录入第一条测量意见 → 送出比例错图撤回单")
    op1 = call("POST", "/api/review-desk/review/FEAT-1740/opinions", {
        "意见类型": "测量意见",
        "意见内容": "量取 DRAW-1740 图上房址开口东西长 420mm，按图签 1:10 折算 4.20m，"
                   "与现场实测 8.40m 相差一倍，提请比例撤回核对。",
        "录入人": "编审员沈砚",
        "图上毫米": 420, "标注比例": "1:10", "换算米": 4.20, "现场实测米": 8.40,
        "部位": "房址开口东西长", "结论倾向": "比例错标",
    })
    check("第一条意见录入成功", op1.get("ok") and op1["opinion"]["意见编号"] == "OP-FEAT-1740-01")
    check("首条意见触发撤回单创建", op1.get("withdrawal_created") is True)
    wd = op1["withdrawal"]
    check("撤回单号 CW-1740", wd["撤回单号"] == "CW-1740")
    check("撤回单接上原图 id=19 / JJ-1740-01 / 1:10",
          wd["原图记录id"] == 19 and wd["原图交件号"] == "JJ-1740-01" and wd["原图标注比例"] == "1:10")
    check("撤回单接上更正版 id=21 / JJ-1740-01-R1 / 1:20",
          wd["更正版记录id"] == 21 and wd["更正版交件号"] == "JJ-1740-01-R1" and wd["更正版比例"] == "1:20")
    check("撤回单关联触发意见与实测凭证",
          wd["触发意见编号"] == "OP-FEAT-1740-01" and wd["实测凭证编号"] == "PZ-1740-01")
    check("撤回单内含原图不可变快照（仍为 1:10）",
          wd["原图快照"]["id"] == 19 and wd["原图快照"]["绘图比例"] == "1:10")
    check("首条测量意见被评估为可作校对证据但不能支撑尺寸审定",
          op1["assessment"]["可作校对证据"] is True
          and op1["assessment"]["可支撑尺寸审定"] is False)

    # 3. 通用资源接口可见撤回单与编审卷
    section("3. 统一资源接口 /api/drawing_withdrawal 与 /api/editorial_review")
    wd_list = call("GET", "/api/drawing_withdrawal?size=50")
    check("通用模块列出撤回单", wd_list["total"] >= 1
          and any(r["撤回单号"] == "CW-1740" for r in wd_list["items"]))
    rv_list = call("GET", "/api/editorial_review?size=50")
    check("通用模块列出编审卷 FEAT-1740",
          any(r["编审编号"] == "FEAT-1740" and r["撤回单号"] == "CW-1740"
              for r in rv_list["items"]))
    dw19 = call("GET", "/api/drawing_archive/19")
    check("原图行已追加撤回标记且禁止新审定",
          dw19.get("撤回单号") == "CW-1740" and dw19.get("可用于新尺寸审定") is False)
    dw21 = call("GET", "/api/drawing_archive/21")
    check("更正版行已关联撤回单且勘误依据回填单号",
          dw21.get("撤回单号") == "CW-1740"
          and dw21["勘误依据"]["撤回单号"] == "CW-1740")
    # 通用资源动作接口（WorkbenchView 按钮走的契约）同样驱动撤回单领域事务
    ga = call("POST", "/api/drawing_withdrawal/1/actions", {"action": "核验凭证"})
    check("通用动作 POST /api/drawing_withdrawal/1/actions 可核验凭证",
          ga.get("ok") is True and ga["entry"]["status"] == "核验通过", str(ga)[:200])

    # 4. 资料校对
    section("4. 办理 FEAT-1740 遗迹卷资料校对")
    pp = call("POST", "/api/review-desk/review/FEAT-1740/proofreading", {"操作人": "编审员沈砚"})
    check("资料校对返回 ok", pp.get("ok") is True)
    check("存在可部分校对清单（>=4 项）", len(pp["可部分校对"]) >= 4, str(pp.get("结论")))
    check("存在须用更正图重办清单（>=4 项）", len(pp["须用更正图重办"]) >= 4)
    check("重办清单包含比例核验与尺寸审定",
          any("比例核验" in i["item"] for i in pp["须用更正图重办"])
          and any("尺寸审定" in i["item"] for i in pp["须用更正图重办"]))
    check("结论说明部分校对与重办并存", "部分校对" in pp["结论"] and "更正图重办" in pp["结论"])

    # 5. 尺寸核对接口关联撤回单；原图必须被拒
    section("5. 尺寸核对接口：原图禁办 / 更正版核验闭合")
    blocked = call("POST", "/api/review-desk/review/FEAT-1740/dimension-check",
                   {"动作": "尺寸审定", "图纸id": 19, "操作人": "编审员沈砚"})
    check("对错标原图发起新尺寸审定被拒绝",
          blocked.get("ok") is False and blocked.get("code") == "ORIGINAL_WITHDRAWN"
          and "不得再支持" in blocked.get("message", "") and "CW-1740" in blocked.get("message"),
          str(blocked)[:300])
    blocked_decoy = call("POST", "/api/review-desk/review/FEAT-1740/dimension-check",
                         {"动作": "比例核验", "图纸id": 20})
    check("用另一遗迹重号图办本卷核对被拒绝",
          blocked_decoy.get("ok") is False and blocked_decoy.get("code") == "DRAWING_NOT_IN_WITHDRAWAL")

    vcorr = call("POST", "/api/review-desk/review/FEAT-1740/dimension-check",
                 {"动作": "比例核验", "图纸id": 21, "操作人": "编审员沈砚"})
    check("更正版比例核验 ok 且关联撤回单",
          vcorr.get("ok") is True and vcorr.get("withdrawal_no") == "CW-1740")
    check("三组尺寸链全部闭合", vcorr.get("尺寸链闭合") is True and len(vcorr["checks"]) == 3,
          str(vcorr.get("checks")))
    check("核验换算值 8.40/7.20/0.60",
          [c["换算米"] for c in vcorr["checks"]] == [8.4, 7.2, 0.6])

    # 6. 实测凭证身份核验接口：显式攻击重号陷阱
    section("6. 实测凭证身份认定接口（重号陷阱）")
    verify_ok = call("POST", "/api/review-desk/identity/verify",
                     {"凭证编号": "PZ-1740-01", "候选图纸id": 21})
    check("凭证认定更正版 id=21 属于本图", verify_ok.get("verified") is True)
    verify_decoy = call("POST", "/api/review-desk/identity/verify",
                        {"凭证编号": "PZ-1740-01", "候选图纸id": 20})
    check("凭证拒绝把更正版挂到 FEAT-1741 同编号图 id=20",
          verify_decoy.get("verified") is False
          and "另一遗迹同编号" in verify_decoy.get("reason", ""),
          str(verify_decoy)[:300])

    # 7. 办结撤回
    section("7. 撤回单办结")
    done = call("POST", "/api/review-desk/withdrawals/CW-1740/actions",
                {"action": "办结撤回", "操作人": "编审员沈砚"})
    check("办结成功", done.get("ok") is True and done["withdrawal"]["status"] == "已办结", str(done)[:200])
    dw19b = call("GET", "/api/drawing_archive/19")
    dw21b = call("GET", "/api/drawing_archive/21")
    check("原图封存标记生效", "封存" in dw19b.get("撤回状态", "") and dw19b["可用于新尺寸审定"] is False)
    check("更正版成为唯一核验依据", "唯一" in dw21b.get("生效状态", "") and dw21b["status"] == "已完成")

    # 8. 在更正版上办尺寸审定 → 新意见；旧意见不被替换
    section("8. 更正版尺寸审定（新增意见，不静默替换）")
    before = call("GET", "/api/review-desk/review/FEAT-1740/opinions")
    n_before = len(before["opinions"])
    review_dim = call("POST", "/api/review-desk/review/FEAT-1740/dimension-check",
                      {"动作": "尺寸审定", "图纸id": 21, "操作人": "编审员沈砚"})
    check("更正版尺寸审定成功并生成新意见",
          review_dim.get("ok") is True and review_dim.get("审定意见编号") == f"OP-FEAT-1740-{n_before + 1:02d}")
    after = call("GET", "/api/review-desk/review/FEAT-1740/opinions")
    check("意见数量只增不减", len(after["opinions"]) == n_before + 1)
    first = after["opinions"][0]
    check("第一条测量意见原文原样保留（编号/内容/1:10 依据）",
          first["opinion"]["意见编号"] == "OP-FEAT-1740-01"
          and first["opinion"]["依据图纸比例"] == "1:10"
          and "4.20m" in first["opinion"]["意见内容"])
    last = after["opinions"][-1]
    check("新尺寸审定意见依据 1:20 更正版且可支撑审定",
          last["opinion"]["意见类型"] == "尺寸审定"
          and last["opinion"]["依据图纸id"] == 21
          and last["assessment"]["可支撑尺寸审定"] is True)

    # 9. 原编审号重新打开：证据视图 + 下一步用图
    section("9. 用原编审号重新打开：证据效力与下一步用图")
    reopen1 = call("GET", "/api/review-desk/review/FEAT-1740")
    check("聚合返回全部意见评估", reopen1["opinion_count"] == n_before + 1
          and reopen1["evidence_opinion_count"] >= 2)
    check("撤回单状态已办结", reopen1["withdrawal"]["status"] == "已办结")
    check("下一步用图仍指向 1:20 更正版",
          reopen1["next_scale_drawing"]["drawing_id"] == 21
          and reopen1["next_scale_drawing"]["绘图比例"] == "1:20")
    check("编审卷尺寸审定状态已更新", "更正版" in reopen1["review"].get("尺寸审定状态", ""))
    check("资料校对结果已持久化", reopen1.get("proofreading_result") is not None
          and len(reopen1["proofreading_result"]["可部分校对"]) >= 4)

    # 10. 旧交件号打开原件与当时意见；更正版勘误依据
    section("10. 旧图纸交件号 JJ-1740-01 档案回溯")
    ho = call("GET", "/api/review-desk/handover/JJ-1740-01")
    check("旧交件号可打开", ho.get("ok") is True)
    snap = ho["original_snapshot"]
    check("打开的是当时原件快照（比例仍 1:10，不被改写）",
          snap["id"] == 19 and snap["绘图比例"] == "1:10" and snap["版本标记"].startswith("归档原件"))
    ho_ops = ho["opinions_recorded_then"]
    check("交件号下能看到录过的意见（首条测量意见）",
          any(item["opinion"]["意见编号"] == "OP-FEAT-1740-01" for item in ho_ops),
          str([o["opinion"]["意见编号"] for o in ho_ops]))
    ho_r = call("GET", "/api/review-desk/handover/JJ-1740-01-R1")
    check("更正版交件号保留勘误依据 PZ-1740-01",
          ho_r.get("ok") and ho_r["勘误依据"]["凭证编号"] == "PZ-1740-01"
          and ho_r["original_snapshot"]["绘图比例"] == "1:20")
    ho_decoy = call("GET", "/api/review-desk/handover/JJ-1741-02")
    check("另一遗迹交件号 JJ-1741-02 仍独立可开（未被替换）",
          ho_decoy.get("ok") and ho_decoy["original_snapshot"]["绘图对象"] == "FEAT-1741"
          and ho_decoy["original_snapshot"]["绘图比例"] == "1:20")

    # 11. 幂等：再次录入普通意见不应重复建单
    section("11. 流转后续：第二条意见不重复建单")
    op2 = call("POST", "/api/review-desk/review/FEAT-1740/opinions", {
        "意见类型": "资料校对",
        "意见内容": "核对遗迹编号 FEAT-1740、所属探方 TREN-1740、房址类型与层位著录一致。",
        "录入人": "编审员沈砚",
        "图纸id": 19,
    })
    check("第二条意见成功且未新建撤回单", op2.get("ok") and op2.get("withdrawal_created") is False)
    wd_all = call("GET", "/api/drawing_withdrawal?size=50")
    check("撤回单仍只有 CW-1740 一张", wd_all["total"] == 1 and wd_all["items"][0]["撤回单号"] == "CW-1740")

    print(f"\n================ 验收结果：{PASS} 通过 / {FAIL} 失败 ================")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
