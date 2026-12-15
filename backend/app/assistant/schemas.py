# 定义 AI 客服接口的 Pydantic 数据结构，包括会话、证据卡片、工单草稿和回复。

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


# 描述买家前端可见的一条进度事件及其状态。
class PublicActivity(BaseModel):
    id: int
    label: str
    status: Literal["running", "done", "failed"]


# 提供工具返回或前端卡片使用的订单号和商品名。
class LookupOrder(BaseModel):
    number: str
    product: str


# 表示一条物流扫描的发生时间、地点、状态和说明。
class LookupScan(BaseModel):
    occurred_at: str
    location: str
    status: str
    description: str = ""


# 在订单摘要基础上增加运单号、包裹状态和扫描记录。
class LookupParcel(LookupOrder):
    tracking_number: str
    status: str
    scans: list[LookupScan]


# 汇总签收扫描、所查凭证和仍待核实的事项。
class LookupSignature(BaseModel):
    order_number: str
    scan: LookupScan
    evidence: list[str]
    pending: str | None = None
    station_scan: bool | None = None
    station_intake: bool | None = None
    pickup_record: bool | None = None
    door_proof: bool | None = None


# 区分会话默认关联订单和本轮实际查询过的订单。
class QueryContext(BaseModel):
    default_order: LookupOrder | None = None
    queried_orders: list[LookupOrder] = Field(default_factory=list)


# 提供提交人工核实前展示的订单、运单和问题摘要。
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


# 描述创建会话时可选的订单绑定。
class ConversationStart(BaseModel):
    order_number: str | None = Field(default=None, max_length=128)


# 描述会话可更新的标题与订单绑定。
class ConversationUpdate(ConversationStart):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] | None = None


# 提供会话列表使用的标题、订单号、版本与更新时间。
class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_number: str | None
    title: str
    revision: int
    updated_at: str


# 封装历史会话中的一轮提问和回复。
class ConversationExchange(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    question: str
    reply: ChatReply


# 在会话摘要上附上问答历史和已关联的工单编号。
class ConversationDetail(ConversationSummary):
    exchanges: list[ConversationExchange]
    ticket_ids: dict[str, int]


# 接收新消息和前端持有的版本号，用于检测并发更新。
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
