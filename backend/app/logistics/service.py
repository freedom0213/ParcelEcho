from sqlalchemy.orm import Session

from app.auth.models import Account
from app.orders.schemas import OrderDetail
from app.orders.service import order_detail
from .repository import list_events
from .schemas import EventView, TrackingView

# 第一批演示库已保存示意坐标。按原节点补充杭州的演示点位（高德 GCJ-02），
# 旧库和新推进的事件均可显示，无需改写订单或物流记录。
DEMO_COORDINATES = {
    (52, 194): (120.136, 30.193),
    (151, 155): (120.165, 30.215),
    (258, 101): (120.199, 30.249),
    (343, 58): (120.217, 30.277),
}


def tracking_detail(db: Session, user: Account, number: str) -> TrackingView:
    """复用订单归属校验，按同一批事件生成详情状态和地图依据。"""
    order = OrderDetail.model_validate(order_detail(db, user, number))
    events = [EventView.model_validate(row) for row in list_events(db, number)]
    for event in events:
        event.coordinates = DEMO_COORDINATES.get((event.map_x, event.map_y))
    if events:
        order.status = events[0].status
    return TrackingView(order=order, events=events)
