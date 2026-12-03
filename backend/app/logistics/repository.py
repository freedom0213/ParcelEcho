from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import TrackingEvent


def list_events(db: Session, number: str) -> list[TrackingEvent]:
    """按发生时间倒序，同一时刻以运单内的事件序号稳定排序。"""
    query = select(TrackingEvent).where(TrackingEvent.order_number == number).order_by(
        TrackingEvent.occurred_at.desc(), TrackingEvent.sequence.desc()
    )
    return list(db.scalars(query))
