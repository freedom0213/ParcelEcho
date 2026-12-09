from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.assistant.repository import owned_handoff
from app.auth.models import Account
from app.auth.service import require_role
from app.logistics.scenarios import shipment_stage
from app.orders.models import Order
from app.orders.service import order_detail
from . import repository
from .evidence_version import evidence_version, require_current_evidence
from .models import PUBLIC_TICKET_EVENT_KINDS, Ticket, TicketAssignment, TicketCase, TicketEvent, TicketForm, TicketRead
from .schemas import (AssignTicket, BuyerTicket, BuyerTicketDetail, BuyerTicketSummary, CreateTicket, PublishFeedback,
                      ReopenDecision, SupportMessage, SupportTicket, SupportTicketSummary, TicketDraft, TicketEventView,
                      TicketAccess, TicketAssignmentView, TicketNotification, TicketPriority, TicketStaff, VerificationNote)

PENDING = "待核实"
IN_PROGRESS = "核实中"
WAITING_BUYER = "待买家确认"
WAITING_MESSAGE = "待买家补充"
RESOLVED = "已解决"
CLOSED = "已关闭"
REOPENABLE = {WAITING_BUYER, RESOLVED, CLOSED}
NOTIFICATIONS = {"reply": "客服已回复", "completed": "工单已处理完成", "closed": "工单已关闭",
                 "reopened": "工单已重新开启", "reopen_rejected": "重新开启申请已审核"}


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


def _owned_ticket(db: Session, user: Account, ticket_id: int) -> tuple[Ticket, Order]:
    require_role(user, "buyer")
    ticket = _ticket(db, ticket_id)
    try:
        return ticket, order_detail(db, user, ticket.order_number)
    except HTTPException as error:
        if error.status_code != 404:
            raise
        raise HTTPException(404, "工单不存在或不可见") from None


def _reopen_pending(events: list[TicketEvent] | list[TicketEventView]) -> bool:
    decision = next((event.kind for event in reversed(events)
                     if event.kind in {"reopen_requested", "reopened", "reopen_rejected"}), None)
    return decision == "reopen_requested"


def _public_events(events: list[TicketEvent]) -> list[TicketEventView]:
    """仅保留定义为公开的进展，并隐藏内部反馈引用。"""
    return [TicketEventView.model_validate(event).model_copy(update={"source_report_id": None})
            for event in events if event.kind in PUBLIC_TICKET_EVENT_KINDS]


def _buyer_view(db: Session, ticket: Ticket) -> BuyerTicket:
    events = _public_events(repository.ticket_events(db, ticket.id))
    return BuyerTicket(id=ticket.id, order_number=ticket.order_number, status=ticket.status, events=events)


def _write_lock(db: Session) -> None:
    """序列化 SQLite 短写入，让重复提交、发布和结单共用状态检查。"""
    db.execute(text("BEGIN IMMEDIATE"))


def _ticket_access(user: Account, ticket: Ticket, assignee: Account | None, reopen_pending: bool) -> TicketAccess:
    """计算当前客服的领取、分派和处理权限。"""
    actionable = ticket.status not in {RESOLVED, CLOSED} or reopen_pending
    return TicketAccess(
        assignee=TicketStaff.model_validate(assignee) if assignee else None,
        priority=ticket.priority,
        can_claim=actionable and ticket.assignee_id is None,
        can_assign=actionable and user.role == "admin",
        can_process=ticket.assignee_id is not None and (ticket.assignee_id == user.id or user.role == "admin"),
    )


def _require_assignee(user: Account, ticket: Ticket) -> None:
    """在工单写入口和内部资料读取入口校验人员归属。"""
    if ticket.assignee_id is None:
        raise HTTPException(409, {"code": "ticket_unassigned", "message": "请先领取或分配这张工单。"})
    if ticket.assignee_id != user.id and user.role != "admin":
        raise HTTPException(403, {"code": "ticket_assigned_elsewhere", "message": "这张工单由其他客服负责。"})


def _eligible_for_assignment(db: Session, ticket: Ticket) -> None:
    """让进行中的工单和待审核的重开申请可以进入待领取池。"""
    if ticket.status in {RESOLVED, CLOSED} and not _reopen_pending(repository.ticket_events(db, ticket.id)):
        raise HTTPException(409, "已结束且无待审核申请的工单不能领取或转派。")


def _save_assignment(db: Session, ticket: Ticket, actor: Account, assignee_id: int, action: str, reason: str) -> None:
    """原子保存当前负责人及内部归属历史；既有跟进事项仍由该工单负责人办理。"""
    db.add(TicketAssignment(ticket_id=ticket.id, previous_assignee_id=ticket.assignee_id,
                            assignee_id=assignee_id, actor_id=actor.id, action=action, reason=reason,
                            occurred_at=datetime.now(timezone.utc).isoformat()))
    ticket.assignee_id = assignee_id
    db.commit()


def claim_ticket(db: Session, user: Account, ticket_id: int) -> SupportTicket:
    """领取公共队列中的工单，保持原业务状态。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    if ticket.assignee_id is not None:
        if ticket.assignee_id == user.id:
            return support_detail(db, user, ticket_id, preview=True)
        raise HTTPException(409, {"code": "ticket_assignment_changed", "message": "这张工单已被其他客服领取。"})
    _eligible_for_assignment(db, ticket)
    _save_assignment(db, ticket, user, user.id, "claim", "")
    return support_detail(db, user, ticket_id, preview=True)


def assign_ticket(db: Session, user: Account, ticket_id: int, data: AssignTicket) -> SupportTicket:
    """管理员分派或转派给启用的客服，并拒绝覆盖更新后的负责人。"""
    require_role(user, "admin")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _eligible_for_assignment(db, ticket)
    if ticket.assignee_id != data.previous_assignee_id:
        raise HTTPException(409, {"code": "ticket_assignment_changed", "message": "负责人已更新，请刷新后重试。"})
    target = db.get(Account, data.assignee_id)
    if not target or not target.enabled or target.role not in {"support", "admin"}:
        raise HTTPException(422, "请选择已启用的客服账号。")
    if target.id != ticket.assignee_id:
        action = "assign" if ticket.assignee_id is None else "transfer"
        _save_assignment(db, ticket, user, target.id, action, data.reason)
    return support_detail(db, user, ticket_id, preview=True)


def assignable_staff(db: Session, user: Account) -> list[TicketStaff]:
    """向管理员提供可以接手工单的已启用后台账号。"""
    require_role(user, "admin")
    accounts = db.scalars(select(Account).where(Account.enabled.is_(True), Account.role.in_(("support", "admin")))
                          .order_by(Account.display_name, Account.id))
    return [TicketStaff.model_validate(account) for account in accounts]


def set_priority(db: Session, user: Account, ticket_id: int, priority: TicketPriority) -> SupportTicket:
    """由有处理权限的客服手动设置优先级。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    _eligible_for_assignment(db, ticket)
    if ticket.priority != priority:
        ticket.priority = priority
        db.commit()
    return support_detail(db, user, ticket_id, preview=True)


def _assignment_history(db: Session, ticket: Ticket) -> list[TicketAssignmentView]:
    """解析一次工单的结构化领取及转派历史。"""
    rows = list(db.scalars(select(TicketAssignment).where(TicketAssignment.ticket_id == ticket.id)
                           .order_by(TicketAssignment.id.desc())))
    ids = {account_id for row in rows for account_id in (row.actor_id, row.assignee_id, row.previous_assignee_id)
           if account_id is not None}
    staff = {account.id: TicketStaff.model_validate(account)
             for account in db.scalars(select(Account).where(Account.id.in_(ids)))}
    return [TicketAssignmentView(id=row.id, previous_assignee=staff.get(row.previous_assignee_id),
                                 assignee=staff[row.assignee_id], actor=staff[row.actor_id],
                                 action=row.action, reason=row.reason, occurred_at=row.occurred_at) for row in rows]


def list_tickets(db: Session, user: Account) -> list[SupportTicketSummary]:
    """仅后台账号可读取工单队列。"""
    require_role(user, "support")
    pending = repository.tickets_awaiting_reopen(db)
    follow_ups = repository.verification_follow_up_counts(db)
    rows = repository.list_tickets(db)
    ids = {ticket.assignee_id for ticket, *_ in rows if ticket.assignee_id is not None}
    staff = {account.id: account for account in db.scalars(select(Account).where(Account.id.in_(ids)))}
    return [SupportTicketSummary(id=ticket.id, order_number=ticket.order_number, status=ticket.status,
                                 title=title or "包裹签收核实", issue_type=issue_type or "签收核实",
                                 reopen_pending=ticket.id in pending, latest_event_kind=kind,
                                 latest_event_at=occurred_at, latest_event_id=event_id,
                                 pending_follow_up_count=follow_ups.get(ticket.id, 0)
                                 if ticket.status not in {RESOLVED, CLOSED} else 0,
                                 **_ticket_access(user, ticket, staff.get(ticket.assignee_id), ticket.id in pending).model_dump())
            for ticket, kind, occurred_at, event_id, title, issue_type in rows]


def submit_ticket(db: Session, user: Account, number: str, draft: TicketDraft | None = None) -> BuyerTicket:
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
        if draft:
            db.add(TicketForm(ticket_id=ticket.id, title=draft.title, issue_type=draft.issue_type))
            _append(db, ticket, "buyer_message", draft.text)
    db.commit()
    return _buyer_view(db, ticket)


def buyer_tickets(db: Session, user: Account, number: str) -> list[BuyerTicket]:
    """从原订单显示公开进展和客服回复。"""
    order_detail(db, user, number)
    return [_buyer_view(db, ticket) for ticket in repository.order_tickets(db, number)]


def _buyer_summary(ticket: Ticket, order: Order, events: list[TicketEvent] | list[TicketEventView],
                   form: TicketForm | None, seen: int | None) -> BuyerTicketSummary:
    return BuyerTicketSummary(
        id=ticket.id, order_number=order.number, product=order.product,
        tracking_number=order.tracking_number, status=ticket.status,
        title=form.title if form else "包裹签收核实",
        created_at=next((event.occurred_at for event in events if event.kind == "submitted"), None),
        updated_at=events[-1].occurred_at if events else None,
        latest_reply=next((event.text for event in reversed(events) if event.kind == "reply"), None),
        unread_reply=any(event.kind == "reply" and event.id > (seen or 0) for event in events),
    )


def list_buyer_tickets(db: Session, user: Account, number: str | None) -> list[BuyerTicketSummary]:
    require_role(user, "buyer")
    if number:
        order_detail(db, user, number)
    events = repository.public_events_by_ticket(db, user.id, number)
    summaries = [_buyer_summary(ticket, order, events.get(ticket.id, []), form, seen)
                 for ticket, order, form, seen in repository.buyer_ticket_rows(db, user.id, number)]
    return sorted(summaries, key=lambda item: (item.created_at or "", item.id), reverse=True)


def buyer_ticket_detail(db: Session, user: Account, ticket_id: int) -> BuyerTicketDetail:
    ticket, order = _owned_ticket(db, user, ticket_id)
    events = _public_events(repository.ticket_events(db, ticket.id))
    handoff = repository.source_investigation(db, ticket.id)
    form = db.get(TicketForm, ticket.id)
    read = db.get(TicketRead, ticket.id)
    return BuyerTicketDetail(**_buyer_summary(ticket, order, events, form, read.event_id if read else None).model_dump(),
                             events=events, submitted_question=handoff.question if handoff and not form else None,
                             issue_type=form.issue_type if form else "签收核实", shipment_status=shipment_stage(order.status),
                             source="AI 客服" if handoff else "买家创建" if form else None,
                             reopen_pending=_reopen_pending(events))


def create_ticket(db: Session, user: Account, data: CreateTicket) -> BuyerTicketDetail:
    order_detail(db, user, data.order_number)
    ticket = Ticket(order_number=data.order_number, status=PENDING)
    db.add(ticket)
    db.flush()
    db.add(TicketForm(ticket_id=ticket.id, title=data.title, issue_type=data.issue_type))
    _append(db, ticket, "submitted", "买家提交了服务工单。")
    _append(db, ticket, "buyer_message", data.text)
    db.commit()
    return buyer_ticket_detail(db, user, ticket.id)


def buyer_message(db: Session, user: Account, ticket_id: int, message: str) -> BuyerTicketDetail:
    require_role(user, "buyer")
    _write_lock(db)
    ticket, _ = _owned_ticket(db, user, ticket_id)
    if ticket.status != WAITING_MESSAGE:
        raise HTTPException(409, "当前工单不开放买家留言")
    ticket.status = IN_PROGRESS
    _append(db, ticket, "buyer_message", message)
    db.commit()
    return buyer_ticket_detail(db, user, ticket_id)


def request_reopen(db: Session, user: Account, ticket_id: int, reason: str) -> BuyerTicketDetail:
    require_role(user, "buyer")
    _write_lock(db)
    ticket, _ = _owned_ticket(db, user, ticket_id)
    if ticket.status not in REOPENABLE or _reopen_pending(repository.ticket_events(db, ticket_id)):
        raise HTTPException(409, "当前工单无法申请重新开启")
    _append(db, ticket, "reopen_requested", reason)
    db.commit()
    return buyer_ticket_detail(db, user, ticket_id)


def decide_reopen(db: Session, user: Account, ticket_id: int, data: ReopenDecision) -> SupportTicket:
    """审核已领取工单的买家重开请求。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    if ticket.status not in REOPENABLE or not _reopen_pending(repository.ticket_events(db, ticket_id)):
        raise HTTPException(409, "当前没有待审核的重新开启申请")
    if data.approve:
        ticket.status = IN_PROGRESS
    _append(db, ticket, "reopened" if data.approve else "reopen_rejected", data.text)
    db.commit()
    return support_detail(db, user, ticket_id, preview=True)


def support_message(db: Session, user: Account, ticket_id: int, data: SupportMessage) -> SupportTicket:
    """核对回复依据后发布公开消息，并执行客服选择的状态操作。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    if ticket.status != IN_PROGRESS:
        raise HTTPException(409, "当前工单不开放客服留言")
    events = repository.ticket_events(db, ticket.id) if data.action == "progress" or data.evidence_version else []
    if data.action == "progress":
        latest = next((event for event in reversed(events) if event.kind in PUBLIC_TICKET_EVENT_KINDS), None)
        if latest and latest.kind == "reply" and latest.outcome == "progress" and latest.text == data.text:
            db.commit()
            return support_detail(db, user, ticket_id, preview=True)
    if data.evidence_version:
        require_current_evidence(data.evidence_version, evidence_version(db, ticket, events))
    ticket.status = {"reply": WAITING_MESSAGE, "progress": IN_PROGRESS,
                     "complete": WAITING_BUYER, "close": CLOSED}[data.action]
    _append(db, ticket, "reply", data.text, outcome=data.action)
    if data.action in {"complete", "close"}:
        _append(db, ticket, "completed" if data.action == "complete" else "closed",
                "客服已提交处理结果，等待买家确认。" if data.action == "complete" else "客服已关闭工单。")
    db.commit()
    return support_detail(db, user, ticket_id, preview=True)


def add_verification_note(db: Session, user: Account, ticket_id: int, data: VerificationNote) -> SupportTicket:
    """在核实中的工单追加内部记录，保持买家可见状态及进度独立。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    if ticket.status != IN_PROGRESS:
        raise HTTPException(409, "工单进入核实中后才能添加内部核实记录。")

    message = f"核实对象 · {data.source}\n核实结果 · {data.findings}"
    if data.follow_up:
        message += f"\n待跟进 · {data.follow_up}"
    events = repository.ticket_events(db, ticket.id)
    # 连续重复提交同一条内容时沿用上一条记录，避免重复保存和失效草稿。
    outcome = "follow_up_pending" if data.follow_up else "no_follow_up"
    previous = events[-1] if events else None
    if (not previous or previous.kind != "verification_note" or previous.text != message
            or previous.follow_up_pending != bool(data.follow_up)):
        _append(db, ticket, "verification_note", message, outcome=outcome)
    db.commit()
    return support_detail(db, user, ticket_id, preview=True)


def complete_verification_follow_up(db: Session, user: Account, ticket_id: int, note_id: int,
                                    result: str) -> SupportTicket:
    """保存带时间的跟进结果并完成待办；相同请求可以安全重试。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    note = db.get(TicketEvent, note_id)
    if not note or note.ticket_id != ticket_id or note.kind != "verification_note":
        raise HTTPException(404, "找不到对应的内部核实记录")
    if note.outcome == "follow_up_completed":
        saved = db.scalar(select(TicketEvent).where(TicketEvent.ticket_id == ticket_id,
                                                     TicketEvent.kind == "verification_follow_up_result",
                                                     TicketEvent.source_report_id == note_id))
        if saved is None or saved.text != result:
            raise HTTPException(409, "该事项已标记为已跟进，请刷新工单查看最新记录")
    else:
        if ticket.status in {RESOLVED, CLOSED} or not note.follow_up_pending:
            raise HTTPException(409, "这条记录当前没有可完成的跟进事项")
        note.outcome = "follow_up_completed"
        # 结果独立保存并关联原记录，保留原核实内容和两个时间点。
        _append(db, ticket, "verification_follow_up_result", result, report_id=note.id)
    db.commit()
    return support_detail(db, user, ticket_id, preview=True)


def mark_read(db: Session, user: Account, ticket_id: int, event_id: int) -> None:
    """推进买家的已读位置，游标只能指向自己的公开工单记录。"""
    require_role(user, "buyer")
    _write_lock(db)
    _owned_ticket(db, user, ticket_id)
    event = db.get(TicketEvent, event_id)
    if event is None or event.ticket_id != ticket_id or event.kind not in PUBLIC_TICKET_EVENT_KINDS:
        raise HTTPException(404, "找不到对应的工单记录")
    cursor = db.get(TicketRead, ticket_id)
    if cursor is None:
        db.add(TicketRead(ticket_id=ticket_id, event_id=event_id))
    elif cursor.event_id < event_id:
        cursor.event_id = event_id
    db.commit()


def buyer_notifications(db: Session, user: Account) -> list[TicketNotification]:
    require_role(user, "buyer")
    events = repository.public_events_by_ticket(db, user.id)
    records = [TicketNotification(ticket_id=ticket.id, event_id=event.id, kind=event.kind,
                                  title="客服已回复，请补充信息" if event.kind == "reply" and (
                                      event.outcome == "reply" or event.outcome == "missing" and ticket.status == WAITING_MESSAGE
                                  )
                                  else NOTIFICATIONS[event.kind], occurred_at=event.occurred_at,
                                  unread=event.id > (seen or 0))
               for ticket, _, _, seen in repository.buyer_ticket_rows(db, user.id)
               for event in events.get(ticket.id, []) if event.kind in NOTIFICATIONS]
    return sorted(records, key=lambda event: event.event_id, reverse=True)


def confirm_resolution(db: Session, user: Account, ticket_id: int) -> BuyerTicket:
    """仅订单所属买家确认已解决后关闭工单，重复确认返回原结果。"""
    require_role(user, "buyer")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    order_detail(db, user, ticket.order_number)
    if ticket.status == WAITING_BUYER:
        if _reopen_pending(repository.ticket_events(db, ticket_id)):
            raise HTTPException(409, "重新开启申请正在审核")
        ticket.status = RESOLVED
        _append(db, ticket, "resolved", "买家已确认问题解决。")
    elif ticket.status != RESOLVED:
        raise HTTPException(409, "工单还在核实中")
    db.commit()
    return _buyer_view(db, ticket)


def support_detail(db: Session, user: Account, ticket_id: int, *, preview: bool = False) -> SupportTicket:
    """提供工单详情；只读预览仅包含公开记录和已有归属信息。"""
    require_role(user, "support")
    ticket = _ticket(db, ticket_id)
    if not preview:
        _require_assignee(user, ticket)
    handoff = repository.source_investigation(db, ticket.id)
    form = db.get(TicketForm, ticket.id)
    order = db.get(Order, ticket.order_number)
    events = repository.ticket_events(db, ticket.id)
    reopen_pending = _reopen_pending(events)
    access = _ticket_access(user, ticket, db.get(Account, ticket.assignee_id) if ticket.assignee_id else None,
                            reopen_pending)
    internal = access.can_process or user.role == "admin"
    question = handoff.question if handoff else next((event.text for event in events if event.kind == "buyer_message"), None)
    return SupportTicket(id=ticket.id, order_number=ticket.order_number, status=ticket.status,
                         investigation_id=handoff.number if handoff and internal else None,
                         question=question, title=form.title if form else "包裹签收核实",
                         issue_type=form.issue_type if form else "签收核实", reopen_pending=reopen_pending,
                         evidence=handoff.evidence if handoff and internal else None,
                         tracking_number=order.tracking_number if order else None,
                         evidence_version=evidence_version(db, ticket, events),
                         pending_follow_up_ids=[e.id for e in events if e.follow_up_pending]
                         if internal and ticket.status not in {RESOLVED, CLOSED} else [],
                         events=[TicketEventView.model_validate(e) for e in events] if internal else _public_events(events),
                         assignments=_assignment_history(db, ticket) if internal else [],
                         **access.model_dump())


def start_review(db: Session, user: Account, ticket_id: int) -> SupportTicket:
    """开始核实并向买家显示进度。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    if ticket.status == PENDING:
        ticket.status = IN_PROGRESS
        _append(db, ticket, "started", "客服正在核实包裹交接情况。")
    elif ticket.status != IN_PROGRESS:
        raise HTTPException(409, "当前工单无法开始核实")
    db.commit()
    return support_detail(db, user, ticket_id, preview=True)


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
    """在写锁内校验工单依据，并按指定的驿站反馈发布公开回复。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    events = repository.ticket_events(db, ticket.id)
    if any(e.source_report_id == data.report_id for e in events):
        db.commit()
        return support_detail(db, user, ticket_id, preview=True)
    report = next((e for e in events if e.id == data.report_id and e.kind == "station_report"), None)
    message = data.text.strip()
    if ticket.status != IN_PROGRESS or report is None or not message:
        raise HTTPException(409, "请先选择本工单的核实反馈并填写回复")
    if data.evidence_version:
        require_current_evidence(data.evidence_version, evidence_version(db, ticket, events))
    if report.outcome == "found":
        ticket.status = WAITING_BUYER
    else:
        ticket.status = WAITING_MESSAGE
    _append(db, ticket, "reply", message, outcome=report.outcome, report_id=report.id)
    if report.outcome == "found":
        _append(db, ticket, "completed", "客服已提交核实结果，等待买家确认。")
    db.commit()
    return support_detail(db, user, ticket_id, preview=True)
