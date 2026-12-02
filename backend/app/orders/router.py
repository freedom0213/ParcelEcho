from fastapi import APIRouter

from app.auth.dependencies import CurrentAccount, Database
from . import service
from .schemas import OrderDetail, OrderSummary

router = APIRouter(prefix="/api/orders", tags=["买家订单"])


@router.get("", response_model=list[OrderSummary])
def list_orders(user: CurrentAccount, db: Database):
    """列出登录买家自己的订单。"""
    return service.list_orders(db, user)


@router.get("/{number}", response_model=OrderDetail)
def order_detail(number: str, user: CurrentAccount, db: Database):
    """按订单号查看已授权的详情。"""
    return service.order_detail(db, user, number)
