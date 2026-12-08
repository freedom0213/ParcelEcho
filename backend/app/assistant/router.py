from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

from app.auth.dependencies import CurrentAccount, Database, SupportAccount
from . import conversations
from .schemas import (
    ChatReply, ChatRequest, ConversationDetail, ConversationMessage, ConversationStart, InvestigationNumber,
    ConversationSummary, ConversationUpdate, SupportInvestigationReply, SupportInvestigationRequest,
    TicketAssistantReply, TicketAssistantRequest, TicketEvidenceReview,
)
from .service import answer_question, read_ai_observability
from .support_investigation import run_support_investigation, saved_support_investigation
from .ticket_assistant import draft_ticket_reply
from .ticket_evidence import review_ticket_evidence

router = APIRouter(prefix="/api", tags=["回音助手"])


@router.get("/assistant/conversations", response_model=list[ConversationSummary])
def buyer_conversations(user: CurrentAccount, db: Database):
    return conversations.list_conversations(db, user)


@router.post("/assistant/conversations", response_model=ConversationSummary, status_code=201)
def start_conversation(data: ConversationStart, user: CurrentAccount, db: Database):
    return conversations.start_conversation(db, user, data.order_number)


@router.get("/assistant/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation_detail(conversation_id: int, user: CurrentAccount, db: Database):
    return conversations.conversation_detail(db, user, conversation_id)


@router.patch("/assistant/conversations/{conversation_id}", response_model=ConversationSummary)
def update_conversation(conversation_id: int, data: ConversationUpdate, user: CurrentAccount, db: Database):
    return conversations.update_conversation(db, user, conversation_id, data)


@router.delete("/assistant/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, user: CurrentAccount, db: Database):
    conversations.delete_conversation(db, user, conversation_id)
    return Response(status_code=204)


@router.post("/assistant/conversations/{conversation_id}/stream")
def conversation_stream(conversation_id: int, data: ConversationMessage, request: Request, user: CurrentAccount):
    events = conversations.stream_message(request.app.state.sessions, user, conversation_id, data)
    return StreamingResponse(events, media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no"})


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


@router.get("/support/tickets/{ticket_id}/evidence", response_model=TicketEvidenceReview)
def ticket_evidence(ticket_id: int, request: Request, user: SupportAccount):
    """读取客服当前工单的材料和建议操作。"""
    return review_ticket_evidence(request.app.state.sessions, user, ticket_id)


@router.post("/support/tickets/{ticket_id}/assistant/investigate", response_model=SupportInvestigationReply)
def ticket_signature_investigation(ticket_id: int, data: SupportInvestigationRequest, request: Request, user: SupportAccount):
    """运行签收调查并保存可供客服回看、起草的结果。"""
    return run_support_investigation(request.app.state.sessions, user, ticket_id, data)


@router.get("/support/tickets/{ticket_id}/assistant/investigate", response_model=SupportInvestigationReply)
def read_ticket_signature_investigation(ticket_id: int, request: Request, user: SupportAccount,
                                        investigation_id: InvestigationNumber | None = None):
    """回看指定调查，未指定编号时读取该工单最近保存的调查。"""
    return saved_support_investigation(request.app.state.sessions, user, ticket_id, investigation_id)
