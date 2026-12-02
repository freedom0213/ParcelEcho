from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Ticket


def list_tickets(db: Session) -> list[Ticket]:
    """按最新创建顺序返回工单。"""
    return list(db.scalars(select(Ticket).order_by(Ticket.id.desc())))
