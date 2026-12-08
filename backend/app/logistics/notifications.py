from hashlib import sha256
from json import dumps
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import require_role
from app.orders.models import Order
from .models import ShippingNotificationRead, TrackingEvent
from .scenarios import shipment_stage

TITLES = {"待取件": "包裹已到达驿站", "已签收": "包裹已签收", "运输异常": "包裹运输异常"}
NOTIFIABLE = (*TITLES, "驿站代收")
NotificationId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class ShippingNotification(BaseModel):
    id: NotificationId
    order_number: str
    title: str
    summary: str
    status: str
    occurred_at: str
    unread: bool


class ReadShippingNotifications(BaseModel):
    ids: list[NotificationId] = Field(min_length=1, max_length=200)


def _owned_scans(db: Session, buyer_id: int):
    return db.execute(
        select(TrackingEvent, Order.product)
        .join(Order, Order.number == TrackingEvent.order_number)
        .where(Order.buyer_id == buyer_id, TrackingEvent.status.in_(NOTIFIABLE))
        .order_by(TrackingEvent.occurred_at.desc(), TrackingEvent.order_number, TrackingEvent.sequence.desc())
    )


def _notification_id(scan: TrackingEvent) -> str:
    identity = [scan.order_number, scan.sequence, scan.occurred_at, shipment_stage(scan.status)]
    return sha256(dumps(identity).encode()).hexdigest()


def list_notifications(db: Session, user: Account) -> list[ShippingNotification]:
    require_role(user, "buyer")
    seen = set(db.scalars(select(ShippingNotificationRead.notification_id)
                          .where(ShippingNotificationRead.buyer_id == user.id)))
    notices = []
    for scan, product in _owned_scans(db, user.id):
        identifier = _notification_id(scan)
        status = shipment_stage(scan.status)
        notices.append(ShippingNotification(id=identifier, order_number=scan.order_number,
                                           title=TITLES[status], summary=f"{product} · {scan.description}",
                                           status=status, occurred_at=scan.occurred_at, unread=identifier not in seen))
    return notices


def mark_notifications_read(db: Session, user: Account, ids: list[str]) -> None:
    require_role(user, "buyer")
    db.execute(text("BEGIN IMMEDIATE"))
    requested = set(ids)
    owned = {_notification_id(scan) for scan, _ in _owned_scans(db, user.id)}
    if not requested.issubset(owned):
        raise HTTPException(404, "物流通知不存在或不可见")
    db.execute(insert(ShippingNotificationRead).on_conflict_do_nothing(), [
        {"buyer_id": user.id, "notification_id": identifier} for identifier in requested
    ])
    db.commit()
