from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import require_role
from . import repository
from .models import Order


def list_orders(db: Session, user: Account) -> list[Order]:
    """返回当前买家的订单列表，供 HTTP 和后续 AI 工具共用。"""
    require_role(user, "buyer")
    return repository.list_owned(db, user.id)


def order_detail(db: Session, user: Account, number: str) -> Order:
    """订单不存在和订单归属其他买家时，统一返回不可见。"""
    require_role(user, "buyer")
    order = repository.get_owned(db, user.id, number)
    if order is None:
        raise HTTPException(404, "订单不存在或不可见")
    return order
