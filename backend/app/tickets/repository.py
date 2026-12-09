from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assistant.models import InvestigationHandoff
from app.orders.models import Order
from .models import PUBLIC_TICKET_EVENT_KINDS, Ticket, TicketCase, TicketEvent, TicketForm, TicketRead


def list_tickets(db: Session):
    """批量读取工单标题及每张工单最近一条公开进展。"""
    latest = (select(TicketEvent.id).where(TicketEvent.ticket_id == Ticket.id,
                                           TicketEvent.kind.in_(PUBLIC_TICKET_EVENT_KINDS))
              .order_by(TicketEvent.id.desc()).limit(1).correlate(Ticket).scalar_subquery())
    query = (select(Ticket, TicketEvent.kind, TicketEvent.occurred_at, TicketEvent.id, TicketForm.title, TicketForm.issue_type)
             .outerjoin(TicketEvent, TicketEvent.id == latest)
             .outerjoin(TicketForm, TicketForm.ticket_id == Ticket.id).order_by(Ticket.id.desc()))
    return db.execute(query).all()


def tickets_awaiting_reopen(db: Session) -> set[int]:
    decisions = select(TicketEvent.ticket_id, TicketEvent.kind).where(
        TicketEvent.kind.in_(("reopen_requested", "reopened", "reopen_rejected")),
    ).order_by(TicketEvent.id)
    latest = {ticket_id: kind for ticket_id, kind in db.execute(decisions)}
    return {ticket_id for ticket_id, kind in latest.items() if kind == "reopen_requested"}


def verification_follow_up_counts(db: Session) -> dict[int, int]:
    """批量统计工单未完成的内部跟进事项。"""
    query = select(TicketEvent).where(TicketEvent.kind == "verification_note",
                                      (TicketEvent.outcome.is_(None) | (TicketEvent.outcome == "follow_up_pending")))
    counts: dict[int, int] = {}
    for note in db.scalars(query):
        if note.follow_up_pending:
            counts[note.ticket_id] = counts.get(note.ticket_id, 0) + 1
    return counts


def order_tickets(db: Session, number: str) -> list[Ticket]:
    """按订单读取已有工单。调用方先校验订单归属。"""
    return list(db.scalars(select(Ticket).where(Ticket.order_number == number).order_by(Ticket.id.desc())))


def buyer_ticket_rows(db: Session, buyer_id: int, number: str | None = None):
    query = (select(Ticket, Order, TicketForm, TicketRead.event_id).join(Order, Ticket.order_number == Order.number)
             .outerjoin(TicketForm, TicketForm.ticket_id == Ticket.id).outerjoin(TicketRead, TicketRead.ticket_id == Ticket.id)
             .where(Order.buyer_id == buyer_id))
    if number:
        query = query.where(Order.number == number)
    return db.execute(query.order_by(Ticket.id.desc())).all()


def public_events_by_ticket(db: Session, buyer_id: int, number: str | None = None) -> dict[int, list[TicketEvent]]:
    """按工单获取买家可以看到的事件，内部材料通过公开事件白名单隔离。"""
    query = select(TicketEvent).join(Ticket).join(Order, Ticket.order_number == Order.number).where(
        Order.buyer_id == buyer_id, TicketEvent.kind.in_(PUBLIC_TICKET_EVENT_KINDS),
    )
    if number:
        query = query.where(Order.number == number)
    events: dict[int, list[TicketEvent]] = {}
    for event in db.scalars(query.order_by(TicketEvent.id)):
        events.setdefault(event.ticket_id, []).append(event)
    return events


def ticket_by_investigation(db: Session, number: str) -> Ticket | None:
    """找到同一次调查已经创建的工单。"""
    return db.scalar(select(Ticket).join(TicketCase).where(TicketCase.investigation_id == number))


def source_investigation(db: Session, ticket_id: int) -> InvestigationHandoff | None:
    """获取买家确认提交的原话和 AI 证据。"""
    return db.scalar(select(InvestigationHandoff).join(TicketCase).where(TicketCase.ticket_id == ticket_id))


def ticket_events(db: Session, ticket_id: int) -> list[TicketEvent]:
    """按照事件写入次序返回处理记录。"""
    return list(db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == ticket_id).order_by(TicketEvent.id)))
