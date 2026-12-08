from sqlalchemy.orm import Session

from app.auth.models import Account
from app.orders.models import Order
from app.orders.schemas import OrderDetail
from app.orders.service import order_detail
from .repository import list_events
from .scenarios import DOOR_DELIVERIES, JIANGHUAI_ADDRESS, ROUTES, shipment_stage
from .schemas import DemoDelivery, EventView, PlannedNode, TrackingView

# 第一批演示库已保存示意坐标。按原节点补充杭州的演示点位（高德 GCJ-02），
# 旧库和新推进的事件均可显示，无需改写订单或物流记录。
DEMO_COORDINATES = {
    (52, 194): (120.136, 30.193),
    (151, 155): (120.165, 30.215),
    (258, 101): (120.199, 30.249),
    (343, 58): (120.217, 30.277),
}

def tracking_detail(db: Session, user: Account, number: str) -> TrackingView:
    return tracking_for_order(db, order_detail(db, user, number))


def tracking_for_order(db: Session, authorized_order: Order) -> TrackingView:
    """由调用方提供已校验访问权限的订单。"""
    order = OrderDetail.model_validate(authorized_order)
    number = order.number
    events = [EventView.model_validate(row) for row in list_events(db, number)]
    delivery = None
    route = ROUTES.get(number)
    remaining = []
    if route:
        _, origin, origin_coordinates = route[0]
        delivery = DemoDelivery(
            origin=origin, destination=DOOR_DELIVERIES.get(number, JIANGHUAI_ADDRESS),
            origin_coordinates=origin_coordinates, destination_coordinates=route[-1][2],
            destination_is_approximate=number not in DOOR_DELIVERIES,
        )
        by_scan = {sequence: (location, coordinates) for sequence, location, coordinates in route}
        passed = {4 if event.sequence == 5 else event.sequence for event in events}
        last = max((index for index, (seq, _, _) in enumerate(route) if seq in passed), default=-1)
        remaining = [PlannedNode(location=location, coordinates=coordinates)
                     for _, location, coordinates in route[last + 1:]]
    for event in events:
        key = (event.map_x, event.map_y)
        sequence = 4 if event.sequence == 5 else event.sequence
        if route and sequence in by_scan:
            event.location, event.coordinates = by_scan[sequence]
        else:
            event.coordinates = DEMO_COORDINATES.get(key)
    if events:
        order.status = shipment_stage(events[0].status)
    if number in DOOR_DELIVERIES or any(e.source == "上门签收记录" for e in events):
        mode = "door"
    elif route or any(e.status == "驿站代收" or e.source == "驿站取件记录" for e in events):
        mode = "station"
    else:
        mode = "unknown"
    return TrackingView(order=order, events=events, delivery=delivery, delivery_mode=mode, remaining_nodes=remaining)
