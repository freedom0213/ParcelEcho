from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.knowledge.schemas import KnowledgeSource


class ChatTurn(BaseModel):
    """浏览器提供的有限对话上下文，仅用于承接追问。"""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=3000)


class ChatRequest(BaseModel):
    """每次问答携带问题和当前会话的最近消息。"""

    message: str = Field(min_length=1, max_length=1200)
    history: list[ChatTurn] = Field(default_factory=list, max_length=8)


class ChatReply(BaseModel):
    """展示答案和本轮实际调用的业务工具。"""

    answer: str
    tools: list[str]
    investigation_id: str
    handoff_order: str | None = None
    sources: list[KnowledgeSource] = Field(default_factory=list)


class TicketAssistantRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
    report_id: int | None = Field(default=None, ge=1)


class TicketAssistantReply(BaseModel):
    ticket_id: int
    report_id: int | None
    draft: str
    investigation_id: str
    prompt_version: int
    sources: list[KnowledgeSource]
