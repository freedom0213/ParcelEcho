from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.knowledge.schemas import KnowledgeSource
from app.logistics.schemas import EventView
from app.tickets.schemas import EvidenceVersion, SupportReplyAction, TicketEventView

InvestigationNumber = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class ChatTurn(BaseModel):
    """浏览器提供的有限对话上下文，仅用于承接追问。"""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=3000)


class ChatRequest(BaseModel):
    """每次问答携带问题和当前会话的最近消息。"""

    message: str = Field(min_length=1, max_length=1200)
    history: list[ChatTurn] = Field(default_factory=list, max_length=8)


class PublicActivity(BaseModel):
    id: int
    label: str
    status: Literal["running", "done", "failed"]


class LookupOrder(BaseModel):
    number: str
    product: str


class LookupScan(BaseModel):
    occurred_at: str
    location: str
    status: str
    description: str = ""


class LookupParcel(LookupOrder):
    tracking_number: str
    status: str
    scans: list[LookupScan]


class LookupSignature(BaseModel):
    order_number: str
    scan: LookupScan
    evidence: list[str]
    pending: str | None = None
    station_scan: bool | None = None
    station_intake: bool | None = None
    pickup_record: bool | None = None
    door_proof: bool | None = None


class QueryContext(BaseModel):
    default_order: LookupOrder | None = None
    queried_orders: list[LookupOrder] = Field(default_factory=list)


class HandoffPreview(BaseModel):
    order: LookupOrder
    tracking_number: str
    issue_type: str
    summary: str


class ChatReply(BaseModel):
    """展示答案和本轮实际调用的业务工具。"""

    answer: str
    tools: list[str]
    investigation_id: str
    handoff_order: str | None = None
    sources: list[KnowledgeSource] = Field(default_factory=list)
    orders: list[LookupOrder] = Field(default_factory=list)
    parcels: list[LookupParcel] = Field(default_factory=list)
    signatures: list[LookupSignature] = Field(default_factory=list)
    activity: list[PublicActivity] = Field(default_factory=list)
    query_context: QueryContext | None = None
    handoff_preview: HandoffPreview | None = None


class ConversationStart(BaseModel):
    order_number: str | None = Field(default=None, max_length=128)


class ConversationUpdate(ConversationStart):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] | None = None


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_number: str | None
    title: str
    revision: int
    updated_at: str


class ConversationExchange(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    question: str
    reply: ChatReply


class ConversationDetail(ConversationSummary):
    exchanges: list[ConversationExchange]
    ticket_ids: dict[str, int]


class ConversationMessage(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
    revision: int = Field(ge=0)


class TicketAssistantRequest(BaseModel):
    """客服起草选用的反馈、处理方式和可复用的调查编号。"""

    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
    report_id: int | None = Field(default=None, ge=1)
    reply_action: SupportReplyAction | None = None
    use_current_evidence: bool = False
    evidence_version: EvidenceVersion | None = None
    source_investigation_id: InvestigationNumber | None = None


class SignatureEvidenceItem(BaseModel):
    """根据签收扫描查到的一份原始凭证。"""

    材料编号: str
    类型: str
    地点: str | None
    说明: str


class TicketEvidenceReview(BaseModel):
    """客服核对页展示的原始记录、建议操作和本次证据版本。"""

    tracking_number: str
    latest_scan: EventView | None
    previous_scan: EventView | None = None
    scan_gap_hours: int | None = None
    signature: EventView | None
    evidence: list[SignatureEvidenceItem]
    station_report: TicketEventView | None
    buyer_statements: list[TicketEventView] = Field(default_factory=list)
    pending: str
    recommendation: str
    next_step: SupportReplyAction | None = None
    latest_event_id: int | None
    evidence_version: EvidenceVersion


class TicketAssistantReply(BaseModel):
    """供客服审核的草稿、处理建议、来源调查及证据版本。"""

    ticket_id: int
    report_id: int | None
    draft: str
    review: str | None = None
    latest_event_id: int | None = None
    evidence_version: EvidenceVersion
    investigation_id: str
    source_investigation_id: InvestigationNumber | None = None
    reply_action: SupportReplyAction | None = None
    prompt_version: int
    sources: list[KnowledgeSource]


class SupportInvestigationRequest(BaseModel):
    """客服提交的签收核查问题，以及页面打开时的证据版本。"""

    question: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)] = ""
    evidence_version: EvidenceVersion | None = None


class SignatureAssessment(BaseModel):
    """供客服复核的事实、证据缺口和处理建议。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    confirmed: str = Field(min_length=1, max_length=600)
    pending: str = Field(min_length=1, max_length=600)
    recommendation: str = Field(min_length=1, max_length=600)


class SupportInvestigationStep(BaseModel):
    """调查中实际执行的一步及其结果摘要。"""

    tool: str
    status: Literal["成功", "失败"]
    evidence: str
    elapsed_ms: int | None = None


class SupportInvestigationReply(BaseModel):
    """签收核查结果、调用记录和当前证据是否仍可用于起草。"""

    assessment: SignatureAssessment
    steps: list[SupportInvestigationStep]
    sources: list[KnowledgeSource]
    investigation_id: str
    evidence_version: EvidenceVersion
    is_current: bool = True
