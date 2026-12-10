from typing import Annotated

from fastapi import APIRouter, Query

from app.auth.dependencies import CurrentAccount, Database, SupportAccount
from . import service, support
from .schemas import OrderDetail, OrderSummary

router = APIRouter(prefix="/api/orders", tags=["买家订单"])
support_router = APIRouter(prefix="/api/support/orders", tags=["客服订单查询"])


@router.get("", response_model=list[OrderSummary])
def list_orders(user: CurrentAccount, db: Database):
    """列出登录买家自己的订单。"""
    return service.list_orders(db, user)


@router.get("/{number}", response_model=OrderDetail)
def order_detail(number: str, user: CurrentAccount, db: Database):
    """按订单号查看已授权的详情。"""
    return service.order_detail(db, user, number)


@support_router.get("", response_model=support.SupportOrderPage)
def list_support_orders(filters: Annotated[support.SupportOrderQuery, Query()], user: SupportAccount, db: Database):
    """为授权客服提供只读的后台订单分页查询。"""
    return support.list_support_orders(db, filters)


@support_router.get("/{number}", response_model=support.SupportOrderDetail)
def support_order_detail(number: str, user: SupportAccount, db: Database):
    """为授权客服提供脱敏详情和可跳转的关联工单摘要。"""
    return support.support_order_detail(db, number)
