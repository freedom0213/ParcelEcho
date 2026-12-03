from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.assistant.repository import owned_handoff
from app.auth.models import Account
from app.auth.service import require_role
from app.orders.service import order_detail
from . import repository
from .models import Ticket, TicketCase, TicketEvent
from .schemas import BuyerTicket, PublishFeedback, SupportTicket, TicketEventView

PENDING = "待核实"
IN_PROGRESS = "核实中"
WAITING_BUYER = "待买家确认"
RESOLVED = "已解决"


def _append(db: Session, ticket: Ticket, kind: str, message: str, *,
            outcome: str | None = None, report_id: int | None = None) -> None:
    db.add(TicketEvent(ticket_id=ticket.id, kind=kind, text=message,
                       occurred_at=datetime.now(timezone.utc).isoformat(), outcome=outcome,
                       source_report_id=report_id))


def _ticket(db: Session, ticket_id: int) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(404, "工单不存在或不可见")
    return ticket


def _buyer_view(db: Session, ticket: Ticket) -> BuyerTicket:
    events = [TicketEventView.model_validate(event).model_copy(update={"source_report_id": None})
              for event in repository.ticket_events(db, ticket.id)
              if event.kind != "station_report"]
    return BuyerTicket(id=ticket.id, order_number=ticket.order_number, status=ticket.status, events=events)


def _write_lock(db: Session) -> None:
    """序列化 SQLite 短写入，让重复提交、发布和结单共用状态检查。"""
    db.execute(text("BEGIN IMMEDIATE"))


def list_tickets(db: Session, user: Account) -> list[Ticket]:
    """仅后台账号可读取工单队列。"""
    require_role(user, "support")
    return repository.list_tickets(db)


def submit_ticket(db: Session, user: Account, number: str) -> BuyerTicket:
    """买家确认提交后，每个调查编号最多创建一张工单。"""
    require_role(user, "buyer")
    _write_lock(db)
    handoff = owned_handoff(db, number, user.id)
    if not handoff:
        raise HTTPException(404, "没有可提交的调查")
    order_detail(db, user, handoff.order_number)
    ticket = repository.ticket_by_investigation(db, number)
    if ticket is None:
        ticket = Ticket(order_number=handoff.order_number, status=PENDING)
        db.add(ticket)
        db.flush()
        db.add(TicketCase(ticket_id=ticket.id, investigation_id=number))
        _append(db, ticket, "submitted", "已提交，待客服核实。")
    db.commit()
    return _buyer_view(db, ticket)


def buyer_tickets(db: Session, user: Account, number: str) -> list[BuyerTicket]:
    """从原订单显示公开进展和客服回复。"""
    order_detail(db, user, number)
    return [_buyer_view(db, ticket) for ticket in repository.order_tickets(db, number)]


def confirm_resolution(db: Session, user: Account, ticket_id: int) -> BuyerTicket:
    """仅订单所属买家确认已解决后关闭工单，重复确认返回原结果。"""
    require_role(user, "buyer")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    order_detail(db, user, ticket.order_number)
    if ticket.status == WAITING_BUYER:
        ticket.status = RESOLVED
        _append(db, ticket, "resolved", "买家已确认问题解决。")
    elif ticket.status != RESOLVED:
        raise HTTPException(409, "工单还在核实中")
    db.commit()
    return _buyer_view(db, ticket)


def support_detail(db: Session, user: Account, ticket_id: int) -> SupportTicket:
    """把 AI 证据、原话和内部报告提供给客服。"""
    require_role(user, "support")
    ticket = _ticket(db, ticket_id)
    handoff = repository.source_investigation(db, ticket.id)
    return SupportTicket(id=ticket.id, order_number=ticket.order_number, status=ticket.status,
                         investigation_id=handoff.number if handoff else None,
                         question=handoff.question if handoff else None,
                         evidence=handoff.evidence if handoff else None,
                         events=[TicketEventView.model_validate(e) for e in repository.ticket_events(db, ticket.id)])


def start_review(db: Session, user: Account, ticket_id: int) -> SupportTicket:
    """开始核实并向买家显示进度。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    if ticket.status == PENDING:
        ticket.status = IN_PROGRESS
        _append(db, ticket, "started", "客服正在核实包裹交接情况。")
    elif ticket.status != IN_PROGRESS:
        raise HTTPException(409, "当前工单无法开始核实")
    db.commit()
    return support_detail(db, user, ticket_id)


def record_station_report(db: Session, ticket_id: int, outcome: str) -> int:
    """本地演示脚本写入驿站内部报告，等待客服复核后公开答复。"""
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    if ticket.status != IN_PROGRESS:
        raise HTTPException(409, "请先由客服开始核实")
    reports = {
        "found": "模拟驿站反馈：已按运单核对面单，在 B-03 货架找到包裹，可以前往领取。",
        "missing": "模拟驿站反馈：已按运单检查货架，暂未找到包裹，仍需核对快递交接。",
    }
    if outcome not in reports:
        raise HTTPException(422, "未知核实结果")
    existing = repository.ticket_events(db, ticket.id)
    used = {event.source_report_id for event in existing}
    fresh = next((e for e in reversed(existing) if e.kind == "station_report" and e.id not in used), None)
    if fresh is None or fresh.outcome != outcome:
        _append(db, ticket, "station_report", reports[outcome], outcome=outcome)
    db.commit()
    return ticket_id


def publish_feedback(db: Session, user: Account, ticket_id: int, data: PublishFeedback) -> SupportTicket:
    """依据该工单的驿站反馈发布一次公开回复。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    events = repository.ticket_events(db, ticket.id)
    if any(e.source_report_id == data.report_id for e in events):
        db.commit()
        return support_detail(db, user, ticket_id)
    report = next((e for e in events if e.id == data.report_id and e.kind == "station_report"), None)
    message = data.text.strip()
    if ticket.status != IN_PROGRESS or report is None or not message:
        raise HTTPException(409, "请先选择本工单的核实反馈并填写回复")
    if report.outcome == "found":
        ticket.status = WAITING_BUYER
    _append(db, ticket, "reply", message, outcome=report.outcome, report_id=report.id)
    db.commit()
    return support_detail(db, user, ticket_id)
