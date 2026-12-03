from fastapi import APIRouter, Request

from app.auth.dependencies import CurrentAccount, Database, SupportAccount
from .schemas import ChatReply, ChatRequest, TicketAssistantReply, TicketAssistantRequest
from .service import answer_question, read_ai_observability
from .ticket_assistant import draft_ticket_reply

router = APIRouter(prefix="/api", tags=["回音助手"])


@router.post("/assistant/messages", response_model=ChatReply)
def general_message(data: ChatRequest, request: Request, user: CurrentAccount) -> ChatReply:
    """处理未指定订单的提问。"""
    return answer_question(request.app.state.sessions, user, data)


@router.post("/orders/{number}/messages", response_model=ChatReply)
def order_message(number: str, data: ChatRequest, request: Request, user: CurrentAccount) -> ChatReply:
    """将买家正在查看的订单关联到本次提问。"""
    return answer_question(request.app.state.sessions, user, data, number)


@router.get("/support/assistant")
def ai_observability(user: CurrentAccount, db: Database, number: str | None = None) -> dict:
    """展示当前 AI 配置和实际执行的最近调查。"""
    return read_ai_observability(db, user, number)


@router.post("/support/tickets/{ticket_id}/assistant", response_model=TicketAssistantReply)
def ticket_assistant(ticket_id: int, data: TicketAssistantRequest, request: Request, user: SupportAccount):
    """使用该工单的证据和生效配置生成待复核草稿。"""
    return draft_ticket_reply(request.app.state.sessions, user, ticket_id, data)
