from fastapi import APIRouter

from app.auth.dependencies import CurrentAccount, Database
from . import service
from .schemas import BuyerTicket, PublishFeedback, SupportTicket, TicketSummary

router = APIRouter(prefix="/api", tags=["人工核实"])


@router.post("/investigations/{number}/ticket", response_model=BuyerTicket)
def submit_ticket(number: str, user: CurrentAccount, db: Database):
    """确认提交一次已有调查。"""
    return service.submit_ticket(db, user, number)


@router.get("/orders/{number}/tickets", response_model=list[BuyerTicket])
def buyer_tickets(number: str, user: CurrentAccount, db: Database):
    """读取原订单的公开工单进度。"""
    return service.buyer_tickets(db, user, number)


@router.post("/tickets/{ticket_id}/confirm-resolution", response_model=BuyerTicket)
def confirm_resolution(ticket_id: int, user: CurrentAccount, db: Database):
    """由所属买家确认问题已解决。"""
    return service.confirm_resolution(db, user, ticket_id)


@router.get("/support/tickets", response_model=list[TicketSummary])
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
