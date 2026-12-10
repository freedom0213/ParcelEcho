from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.auth.dependencies import CurrentAccount, Database, SupportAccount
from . import service
from .schemas import (AssignTicket, BuyerTicket, BuyerTicketDetail, BuyerTicketSummary, CreateTicket, DraftRevision, LegacyTicketConfirmation,
                      PublishFeedback, ReopenDecision, SaveStaffReplyDraft, StaffReplyDraftView,
                      SupportMessage, SupportTicket, SupportTicketSummary, TicketDraft,
                      SetTicketPriority, TicketMessage, TicketNotification, TicketQueuePage, TicketQueueQuery,
                      TicketReadMark, TicketStaff, TicketWorkbench,
                      VerificationFollowUpResult, VerificationNote)

router = APIRouter(prefix="/api", tags=["人工核实"])


@router.post("/investigations/{number}/ticket", response_model=BuyerTicket)
def submit_ticket(number: str, user: CurrentAccount, db: Database,
                  draft: TicketDraft | LegacyTicketConfirmation | None = None):
    """确认提交一次已有调查。"""
    return service.submit_ticket(db, user, number, draft if isinstance(draft, TicketDraft) else None)


@router.get("/orders/{number}/tickets", response_model=list[BuyerTicket])
def buyer_tickets(number: str, user: CurrentAccount, db: Database):
    """读取原订单的公开工单进度。"""
    return service.buyer_tickets(db, user, number)


@router.post("/tickets/{ticket_id}/confirm-resolution", response_model=BuyerTicket)
def confirm_resolution(ticket_id: int, user: CurrentAccount, db: Database):
    """由所属买家确认问题已解决。"""
    return service.confirm_resolution(db, user, ticket_id)


@router.get("/buyer/tickets", response_model=list[BuyerTicketSummary])
def list_buyer_tickets(user: CurrentAccount, db: Database, order: str | None = None):
    return service.list_buyer_tickets(db, user, order)


@router.get("/buyer/tickets/{ticket_id}", response_model=BuyerTicketDetail)
def buyer_ticket_detail(ticket_id: int, user: CurrentAccount, db: Database):
    return service.buyer_ticket_detail(db, user, ticket_id)


@router.post("/buyer/tickets", response_model=BuyerTicketDetail, status_code=201)
def create_ticket(data: CreateTicket, user: CurrentAccount, db: Database):
    return service.create_ticket(db, user, data)


@router.post("/buyer/tickets/{ticket_id}/messages", response_model=BuyerTicketDetail)
def buyer_message(ticket_id: int, data: TicketMessage, user: CurrentAccount, db: Database):
    return service.buyer_message(db, user, ticket_id, data.text)


@router.post("/buyer/tickets/{ticket_id}/reopen", response_model=BuyerTicketDetail)
def request_reopen(ticket_id: int, data: TicketMessage, user: CurrentAccount, db: Database):
    return service.request_reopen(db, user, ticket_id, data.text)


@router.post("/buyer/tickets/{ticket_id}/read", status_code=204)
def mark_read(ticket_id: int, data: TicketReadMark, user: CurrentAccount, db: Database):
    service.mark_read(db, user, ticket_id, data.event_id)


@router.get("/buyer/ticket-notifications", response_model=list[TicketNotification])
def buyer_notifications(user: CurrentAccount, db: Database):
    return service.buyer_notifications(db, user)


@router.get("/support/tickets", response_model=list[SupportTicketSummary])
def list_tickets(user: CurrentAccount, db: Database):
    """返回客服可见的工单列表。"""
    return service.list_tickets(db, user)


@router.get("/support/ticket-queue", response_model=TicketQueuePage)
def ticket_queue(filters: Annotated[TicketQueueQuery, Query()], user: SupportAccount, db: Database):
    """按已授权的队列、组合筛选及分页读取工单。"""
    return service.ticket_queue(db, user, filters)


@router.get("/support/ticket-workbench", response_model=TicketWorkbench)
def ticket_workbench(user: SupportAccount, db: Database):
    """返回与工单队列使用相同权限口径的工作台数据。"""
    return service.ticket_workbench(db, user)


@router.get("/support/tickets/{ticket_id}", response_model=SupportTicket)
def detail(ticket_id: int, user: CurrentAccount, db: Database):
    """返回工单详情，并按归属控制内部核实材料的可见范围。"""
    return service.support_detail(db, user, ticket_id, preview=True)


@router.get("/support/tickets/{ticket_id}/reply-draft", response_model=StaffReplyDraftView | None)
def read_reply_draft(ticket_id: int, user: SupportAccount, db: Database, response: Response):
    """恢复当前登录客服的私有回复草稿。"""
    response.headers["Cache-Control"] = "no-store"
    return service.read_reply_draft(db, user, ticket_id)


@router.put("/support/tickets/{ticket_id}/reply-draft", response_model=StaffReplyDraftView)
def save_reply_draft(ticket_id: int, data: SaveStaffReplyDraft, user: SupportAccount, db: Database, response: Response):
    """保存当前登录客服的草稿，保留原有证据版本供复核。"""
    response.headers["Cache-Control"] = "no-store"
    return service.save_reply_draft(db, user, ticket_id, data)


@router.get("/support/ticket-assignees", response_model=list[TicketStaff])
def assignable_staff(user: SupportAccount, db: Database, include_inactive: bool = False):
    """供管理员选择可接手的成员或筛选历史负责人。"""
    return service.assignable_staff(db, user, include_inactive=include_inactive)


@router.post("/support/tickets/{ticket_id}/claim", response_model=SupportTicket)
def claim(ticket_id: int, user: SupportAccount, db: Database):
    """将公共队列工单领取到本人名下。"""
    return service.claim_ticket(db, user, ticket_id)


@router.post("/support/tickets/{ticket_id}/assignment", response_model=SupportTicket)
def assign(ticket_id: int, data: AssignTicket, user: SupportAccount, db: Database):
    """将工单分配或转派给指定客服。"""
    return service.assign_ticket(db, user, ticket_id, data)


@router.post("/support/tickets/{ticket_id}/priority", response_model=SupportTicket)
def set_priority(ticket_id: int, data: SetTicketPriority, user: SupportAccount, db: Database):
    """更新手动指定的工单优先级。"""
    return service.set_priority(db, user, ticket_id, data.priority)


@router.post("/support/tickets/{ticket_id}/start", response_model=SupportTicket)
def start_review(ticket_id: int, user: CurrentAccount, db: Database):
    """将工单标记为正在人工核实。"""
    return service.start_review(db, user, ticket_id)


@router.post("/support/tickets/{ticket_id}/feedback", response_model=SupportTicket)
def publish_feedback(ticket_id: int, data: PublishFeedback, user: CurrentAccount, db: Database):
    """发布由买家查看的处理进度或结论。"""
    return service.publish_feedback(db, user, ticket_id, data)


@router.post("/support/tickets/{ticket_id}/messages", response_model=SupportTicket)
def support_message(ticket_id: int, data: SupportMessage, user: CurrentAccount, db: Database):
    """发布客服公开回复或返回原请求的发布回执。"""
    return service.support_message(db, user, ticket_id, data)


@router.get("/support/tickets/{ticket_id}/publication-receipts/{request_id}", response_model=SupportTicket)
def read_publication_receipt(ticket_id: int, request_id: DraftRevision, user: SupportAccount, db: Database):
    """查询当前客服曾发起的发布结果，无需重新提交正文。"""
    return service.read_reply_publication(db, user, ticket_id, request_id)


@router.post("/support/tickets/{ticket_id}/verification-notes", response_model=SupportTicket)
def add_verification_note(ticket_id: int, data: VerificationNote, user: SupportAccount, db: Database):
    """保存客服内部核实材料，返回包含新记录的客服工单视图。"""
    return service.add_verification_note(db, user, ticket_id, data)


@router.post("/support/tickets/{ticket_id}/verification-notes/{note_id}/complete", response_model=SupportTicket)
def complete_verification_follow_up(ticket_id: int, note_id: int, data: VerificationFollowUpResult,
                                    user: SupportAccount, db: Database):
    """保存指定核实记录的内部跟进结果并完成待办。"""
    return service.complete_verification_follow_up(db, user, ticket_id, note_id, data.text)


@router.post("/support/tickets/{ticket_id}/verification-tasks/{task_id}/complete", response_model=SupportTicket)
def complete_verification_task(ticket_id: int, task_id: int, data: VerificationFollowUpResult,
                               user: SupportAccount, db: Database):
    """提交一项内部待办的实际结果。"""
    return service.complete_verification_task(db, user, ticket_id, task_id, data.text)


@router.post("/support/tickets/{ticket_id}/reopen", response_model=SupportTicket)
def decide_reopen(ticket_id: int, data: ReopenDecision, user: CurrentAccount, db: Database):
    return service.decide_reopen(db, user, ticket_id, data)
