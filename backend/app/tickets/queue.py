"""工单队列与工作台共享的 SQL 筛选、排序和统计。"""

from sqlalchemy import String, and_, case, cast, func, or_, select
from sqlalchemy.orm import aliased

from app.assistant.models import AssistantRunContext, InvestigationRun, SupportInvestigationResult
from app.auth.models import Account
from app.logistics.models import Parcel
from app.orders.models import Order

from .models import (PUBLIC_TICKET_EVENT_KINDS, Ticket, TicketAssignment, TicketCase, TicketEvent, TicketForm,
                     TicketParcel, VerificationTask)
from .schemas import TicketQueueQuery


def _ticket_facts():
    """从现有公开事件、核实记录、分派和调查表投影每张工单的查询字段。"""
    event = aliased(TicketEvent)
    latest_public = (select(event.id).where(event.ticket_id == Ticket.id, event.kind.in_(PUBLIC_TICKET_EVENT_KINDS))
                     .order_by(event.id.desc()).limit(1).correlate(Ticket).scalar_subquery())
    reopen = (select(event.kind).where(event.ticket_id == Ticket.id,
                                      event.kind.in_(("reopen_requested", "reopened", "reopen_rejected")))
              .order_by(event.id.desc()).limit(1).correlate(Ticket).scalar_subquery())
    legacy_follow_ups = (select(func.count()).select_from(event).where(
        event.ticket_id == Ticket.id, event.kind == "verification_note",
        or_(event.outcome == "follow_up_pending",
            and_(event.outcome.is_(None), func.instr(event.text, "\n待跟进 · ") > 0)),
    ).correlate(Ticket).scalar_subquery())
    task_follow_ups = select(func.count()).select_from(VerificationTask).where(
        VerificationTask.ticket_id == Ticket.id, VerificationTask.result_event_id.is_(None),
    ).correlate(Ticket).scalar_subquery()
    created = (select(event.occurred_at).where(event.ticket_id == Ticket.id, event.kind == "submitted")
               .order_by(event.id).limit(1).correlate(Ticket).scalar_subquery())
    public_reply = (select(event.occurred_at).where(event.ticket_id == Ticket.id, event.kind == "reply")
                    .order_by(event.id.desc()).limit(1).correlate(Ticket).scalar_subquery())
    last_event = (select(func.max(event.occurred_at)).where(event.ticket_id == Ticket.id)
                  .correlate(Ticket).scalar_subquery())
    last_assignment = (select(func.max(TicketAssignment.occurred_at)).where(TicketAssignment.ticket_id == Ticket.id)
                       .correlate(Ticket).scalar_subquery())
    step = func.json_each(InvestigationRun.steps).table_valued("value", joins_implicitly=True)
    signature_step = select(1).select_from(step).where(
        func.json_extract(step.c.value, "$.agent").in_(("签收子 Agent", "客服签收调查")),
    ).correlate(InvestigationRun).exists()
    recent_investigation = (
        select(case((InvestigationRun.status == "完成", "recorded"), else_="failed"))
        .select_from(AssistantRunContext)
        .join(InvestigationRun, InvestigationRun.number == AssistantRunContext.number)
        .outerjoin(SupportInvestigationResult, SupportInvestigationResult.number == InvestigationRun.number)
        .where(AssistantRunContext.ticket_id == Ticket.id,
               or_(SupportInvestigationResult.number.is_not(None),
                   and_(InvestigationRun.status == "失败", signature_step)))
        .order_by(InvestigationRun.started_at.desc(), InvestigationRun.number.desc()).limit(1)
        .correlate(Ticket).scalar_subquery()
    )
    scoped_tracking = (select(Parcel.tracking_number).join(TicketParcel, TicketParcel.parcel_id == Parcel.id)
                       .where(TicketParcel.ticket_id == Ticket.id, Parcel.order_number == Ticket.order_number)
                       .correlate(Ticket).scalar_subquery())
    only_tracking = (select(func.max(Parcel.tracking_number)).where(Parcel.order_number == Ticket.order_number)
                     .having(func.count() == 1).correlate(Ticket).scalar_subquery())
    return (select(
        Ticket.id, Ticket.status, Ticket.assignee_id, Ticket.priority, Ticket.order_number,
        func.coalesce(scoped_tracking, only_tracking).label("tracking_number"),
        func.coalesce(TicketForm.title, "包裹签收核实").label("title"),
        func.coalesce(TicketForm.issue_type, "签收核实").label("issue_type"),
        TicketEvent.kind.label("latest_event_kind"), TicketEvent.occurred_at.label("latest_event_at"),
        TicketEvent.id.label("latest_event_id"), func.coalesce(reopen == "reopen_requested", False).label("reopen_pending"),
        case((Ticket.status.in_(("已解决", "已关闭")), 0), else_=legacy_follow_ups + task_follow_ups)
        .label("pending_follow_up_count"),
        case((TicketCase.ticket_id.is_not(None), "assistant"), (TicketForm.ticket_id.is_not(None), "buyer"),
             else_="legacy").label("source"),
        func.coalesce(recent_investigation, case((TicketCase.ticket_id.is_not(None), "recorded"),
                                               else_="none")).label("investigation"),
        created.label("created_at"), public_reply.label("latest_reply_at"),
        func.nullif(func.max(func.coalesce(last_event, ""), func.coalesce(last_assignment, "")), "").label("updated_at"),
    ).join(Order, Order.number == Ticket.order_number)
        .outerjoin(TicketEvent, TicketEvent.id == latest_public)
        .outerjoin(TicketForm, TicketForm.ticket_id == Ticket.id)
        .outerjoin(TicketCase, TicketCase.ticket_id == Ticket.id)).cte("ticket_queue")


FACTS = _ticket_facts()
C = FACTS.c
OPEN = ~C.status.in_(("已解决", "已关闭"))
ACTIVE = or_(C.reopen_pending, C.status.in_(("待核实", "核实中")))
FEEDBACK = and_(C.status == "核实中", C.latest_event_kind == "buyer_message")
FOLLOW_UP = C.pending_follow_up_count > 0


def _private_scope(user: Account):
    """普通客服的个人任务和内部调查仅限本人负责的工单。"""
    return C.id.is_not(None) if user.role == "admin" else C.assignee_id == user.id


def visible_update_time(user: Account):
    """对其他客服的工单使用公开进展时间，避免暴露内部活动。"""
    return case((_private_scope(user), C.updated_at), else_=C.latest_event_at)


def predicates(user: Account):
    """生成列表队列和工作台可共用的角色口径。"""
    permitted = _private_scope(user)
    solved_today = select(1).where(
        TicketEvent.ticket_id == C.id, TicketEvent.kind == "resolved",
        func.date(TicketEvent.occurred_at, "+8 hours") == func.date("now", "+8 hours"),
    ).correlate(FACTS).exists()
    return {
        "all": C.id.is_not(None),
        "claim": and_(C.assignee_id.is_(None), or_(OPEN, C.reopen_pending)),
        "mine": C.assignee_id == user.id,
        "active": and_(permitted, ACTIVE),
        "follow_up": and_(permitted, FOLLOW_UP),
        "feedback": and_(permitted, FEEDBACK),
        "reopen": and_(permitted, C.reopen_pending),
        "attention": and_(permitted, or_(FEEDBACK, C.reopen_pending)),
        "waiting": and_(permitted, C.status == "待买家确认", ~C.reopen_pending),
        "resolved_today": and_(permitted, C.status == "已解决", solved_today),
    }


def criteria(user: Account, filters: TicketQueueQuery):
    """把筛选条件组合为数据库表达式，默认从角色允许的队列读取。"""
    scope = [predicates(user)[filters.queue]]
    if term := filters.q.strip():
        if term.startswith("#") and term[1:].isdigit():
            scope.append(cast(C.id, String) == term[1:])
        else:
            scope.append(or_(*(column.icontains(term, autoescape=True)
                               for column in (cast(C.id, String), C.order_number, C.tracking_number, C.title))))
    if filters.ticket_id is not None:
        scope.append(C.id == filters.ticket_id)
    for field in ("order", "tracking", "title"):
        value = getattr(filters, field).strip()
        if value:
            column = {"order": C.order_number, "tracking": C.tracking_number, "title": C.title}[field]
            scope.append(column.icontains(value, autoescape=True))
    for field in ("issue_type", "status", "source", "priority"):
        if (value := getattr(filters, field)) is not None:
            scope.append(C[field] == value)
    if filters.investigation is not None:
        scope.extend((_private_scope(user), C.investigation == filters.investigation))
    if filters.assignee == "me":
        scope.append(C.assignee_id == user.id)
    elif filters.assignee == "unassigned":
        scope.append(C.assignee_id.is_(None))
    elif filters.assignee:
        scope.append(C.assignee_id == int(filters.assignee))
    if filters.has_follow_up is not None:
        scope.extend((_private_scope(user), FOLLOW_UP if filters.has_follow_up else ~FOLLOW_UP))
    for column, start, end in ((C.created_at, filters.created_from, filters.created_to),
                               (visible_update_time(user), filters.updated_from, filters.updated_to)):
        local_day = func.date(column, "+8 hours")
        if start:
            scope.append(local_day >= start.isoformat())
        if end:
            scope.append(local_day <= end.isoformat())
    return and_(*scope)


def sort_columns(sort: str, user: Account):
    """按真实业务事实排序，并始终用工单编号打破并列。"""
    priority = case((C.priority == "高", 0), (C.priority == "普通", 1), else_=2)
    updated = func.julianday(visible_update_time(user)).desc().nulls_last()
    created = func.julianday(C.created_at)
    order = {
        "task": (case((C.reopen_pending, 0), (FEEDBACK, 1), (and_(_private_scope(user), FOLLOW_UP), 2),
                      (ACTIVE, 3), else_=4),
                 priority, func.julianday(C.latest_event_at).asc().nulls_last(), updated),
        "updated_desc": (updated,),
        "created_desc": (created.desc().nulls_last(),),
        "created_asc": (created.asc().nulls_last(),),
        "priority": (priority, updated),
    }
    return (*order[sort], C.id.desc())


def rows(condition, *order):
    """同一查询读取分页工单与负责人显示名，避免逐条查账号。"""
    return (select(Ticket, Account, *C).select_from(Ticket).join(FACTS, C.id == Ticket.id)
            .outerjoin(Account, Account.id == Ticket.assignee_id).where(condition).order_by(*order))
