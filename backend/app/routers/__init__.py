"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

review_desk 必须排在 resource 之前注册：它的 /api/review-desk/<段> 路径
与资源路由 /api/{module}/{entry_id} 同构，先注册才能保证专用接口命中。
"""
from __future__ import annotations

from app.routers import resource, review_desk

ROUTERS = [review_desk, resource]
