from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.auth.dependencies import CurrentAccount, Database, SupportAccount
from app.orders.service import order_detail
from .notifications import ReadShippingNotifications, ShippingNotification, list_notifications, mark_notifications_read
from .parcels import select_order_parcel, tracking_for_parcel
from .schemas import TrackingView
from .service import tracking_detail
from . import support

router = APIRouter(prefix="/api", tags=["物流轨迹"])


@router.get("/orders/{number}/parcels", response_model=list[support.ParcelChoice])
def order_parcels(number: str, user: CurrentAccount, db: Database):
    """为买家列出其本人订单内的运单。"""
    return support.buyer_order_parcels(db, order_detail(db, user, number))


@router.get("/support/parcels", response_model=support.SupportParcelPage)
def support_parcels(filters: Annotated[support.ParcelQuery, Query()], user: SupportAccount, db: Database):
    """为授权客服提供包裹查询。"""
    return support.list_support_parcels(db, filters)


@router.get("/support/parcels/{parcel_id}", response_model=support.SupportParcelDetail)
def support_parcel(parcel_id: Annotated[int, Path(gt=0, le=2**63 - 1)], user: SupportAccount, db: Database):
    """提供对应包裹的物流事件、凭证和工单摘要。"""
    return support.support_parcel_detail(db, parcel_id)


@router.get("/orders/{number}/tracking", response_model=TrackingView)
def tracking(number: str, user: CurrentAccount, db: Database,
             parcel_id: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None) -> TrackingView:
    """买家可选择本人订单的目标包裹，旧订单级链接保持可读。"""
    if parcel_id is not None:
        order_detail(db, user, number)
        return tracking_for_parcel(db, select_order_parcel(db, number, parcel_id))
    return tracking_detail(db, user, number)


@router.get("/buyer/logistics-notifications", response_model=list[ShippingNotification])
def buyer_logistics_notifications(user: CurrentAccount, db: Database):
    return list_notifications(db, user)


@router.post("/buyer/logistics-notifications/read", status_code=204)
def read_logistics_notifications(data: ReadShippingNotifications, user: CurrentAccount, db: Database):
    mark_notifications_read(db, user, data.ids)
