"""遗迹编审 × 比例错图撤回流转 专用接口。

所有业务判断在 app.services.review_desk，路由层只做参数分派与状态码转换。
接口清单：
  GET  /api/review-desk/scenario                 默认打开 FEAT-1740 场景聚合
  GET  /api/review-desk/review/{review_no}        用原编审号重新打开编审卷
  GET  /api/review-desk/review/{review_no}/opinions
  POST /api/review-desk/review/{review_no}/opinions   录入意见（首条触发撤回单）
  POST /api/review-desk/review/{review_no}/proofreading  办理资料校对
  POST /api/review-desk/review/{review_no}/dimension-check 尺寸核对/比例核验/尺寸审定
  GET  /api/review-desk/handover/{handover_no}   旧图纸交件号打开原件与当时意见
  POST /api/review-desk/identity/verify           实测凭证身份认定（含重号陷阱）
  GET  /api/review-desk/withdrawals/{withdrawal_no}
  POST /api/review-desk/withdrawals/{withdrawal_no}/actions  核验/办结/驳回
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.review_desk import ReviewNotFound, desk

router = APIRouter(prefix="/api/review-desk", tags=["遗迹编审-比例错图撤回流转"])


class OpinionPayload(BaseModel):
    意见类型: str = "文字意见"
    意见内容: str
    录入人: str | None = None
    图纸id: int | None = None
    # 常用测量字段（可空）
    图上毫米: float | None = None
    标注比例: str | None = None
    换算米: float | None = None
    现场实测米: float | None = None
    结论倾向: str | None = None
    部位: str | None = None


class StagePayload(BaseModel):
    操作人: str | None = None
    动作: str = "比例核验"  # 比例核验 | 尺寸审定
    图纸id: int | None = None
    remark: str | None = None


class ProofreadPayload(BaseModel):
    操作人: str | None = None


class IdentityPayload(BaseModel):
    凭证编号: str = "PZ-1740-01"
    候选图纸id: int = 21


class OrderActionPayload(BaseModel):
    action: str
    remark: str | None = None
    操作人: str | None = None


def _payload_dict(payload: BaseModel) -> dict[str, Any]:
    return {key: value for key, value in payload.model_dump().items() if value is not None}


@router.get("/scenario")
def scenario_default() -> dict[str, Any]:
    return desk.reopen("FEAT-1740")


@router.get("/review/{review_no}")
def reopen_review(review_no: str) -> dict[str, Any]:
    try:
        return desk.reopen(review_no)
    except ReviewNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/review/{review_no}/opinions")
def list_opinions(review_no: str) -> dict[str, Any]:
    try:
        data = desk.reopen(review_no)
    except ReviewNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "编审号": review_no, "opinions": data["opinions"]}


@router.post("/review/{review_no}/opinions")
def add_opinion(review_no: str, payload: OpinionPayload) -> dict[str, Any]:
    try:
        return desk.add_opinion(review_no, _payload_dict(payload))
    except ReviewNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/review/{review_no}/proofreading")
def run_proofreading(review_no: str, payload: ProofreadPayload) -> dict[str, Any]:
    try:
        return desk.run_proofreading(review_no, _payload_dict(payload))
    except ReviewNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/review/{review_no}/dimension-check")
def dimension_check(review_no: str, payload: StagePayload) -> dict[str, Any]:
    try:
        return desk.dimension_check(review_no, _payload_dict(payload))
    except ReviewNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/handover/{handover_no}")
def open_handover(handover_no: str) -> dict[str, Any]:
    result = desk.open_handover(handover_no)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("message", "交件号不存在"))
    return result


@router.post("/identity/verify")
def verify_identity(payload: IdentityPayload) -> dict[str, Any]:
    return desk.verify_attachment(_payload_dict(payload))


@router.get("/withdrawals/{withdrawal_no}")
def get_withdrawal(withdrawal_no: str) -> dict[str, Any]:
    order = desk.get_order(withdrawal_no)
    if order is None:
        raise HTTPException(status_code=404, detail=f"比例错图撤回单 {withdrawal_no} 不存在")
    return {"ok": True, "withdrawal": order}


@router.post("/withdrawals/{withdrawal_no}/actions")
def order_action(withdrawal_no: str, payload: OrderActionPayload) -> dict[str, Any]:
    return desk.order_action_by_no(
        withdrawal_no, payload.action.strip(), _payload_dict(payload)
    )
