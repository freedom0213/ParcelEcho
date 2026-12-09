from fastapi import APIRouter

from app.auth.dependencies import CurrentAccount, Database, SupportAccount
from . import service
from .schemas import (BuyerTicket, BuyerTicketDetail, BuyerTicketSummary, CreateTicket, LegacyTicketConfirmation,
                      PublishFeedback, ReopenDecision, SupportMessage, SupportTicket, SupportTicketSummary, TicketDraft,
                      TicketMessage, TicketNotification, TicketReadMark, VerificationFollowUpResult, VerificationNote)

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


@router.get("/support/tickets/{ticket_id}", response_model=SupportTicket)
def detail(ticket_id: int, user: CurrentAccount, db: Database):
    """读取客服所需的工单证据及内部反馈。"""
    return service.support_detail(db, user, ticket_id)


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
    return service.support_message(db, user, ticket_id, data)


@router.post("/support/tickets/{ticket_id}/verification-notes", response_model=SupportTicket)
def add_verification_note(ticket_id: int, data: VerificationNote, user: SupportAccount, db: Database):
    """保存客服内部核实材料，返回包含新记录的客服工单视图。"""
    return service.add_verification_note(db, user, ticket_id, data)


@router.post("/support/tickets/{ticket_id}/verification-notes/{note_id}/complete", response_model=SupportTicket)
def complete_verification_follow_up(ticket_id: int, note_id: int, data: VerificationFollowUpResult,
                                    user: SupportAccount, db: Database):
    """保存指定核实记录的内部跟进结果并完成待办。"""
    return service.complete_verification_follow_up(db, user, ticket_id, note_id, data.text)


@router.post("/support/tickets/{ticket_id}/reopen", response_model=SupportTicket)
def decide_reopen(ticket_id: int, data: ReopenDecision, user: CurrentAccount, db: Database):
    return service.decide_reopen(db, user, ticket_id, data)
