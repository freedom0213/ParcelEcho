from sqlalchemy.orm import Session

from app.auth.models import Account
from app.orders.schemas import OrderDetail
from app.orders.service import order_detail
from .repository import list_events
from .schemas import EventView, TrackingView


def tracking_detail(db: Session, user: Account, number: str) -> TrackingView:
    """复用订单归属校验，按同一批事件生成详情状态和地图依据。"""
    order = OrderDetail.model_validate(order_detail(db, user, number))
    events = [EventView.model_validate(row) for row in list_events(db, number)]
    if events:
        order.status = events[0].status
    return TrackingView(order=order, events=events)
