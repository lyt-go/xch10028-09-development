"""比例错图撤回单 -- 接上错标原图与 1:20 更正版的流转单据。

通用资源动作委托给 ReviewDeskService 的跨模块事务流转，
保证撤回单状态、图纸封存/生效标记与编审卷日志在同一事务内更新。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class DrawingWithdrawalService(BaseModuleService):
    MODULE = "drawing_withdrawal"
    ENTITY = "比例错图撤回单"
    LIST_FIELDS = [
        "撤回单号", "编审编号", "遗迹编号",
        "原图绘图编号", "原图标注比例", "原图交件号",
        "更正版绘图编号", "更正版比例", "更正版交件号",
        "实测凭证编号", "撤回原因",
    ]
    REQUIRED_FIELDS = ["撤回单号", "编审编号"]
    STATUS_ORDER = ["撤回中", "核验通过", "已办结", "已驳回"]
    ACTION_RULES = {
        "核验凭证": "核验通过",
        "办结撤回": "已办结",
        "驳回更正": "已驳回",
    }
    NEGATIVE_ACTIONS = ["驳回更正"]
    LINK_FIELD = "编审编号"
    LINK_TARGET = "editorial_review"
    LINK_TARGET_FIELD = "编审编号"

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        # 延迟导入避免服务注册表与编审台之间的循环依赖
        from app.services.review_desk import desk

        return desk.order_action_by_id(entry_id, action)
