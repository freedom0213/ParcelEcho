# 定义买家 AI 会话、物流咨询、客服工单辅助和运行记录的 HTTP 接口。

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from app.auth.dependencies import AdminAccount, CurrentAccount, Database, SupportAccount
from app.tickets.service import support_detail
from .models import InvestigationRun
from . import conversations
from .schemas import (
    ChatReply, ChatRequest, ConversationDetail, ConversationMessage, ConversationStart, InvestigationNumber,
    ConversationSummary, ConversationUpdate, SupportInvestigationReply, SupportInvestigationRequest,
    TicketAssistantReply, TicketAssistantRequest, TicketEvidenceReview,
)
from .service import answer_question, read_ai_observability
from .support_investigation import legacy_steps, saved_support_investigation
from .supervisor import orchestrate, replay
from .supervisor_schemas import OrchestrateReply, OrchestrateRequest
from .ticket_evidence import review_ticket_evidence

router = APIRouter(prefix="/api", tags=["回音助手"])


# 返回登录买家的会话列表。
@router.get("/assistant/conversations", response_model=list[ConversationSummary])
def buyer_conversations(user: CurrentAccount, db: Database):
    return conversations.list_conversations(db, user)


# 创建一个买家会话，可在创建时绑定订单。
@router.post("/assistant/conversations", response_model=ConversationSummary, status_code=201)
def start_conversation(data: ConversationStart, user: CurrentAccount, db: Database):
    return conversations.start_conversation(db, user, data.order_number)


# 返回指定会话及其历史问答。
@router.get("/assistant/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation_detail(conversation_id: int, user: CurrentAccount, db: Database):
    return conversations.conversation_detail(db, user, conversation_id)


# 修改会话标题或关联订单。
@router.patch("/assistant/conversations/{conversation_id}", response_model=ConversationSummary)
def update_conversation(conversation_id: int, data: ConversationUpdate, user: CurrentAccount, db: Database):
    return conversations.update_conversation(db, user, conversation_id, data)


# 软删除指定买家会话，成功后返回 204。
@router.delete("/assistant/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, user: CurrentAccount, db: Database):
    conversations.delete_conversation(db, user, conversation_id)
    return Response(status_code=204)


# 接收买家会话消息，将生成过程作为 SSE 响应流返回。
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
def ai_observability(user: AdminAccount, db: Database, number: str | None = None) -> dict:
    """展示当前 AI 配置和实际执行的最近调查。"""
    return read_ai_observability(db, user, number)


@router.get("/support/tickets/{ticket_id}/source-investigation")
def source_investigation(ticket_id: int, user: SupportAccount, db: Database) -> dict:
    """返回该工单所关联的买家调查摘要，不开放全局运行追踪。"""
    ticket = support_detail(db, user, ticket_id)
    run = db.get(InvestigationRun, ticket.investigation_id) if ticket.investigation_id else None
    if run is None:
        raise HTTPException(404, "当前工单没有可回看的来源调查")
    allowed = {"query_tracking", "read_signature", "read_station_records", "read_delivery_proof"}
    return {"number": run.number, "order_number": ticket.order_number, "started_at": run.started_at,
            "status": run.status, "steps": [{"tool": step["tool"], "status": step["status"]}
                                           for step in run.steps if step.get("tool") in allowed]}


@router.post("/support/tickets/{ticket_id}/assistant", response_model=TicketAssistantReply)
def ticket_assistant(ticket_id: int, data: TicketAssistantRequest, request: Request, user: SupportAccount):
    """使用该工单的证据和生效配置生成待复核草稿。"""
    return orchestrate(request.app.state.sessions, user, ticket_id, data)


@router.get("/support/tickets/{ticket_id}/evidence", response_model=TicketEvidenceReview)
def ticket_evidence(ticket_id: int, request: Request, user: SupportAccount):
    """读取客服当前工单的材料和建议操作。"""
    return review_ticket_evidence(request.app.state.sessions, user, ticket_id)


@router.post("/support/tickets/{ticket_id}/assistant/investigate", response_model=SupportInvestigationReply)
def ticket_signature_investigation(ticket_id: int, data: SupportInvestigationRequest, request: Request, user: SupportAccount):
    """运行签收调查并保存可供客服回看、起草的结果。"""
    investigation = OrchestrateRequest(**data.model_dump(), include_draft=False)
    result = orchestrate(request.app.state.sessions, user, ticket_id, investigation, refresh_signature=True)
    if result.status != "completed":
        raise HTTPException(502, "签收调查未查全必要的凭证或未完成报告，请重试或手动核对物流证据。")
    return SupportInvestigationReply(
        assessment=result.report, steps=legacy_steps([step.model_dump() for step in result.steps]),
        sources=result.sources, investigation_id=result.investigation_id, evidence_version=result.evidence_version,
    )


@router.get("/support/tickets/{ticket_id}/assistant/investigate", response_model=SupportInvestigationReply)
def read_ticket_signature_investigation(ticket_id: int, request: Request, user: SupportAccount,
                                        investigation_id: InvestigationNumber | None = None):
    """回看指定调查，未指定编号时读取该工单最近保存的调查。"""
    return saved_support_investigation(request.app.state.sessions, user, ticket_id, investigation_id)


@router.post("/support/tickets/{ticket_id}/assistant/orchestrate", response_model=OrchestrateReply)
def run_orchestration(ticket_id: int, data: OrchestrateRequest, request: Request, user: SupportAccount):
    """执行只读客服调查。"""
    return orchestrate(request.app.state.sessions, user, ticket_id, data)


@router.get("/support/tickets/{ticket_id}/assistant/orchestrate", response_model=OrchestrateReply)
def read_orchestration(ticket_id: int, user: SupportAccount, db: Database):
    """回看最近一次主管编排。"""
    return replay(db, user, ticket_id)
