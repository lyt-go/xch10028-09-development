"""遗迹编审卷 -- FEAT-1740 原编审号聚合的编审单与意见容器。

意见与撤回流转的领域逻辑在 app.services.review_desk，
本服务只把编审卷注册进统一资源路由（列表/登记/通用动作）。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EditorialReviewService(BaseModuleService):
    MODULE = "editorial_review"
    ENTITY = "遗迹编审卷"
    LIST_FIELDS = [
        "编审编号", "编审卷号", "遗迹编号", "遗址编号", "编审人",
        "编审阶段", "选定图纸编号", "选定图纸比例", "旧图纸交件号", "撤回单号",
    ]
    REQUIRED_FIELDS = ["编审编号", "遗迹编号"]
    STATUS_ORDER = ["待编审", "编审中", "撤回流转中", "校对审定中", "已办结"]
    ACTION_RULES = {
        "开始编审": "编审中",
        "送出撤回": "撤回流转中",
        "进入校对审定": "校对审定中",
        "办结编审": "已办结",
    }
    NEGATIVE_ACTIONS = []
    LINK_FIELD = "遗迹编号"
    LINK_TARGET = "feature_record"
    LINK_TARGET_FIELD = "遗迹编号"
