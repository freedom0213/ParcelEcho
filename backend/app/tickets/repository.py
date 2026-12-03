from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assistant.models import InvestigationHandoff
from .models import Ticket, TicketCase, TicketEvent


def list_tickets(db: Session) -> list[Ticket]:
    """按最新创建顺序返回工单。"""
    return list(db.scalars(select(Ticket).order_by(Ticket.id.desc())))


def order_tickets(db: Session, number: str) -> list[Ticket]:
    """按订单读取已有工单。调用方先校验订单归属。"""
    return list(db.scalars(select(Ticket).where(Ticket.order_number == number).order_by(Ticket.id.desc())))


def ticket_by_investigation(db: Session, number: str) -> Ticket | None:
    """找到同一次调查已经创建的工单。"""
    return db.scalar(select(Ticket).join(TicketCase).where(TicketCase.investigation_id == number))


def source_investigation(db: Session, ticket_id: int) -> InvestigationHandoff | None:
    """获取买家确认提交的原话和 AI 证据。"""
    return db.scalar(select(InvestigationHandoff).join(TicketCase).where(TicketCase.ticket_id == ticket_id))


def ticket_events(db: Session, ticket_id: int) -> list[TicketEvent]:
    """按照事件写入次序返回处理记录。"""
    return list(db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == ticket_id).order_by(TicketEvent.id)))
