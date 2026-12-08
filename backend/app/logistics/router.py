from fastapi import APIRouter

from app.auth.dependencies import CurrentAccount, Database
from .notifications import ReadShippingNotifications, ShippingNotification, list_notifications, mark_notifications_read
from .schemas import TrackingView
from .service import tracking_detail

router = APIRouter(prefix="/api", tags=["物流轨迹"])


@router.get("/orders/{number}/tracking", response_model=TrackingView)
def tracking(number: str, user: CurrentAccount, db: Database) -> TrackingView:
    """查询登录买家可见的订单和物流轨迹。"""
    return tracking_detail(db, user, number)


@router.get("/buyer/logistics-notifications", response_model=list[ShippingNotification])
def buyer_logistics_notifications(user: CurrentAccount, db: Database):
    return list_notifications(db, user)


@router.post("/buyer/logistics-notifications/read", status_code=204)
def read_logistics_notifications(data: ReadShippingNotifications, user: CurrentAccount, db: Database):
    mark_notifications_read(db, user, data.ids)
