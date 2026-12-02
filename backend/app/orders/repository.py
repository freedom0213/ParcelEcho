from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Order


def list_owned(db: Session, buyer_id: int) -> list[Order]:
    """仅在所属买家范围内按下单日期和单号稳定排序。"""
    query = select(Order).where(Order.buyer_id == buyer_id).order_by(
        Order.ordered_on.desc(), Order.number.desc()
    )
    return list(db.scalars(query))


def get_owned(db: Session, buyer_id: int, number: str) -> Order | None:
    """归属条件直接进入查询，避免取出其他账号的数据。"""
    return db.scalar(select(Order).where(Order.buyer_id == buyer_id, Order.number == number))
