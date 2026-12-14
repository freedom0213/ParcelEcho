import json
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, func, select, text
from sqlalchemy.orm import Session

from app.assistant.repository import owned_handoff
from app.auth.models import Account
from app.auth.service import require_role
from app.logistics.models import Parcel
from app.logistics.parcels import PARCEL_FACTS, select_order_parcel
from app.logistics.scenarios import shipment_stage
from app.orders.models import Order
from app.orders.service import order_detail
from . import queue, repository
from .evidence_version import evidence_version, require_current_evidence
from .models import (PUBLIC_TICKET_EVENT_KINDS, ReplyPublication, StaffReplyDraft, Ticket, TicketAssignment, TicketCase, TicketEvent,
                     TicketForm, TicketParcel, TicketRead, VerificationRecord, VerificationTask)
from .schemas import (AssignTicket, BuyerTicket, BuyerTicketDetail, BuyerTicketSummary, CloseFollowUpResolution,
                      CreateTicket, PublishFeedback,
                      ReopenDecision, ReplyPublicationView, SupportMessage, SupportReplyAction, SupportTicket,
                      SupportTicketSummary, TicketDraft, TicketEventView,
                      RecentTicketAssignment, SaveStaffReplyDraft, StaffReplyDraftView, TicketAccess,
                      TicketAssignmentView, TicketNotification, TicketPriority,
                      TicketQueuePage, TicketQueueQuery, TicketQueueRow, TicketStaff, TicketWorkbench,
                      VerificationNote, VerificationRecordView, VerificationTaskView)

PENDING = "待核实"
IN_PROGRESS = "核实中"
WAITING_BUYER = "待买家确认"
WAITING_MESSAGE = "待买家补充"
RESOLVED = "已解决"
CLOSED = "已关闭"
REOPENABLE = {WAITING_BUYER, RESOLVED, CLOSED}
NOTIFICATIONS = {"reply": "客服已回复", "completed": "工单已处理完成", "closed": "工单已关闭",
                 "reopened": "工单已重新开启", "reopen_rejected": "重新开启申请已审核"}
REPLY_TARGET_STATUS = {"reply": WAITING_MESSAGE, "progress": IN_PROGRESS,
                       "complete": WAITING_BUYER, "close": CLOSED}


def _append(db: Session, ticket: Ticket, kind: str, message: str, *,
            outcome: str | None = None, report_id: int | None = None) -> TicketEvent:
    """暂存工单事件，供同一事务关联其他记录。"""
    event = TicketEvent(ticket_id=ticket.id, kind=kind, text=message,
                        occurred_at=datetime.now(timezone.utc).isoformat(), outcome=outcome,
                        source_report_id=report_id)
    db.add(event)
    return event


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


def read_reply_draft(db: Session, user: Account, ticket_id: int) -> StaffReplyDraftView | None:
    """读取当前有处理权限的登录客服本人的草稿。"""
    require_role(user, "support")
    _require_assignee(user, _ticket(db, ticket_id))
    draft = db.get(StaffReplyDraft, (ticket_id, user.id))
    return StaffReplyDraftView.model_validate(draft) if draft else None


def save_reply_draft(db: Session, user: Account, ticket_id: int, data: SaveStaffReplyDraft) -> StaffReplyDraftView:
    """按登录客服保存草稿，阻止另一页面或迟到请求覆盖新输入。"""
    require_role(user, "support")
    # 登录凭证决定草稿所有者。页面账号只用于拒绝换号前的迟到请求。
    if data.expected_username != user.username:
        raise HTTPException(409, {"code": "reply_draft_account_changed", "message": "登录账号已变化，请重新打开工单。"})
    _write_lock(db)
    _require_assignee(user, _ticket(db, ticket_id))
    draft = db.get(StaffReplyDraft, (ticket_id, user.id))
    same_editor = draft is not None and draft.editor_id == data.editor_id
    if same_editor and data.edit_sequence <= draft.edit_sequence:
        return StaffReplyDraftView.model_validate(draft)
    if not same_editor and data.expected_revision != (draft.revision if draft else None):
        raise HTTPException(409, {"code": "reply_draft_conflict", "message": "草稿已在另一页面更新，当前输入已保留。"})
    if data.report_id is not None:
        report = db.get(TicketEvent, data.report_id)
        if report is None or report.ticket_id != ticket_id or report.kind != "station_report":
            raise HTTPException(422, "请选择这张工单的驿站反馈。")
    if draft is None:
        draft = StaffReplyDraft(ticket_id=ticket_id, staff_id=user.id)
        db.add(draft)
    draft.text, draft.reply_action, draft.report_id = data.text, data.reply_action, data.report_id
    draft.evidence_version = data.evidence_version
    draft.revision, draft.editor_id, draft.edit_sequence = uuid4().hex, data.editor_id, data.edit_sequence
    draft.updated_at = datetime.now(timezone.utc).isoformat()
    result = StaffReplyDraftView.model_validate(draft)
    db.commit()
    return result


def _validated_reply_draft(db: Session, user: Account, ticket: Ticket,
                           data: SupportMessage | PublishFeedback, events: list[TicketEvent]) -> StaffReplyDraft | None:
    """发布时锁定页面保存的草稿，并核对文字、所选处理方式和证据。"""
    if data.draft_revision is None:
        return None
    draft = db.get(StaffReplyDraft, (ticket.id, user.id))
    report_id = data.report_id if isinstance(data, PublishFeedback) else None
    if (draft is None or draft.revision != data.draft_revision or draft.text.strip() != data.text.strip()
            or draft.report_id != report_id or isinstance(data, SupportMessage) and draft.reply_action != data.action):
        raise HTTPException(409, {"code": "reply_draft_conflict", "message": "草稿已更新，当前输入已保留，请重新确认后发布。"})
    require_current_evidence(draft.evidence_version, evidence_version(db, ticket, events))
    return draft


def _clear_published_draft(draft: StaffReplyDraft | None) -> None:
    """清除已发布的私有正文，保留空版本防止迟到的自动保存恢复它。"""
    if draft is not None:
        draft.text, draft.reply_action, draft.report_id = "", "reply", None
        draft.revision, draft.editor_id, draft.edit_sequence = uuid4().hex, uuid4().hex, 0
        draft.updated_at = datetime.now(timezone.utc).isoformat()


def _publication_hash(data: SupportMessage | PublishFeedback) -> str:
    """绑定本次发布的正文、操作、证据版本及所有确认选项。"""
    payload = data.model_dump(mode="json", exclude={"request_id"})
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _publication_view(record: ReplyPublication, event: TicketEvent) -> ReplyPublicationView:
    """从原回复事件和内部发布记录构造不可变的回执。"""
    return ReplyPublicationView(
        event_id=event.id, published_by=TicketStaff(id=record.actor_id, display_name=record.actor_display_name),
        published_at=event.occurred_at, text=event.text, action=record.action, status_after=record.status_after,
    )


def _find_reply_publication(db: Session, user: Account, request_id: str) -> ReplyPublication | None:
    """仅在发起人自己的请求范围内查找回执。"""
    return db.scalar(select(ReplyPublication).where(
        ReplyPublication.actor_id == user.id, ReplyPublication.request_id == request_id,
    ))


def _publication_result(db: Session, user: Account, ticket_id: int,
                        receipt: ReplyPublicationView | None) -> SupportTicket:
    """把本次发布回执附在当前工单视图，分别呈现原结果和最新状态。"""
    detail = support_detail(db, user, ticket_id, preview=True)
    detail.publication_receipt = receipt
    return detail


def _replay_publication(db: Session, user: Account, ticket: Ticket,
                        data: SupportMessage | PublishFeedback) -> SupportTicket | None:
    """在校验当前状态和草稿之前识别已提交的原请求。"""
    if data.request_id is None:
        return None
    record = _find_reply_publication(db, user, data.request_id)
    if record is None:
        return None
    if record.ticket_id != ticket.id or record.request_hash != _publication_hash(data):
        raise HTTPException(409, {"code": "publication_request_conflict",
                                  "message": "该发布请求已有回执，请先查询原发布结果。"})
    receipt = _publication_view(record, db.get_one(TicketEvent, record.event_id))
    db.commit()
    return _publication_result(db, user, ticket.id, receipt)


def _commit_publication(db: Session, user: Account, ticket: Ticket, event: TicketEvent,
                        action: SupportReplyAction, draft: StaffReplyDraft | None,
                        data: SupportMessage | PublishFeedback) -> SupportTicket:
    """同一事务提交公开回复、发布审计和草稿清理。"""
    db.flush()
    record = ReplyPublication(
        event_id=event.id, ticket_id=ticket.id, actor_id=user.id, actor_display_name=user.display_name,
        action=action, status_after=ticket.status, request_id=data.request_id,
        request_hash=_publication_hash(data) if data.request_id else None,
    )
    db.add(record)
    receipt = _publication_view(record, event) if data.request_id else None
    _clear_published_draft(draft)
    db.commit()
    return _publication_result(db, user, ticket.id, receipt)


def read_reply_publication(db: Session, user: Account, ticket_id: int, request_id: str) -> SupportTicket:
    """让当前有工单权限的发起人重新读取原发布回执。"""
    require_role(user, "support")
    _require_assignee(user, _ticket(db, ticket_id))
    record = _find_reply_publication(db, user, request_id)
    if record is None or record.ticket_id != ticket_id:
        raise HTTPException(404, "暂未查到这次发布的回执。")
    receipt = _publication_view(record, db.get_one(TicketEvent, record.event_id))
    return _publication_result(db, user, ticket_id, receipt)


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


def assignable_staff(db: Session, user: Account, *, include_inactive: bool = False) -> list[TicketStaff]:
    """给管理员提供接手人名单，或用于历史工单筛选的完整客服名单。"""
    require_role(user, "admin")
    query = select(Account).where(Account.role.in_(("support", "admin"))).order_by(Account.display_name, Account.id)
    if not include_inactive:
        query = query.where(Account.enabled.is_(True))
    accounts = db.scalars(query)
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
    """保留旧列表调用的数组响应，新页面使用服务端分页接口。"""
    require_role(user, "support")
    return _queue_rows(db, user, queue.rows(queue.predicates(user)["all"], queue.C.id.desc()))


def _queue_rows(db: Session, user: Account, query) -> list[TicketQueueRow]:
    """沿用工单详情的操作权限，按归属隔离内部调查的摘要状态。"""
    result = []
    for row in db.execute(query):
        ticket, assignee = row[0], row[1]
        access = _ticket_access(user, ticket, assignee, row.reopen_pending)
        fields = {column.key: row._mapping[column] for column in queue.C}
        fields.update(access.model_dump())
        if user.role != "admin" and not access.can_process:
            fields["investigation"] = None
            fields["pending_follow_up_count"] = 0
            fields["updated_at"] = fields["latest_event_at"]
        result.append(TicketQueueRow.model_validate(fields))
    return result


def ticket_queue(db: Session, user: Account, filters: TicketQueueQuery) -> TicketQueuePage:
    """查询组合筛选后的总数和当前页，收拢删除或领取后越界的页码。"""
    require_role(user, "support")
    if user.role != "admin" and filters.assignee and filters.assignee.isdecimal():
        raise HTTPException(403, "普通客服可使用本人或未分配的负责人筛选。")
    # SQLite 默认的查询语句不启动物理事务；让总数和列表来自同一读快照。
    db.execute(text("BEGIN"))
    condition = queue.criteria(user, filters)
    total = db.scalar(select(func.count()).select_from(queue.FACTS).where(condition))
    page = min(filters.page, max(1, (total + filters.page_size - 1) // filters.page_size))
    query = (queue.rows(condition, *queue.sort_columns(filters.sort, user))
             .offset((page - 1) * filters.page_size).limit(filters.page_size))
    return TicketQueuePage(items=_queue_rows(db, user, query), total=total, page=page, page_size=filters.page_size)


def ticket_workbench(db: Session, user: Account) -> TicketWorkbench:
    """由队列同一套条件计算角色任务卡与近期事项。"""
    require_role(user, "support")
    db.execute(text("BEGIN"))
    filters = queue.predicates(user)
    counts = {name: filters[name] for name in ("claim", "active", "follow_up", "attention", "feedback", "waiting", "resolved_today")}
    counts["mine_active"] = and_(filters["mine"], queue.ACTIVE)
    totals = db.execute(select(*(func.count().filter(condition).label(name) for name, condition in counts.items()))
                        .select_from(queue.FACTS)).mappings().one()
    sort = queue.sort_columns("task", user)
    attention = _queue_rows(db, user, queue.rows(filters["attention"], *sort).limit(4))
    follow_ups = _queue_rows(db, user, queue.rows(filters["follow_up"], *sort).limit(4))
    recent = []
    if user.role == "admin":
        assignments = (select(TicketAssignment, Account.display_name, TicketForm.title)
                       .join(Account, Account.id == TicketAssignment.assignee_id)
                       .outerjoin(TicketForm, TicketForm.ticket_id == TicketAssignment.ticket_id)
                       .where(TicketAssignment.action.in_(("assign", "transfer")))
                       .order_by(TicketAssignment.id.desc()).limit(4))
        recent = [RecentTicketAssignment(ticket_id=row.ticket_id, title=title or "包裹签收核实", assignee=name,
                                         action=row.action, occurred_at=row.occurred_at)
                  for row, name, title in db.execute(assignments)]
    return TicketWorkbench(counts=dict(totals), attention=attention, follow_ups=follow_ups, recent_assignments=recent)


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
        # 旧买家调查只识别订单，不把该调查默认为多个包裹中的任意一件。
        parcel = select_order_parcel(db, handoff.order_number)
        ticket = Ticket(order_number=handoff.order_number, status=PENDING)
        db.add(ticket)
        db.flush()
        if parcel:
            db.add(TicketParcel(ticket_id=ticket.id, parcel_id=parcel.id))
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
                   form: TicketForm | None, seen: int | None, parcel: Parcel | None) -> BuyerTicketSummary:
    """向买家显示工单目标包裹和公开进展。"""
    return BuyerTicketSummary(
        id=ticket.id, order_number=order.number, product=order.product,
        tracking_number=parcel.tracking_number if parcel else "", parcel_id=parcel.id if parcel else None,
        status=ticket.status,
        title=form.title if form else "包裹签收核实",
        created_at=next((event.occurred_at for event in events if event.kind == "submitted"), None),
        updated_at=events[-1].occurred_at if events else None,
        latest_reply=next((event.text for event in reversed(events) if event.kind == "reply"), None),
        unread_reply=any(event.kind == "reply" and event.id > (seen or 0) for event in events),
    )


def list_buyer_tickets(db: Session, user: Account, number: str | None) -> list[BuyerTicketSummary]:
    """读取买家本人可见的工单及各自目标运单。"""
    require_role(user, "buyer")
    if number:
        order_detail(db, user, number)
    events = repository.public_events_by_ticket(db, user.id, number)
    summaries = [_buyer_summary(ticket, order, events.get(ticket.id, []), form, seen, repository.ticket_parcel(db, ticket))
                 for ticket, order, form, seen in repository.buyer_ticket_rows(db, user.id, number)]
    return sorted(summaries, key=lambda item: (item.created_at or "", item.id), reverse=True)


def buyer_ticket_detail(db: Session, user: Account, ticket_id: int) -> BuyerTicketDetail:
    """按工单归属读取公开详情和目标包裹的物流状态。"""
    ticket, order = _owned_ticket(db, user, ticket_id)
    events = _public_events(repository.ticket_events(db, ticket.id))
    handoff = repository.source_investigation(db, ticket.id)
    form = db.get(TicketForm, ticket.id)
    read = db.get(TicketRead, ticket.id)
    parcel = repository.ticket_parcel(db, ticket)
    # 旧运单的买家工单继续展示订单快照，实时扫描在物流详情中查看。
    shipment_status = "暂无关联包裹"
    if parcel is not None:
        shipment_status = (shipment_stage(order.status) if parcel.legacy else
                           db.scalar(select(PARCEL_FACTS.c.status).where(PARCEL_FACTS.c.id == parcel.id)))
    return BuyerTicketDetail(**_buyer_summary(ticket, order, events, form, read.event_id if read else None, parcel).model_dump(),
                             events=events, submitted_question=handoff.question if handoff and not form else None,
                             issue_type=form.issue_type if form else "签收核实", shipment_status=shipment_status,
                             source="AI 客服" if handoff else "买家创建" if form else None,
                             reopen_pending=_reopen_pending(events))


def create_ticket(db: Session, user: Account, data: CreateTicket) -> BuyerTicketDetail:
    """校验订单和目标包裹后，为买家保存工单。"""
    _write_lock(db)
    order_detail(db, user, data.order_number)
    parcel = select_order_parcel(db, data.order_number, data.parcel_id)
    ticket = Ticket(order_number=data.order_number, status=PENDING)
    db.add(ticket)
    db.flush()
    if parcel:
        db.add(TicketParcel(ticket_id=ticket.id, parcel_id=parcel.id))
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


def _require_reply_target(expected: str | None, target: str) -> None:
    """确认真正的目标状态与客服看到的状态一致。"""
    if expected is not None and expected != target:
        raise HTTPException(409, {"code": "reply_target_changed", "message": "发布后的工单状态已变化，请刷新后重新确认。"})


def _resolve_follow_ups_on_close(db: Session, ticket: Ticket, user: Account, events: list[TicketEvent],
                                 resolution: CloseFollowUpResolution | None) -> None:
    """将未完成的旧待办与结构化待办一起处置，保留内部历史。"""
    notes = [event for event in events if event.follow_up_pending]
    tasks = db.scalars(select(VerificationTask).where(
        VerificationTask.ticket_id == ticket.id, VerificationTask.result_event_id.is_(None),
    )).all()
    if not notes and not tasks:
        return
    if resolution is None:
        raise HTTPException(409, {"code": "close_follow_ups_pending", "message": "工单仍有未完成的跟进事项，请先处理再关闭。"})

    # 关闭和处置共用一个事务。内部事件不会进入买家的公开时间线。
    for note in notes:
        note.outcome = "follow_up_disposed"
        _append(db, ticket, "verification_follow_up_disposition", resolution.reason,
                outcome=resolution.action, report_id=note.id)
    if tasks:
        disposition = _append(db, ticket, "verification_task_disposition", resolution.reason,
                              outcome=resolution.action)
        db.flush()
        for task in tasks:
            task.result_event_id = disposition.id
            task.completed_by_id = user.id


def support_message(db: Session, user: Account, ticket_id: int, data: SupportMessage) -> SupportTicket:
    """核对回复依据后发布公开消息，并执行客服选择的状态操作。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    replay = _replay_publication(db, user, ticket, data)
    if replay is not None:
        return replay
    if ticket.status != IN_PROGRESS:
        raise HTTPException(409, "当前工单不开放客服留言")
    target = REPLY_TARGET_STATUS[data.action]
    _require_reply_target(data.expected_status, target)
    with_evidence = data.action in {"progress", "close"} or data.evidence_version or data.draft_revision
    events = repository.ticket_events(db, ticket.id) if with_evidence else []
    draft = _validated_reply_draft(db, user, ticket, data, events)
    if data.action == "progress" and data.request_id is None:
        latest = next((event for event in reversed(events) if event.kind in PUBLIC_TICKET_EVENT_KINDS), None)
        if latest and latest.kind == "reply" and latest.outcome == "progress" and latest.text == data.text:
            _clear_published_draft(draft)
            db.commit()
            return support_detail(db, user, ticket_id, preview=True)
    if data.evidence_version and (draft is None or data.follow_up_resolution):
        require_current_evidence(data.evidence_version, evidence_version(db, ticket, events))
    if data.action == "close":
        _resolve_follow_ups_on_close(db, ticket, user, events, data.follow_up_resolution)
    ticket.status = target
    event = _append(db, ticket, "reply", data.text, outcome=data.action)
    if data.action in {"complete", "close"}:
        _append(db, ticket, "completed" if data.action == "complete" else "closed",
                "客服已提交处理结果，等待买家确认。" if data.action == "complete" else "客服已关闭工单。")
    return _commit_publication(db, user, ticket, event, data.action, draft, data)


def add_verification_note(db: Session, user: Account, ticket_id: int, data: VerificationNote) -> SupportTicket:
    """在核实中的工单追加内部记录，保持买家可见状态及进度独立。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    if data.request_id:
        saved_ticket = db.scalar(select(TicketEvent.ticket_id).join(
            VerificationRecord, VerificationRecord.note_id == TicketEvent.id,
        ).where(VerificationRecord.staff_id == user.id, VerificationRecord.request_id == data.request_id))
        if saved_ticket is not None:
            if saved_ticket != ticket.id:
                raise HTTPException(409, "该次提交已用于另一张工单。")
            db.commit()
            return support_detail(db, user, ticket_id, preview=True)
    if ticket.status != IN_PROGRESS:
        raise HTTPException(409, "工单进入核实中后才能添加内部核实记录。")

    message = f"核实对象 · {data.source}\n核实结果 · {data.findings}"
    if data.follow_up:
        message += f"\n待跟进 · {data.follow_up}"
    events = repository.ticket_events(db, ticket.id)
    # 连续重复提交同一条内容时沿用上一条记录，避免重复保存和失效草稿。
    outcome = "follow_up_pending" if data.follow_up else "no_follow_up"
    previous = events[-1] if events else None
    structured = bool(data.request_id or data.verified_at or data.reference or data.tasks)
    if (structured or not previous or previous.kind != "verification_note" or previous.text != message
            or previous.follow_up_pending != bool(data.follow_up)):
        note = _append(db, ticket, "verification_note", message, outcome=outcome)
        db.flush()
        db.add(VerificationRecord(
            note_id=note.id, staff_id=user.id, reference=data.reference, request_id=data.request_id,
            verified_at=data.verified_at.astimezone(timezone.utc).isoformat()
            if data.verified_at else note.occurred_at,
        ))
        db.flush()
        db.add_all(VerificationTask(
            ticket_id=ticket.id, note_id=note.id, text=item.text,
            due_at=item.due_at.astimezone(timezone.utc).isoformat() if item.due_at else None,
        ) for item in data.tasks)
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


def complete_verification_task(db: Session, user: Account, ticket_id: int, task_id: int,
                               result: str) -> SupportTicket:
    """完成指定待办，保留实际结果及操作人，并允许同一结果重试。"""
    require_role(user, "support")
    _write_lock(db)
    ticket = _ticket(db, ticket_id)
    _require_assignee(user, ticket)
    task = db.get(VerificationTask, task_id)
    if task is None or task.ticket_id != ticket.id:
        raise HTTPException(404, "找不到对应的跟进事项。")
    if task.result_event_id is not None:
        saved = db.get(TicketEvent, task.result_event_id)
        if saved is None or saved.kind != "verification_task_result" or saved.text != result:
            raise HTTPException(409, "该事项已处理，请刷新工单查看结果。")
    else:
        if ticket.status in {RESOLVED, CLOSED}:
            raise HTTPException(409, "已结束的工单无法提交跟进结果。")
        # 每项结果有独立事件，使草稿复核感知每次新增的实际核实结果。
        event = _append(db, ticket, "verification_task_result", result)
        db.flush()
        task.result_event_id = event.id
        task.completed_by_id = user.id
    db.commit()
    return support_detail(db, user, ticket_id, preview=True)


def _verification_records(db: Session, ticket: Ticket, events: list[TicketEvent]) -> list[VerificationRecordView]:
    """按内部事件组装核实来源和各项待办的结果。"""
    notes = {event.id for event in events if event.kind == "verification_note"}
    if not notes:
        return []
    records = db.execute(select(VerificationRecord, Account)
                         .join(Account, Account.id == VerificationRecord.staff_id)
                         .join(TicketEvent, TicketEvent.id == VerificationRecord.note_id)
                         .where(TicketEvent.ticket_id == ticket.id).order_by(VerificationRecord.note_id))
    by_note = {record.note_id: VerificationRecordView(
        note_id=record.note_id, recorded_by=TicketStaff.model_validate(staff),
        verified_at=record.verified_at, reference=record.reference, tasks=[],
    ) for record, staff in records}
    if not by_note:
        return []
    event_by_id = {event.id: event for event in events}
    tasks = db.execute(select(VerificationTask, Account)
                       .outerjoin(Account, Account.id == VerificationTask.completed_by_id)
                       .where(VerificationTask.ticket_id == ticket.id).order_by(VerificationTask.id))
    for task, staff in tasks:
        outcome = event_by_id.get(task.result_event_id)
        result = outcome if outcome and outcome.kind == "verification_task_result" else None
        disposition = outcome if outcome and outcome.kind == "verification_task_disposition" else None
        by_note[task.note_id].tasks.append(VerificationTaskView(
            id=task.id, text=task.text, due_at=task.due_at, result=result.text if result else None,
            completed_at=result.occurred_at if result else None,
            completed_by=TicketStaff.model_validate(staff) if result and staff else None,
            disposition=TicketEventView.model_validate(disposition) if disposition else None,
            disposition_by=TicketStaff.model_validate(staff) if disposition and staff else None,
        ))
    return list(by_note.values())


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
    parcel = repository.ticket_parcel(db, ticket)
    events = repository.ticket_events(db, ticket.id)
    reopen_pending = _reopen_pending(events)
    access = _ticket_access(user, ticket, db.get(Account, ticket.assignee_id) if ticket.assignee_id else None,
                            reopen_pending)
    internal = access.can_process or user.role == "admin"
    publications = db.execute(select(ReplyPublication, TicketEvent)
                              .join(TicketEvent, TicketEvent.id == ReplyPublication.event_id)
                              .where(ReplyPublication.ticket_id == ticket.id)
                              .order_by(ReplyPublication.event_id)) if internal else []
    question = handoff.question if handoff else next((event.text for event in events if event.kind == "buyer_message"), None)
    return SupportTicket(id=ticket.id, order_number=ticket.order_number, status=ticket.status,
                         investigation_id=handoff.number if handoff and internal else None,
                         question=question, title=form.title if form else "包裹签收核实",
                         issue_type=form.issue_type if form else "签收核实", reopen_pending=reopen_pending,
                         evidence=handoff.evidence if handoff and internal else None,
                         tracking_number=parcel.tracking_number if parcel else None,
                         parcel_id=parcel.id if parcel else None,
                         evidence_version=evidence_version(db, ticket, events),
                         pending_follow_up_ids=[e.id for e in events if e.follow_up_pending]
                         if internal and ticket.status not in {RESOLVED, CLOSED} else [],
                         events=[TicketEventView.model_validate(e) for e in events] if internal else _public_events(events),
                         assignments=_assignment_history(db, ticket) if internal else [],
                         verification_records=_verification_records(db, ticket, events) if internal else [],
                         reply_publications=[_publication_view(record, event) for record, event in publications],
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
    replay = _replay_publication(db, user, ticket, data)
    if replay is not None:
        return replay
    events = repository.ticket_events(db, ticket.id)
    draft = _validated_reply_draft(db, user, ticket, data, events)
    if any(e.source_report_id == data.report_id for e in events):
        if draft is not None or data.request_id is not None:
            raise HTTPException(409, "这条驿站反馈已发布，请重新选择回复依据。")
        db.commit()
        return support_detail(db, user, ticket_id, preview=True)
    report = next((e for e in events if e.id == data.report_id and e.kind == "station_report"), None)
    message = data.text.strip()
    if ticket.status != IN_PROGRESS or report is None or not message:
        raise HTTPException(409, "请先选择本工单的核实反馈并填写回复")
    if draft is None and data.evidence_version:
        require_current_evidence(data.evidence_version, evidence_version(db, ticket, events))
    action = "complete" if report.outcome == "found" else "reply"
    target = REPLY_TARGET_STATUS[action]
    _require_reply_target(data.expected_status, target)
    ticket.status = target
    event = _append(db, ticket, "reply", message, outcome=report.outcome, report_id=report.id)
    if report.outcome == "found":
        _append(db, ticket, "completed", "客服已提交核实结果，等待买家确认。")
    return _commit_publication(db, user, ticket, event, action, draft, data)
