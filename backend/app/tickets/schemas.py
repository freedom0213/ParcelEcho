from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

EvidenceVersion = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class TicketSummary(BaseModel):
    """列表所需的工单状态。"""

    model_config = ConfigDict(from_attributes=True)
    id: int
    order_number: str
    status: str


class TicketEventView(BaseModel):
    """工单中的一条进度或反馈。"""

    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    text: str
    occurred_at: str
    outcome: str | None
    source_report_id: int | None


class BuyerTicket(TicketSummary):
    """买家看到的公开进度。"""

    events: list[TicketEventView]


class BuyerTicketSummary(TicketSummary):
    product: str
    tracking_number: str
    title: str
    created_at: str | None
    unread_reply: bool
    updated_at: str | None
    latest_reply: str | None


class BuyerTicketDetail(BuyerTicketSummary):
    events: list[TicketEventView]
    submitted_question: str | None = None
    issue_type: str
    source: str | None
    shipment_status: str
    reopen_pending: bool


TicketPriority = Literal["高", "普通", "低"]


class TicketStaff(BaseModel):
    """负责人显示和选择所需的最小账号信息。"""

    model_config = ConfigDict(from_attributes=True)
    id: int
    display_name: str


class TicketAccess(BaseModel):
    """工单归属以及当前账号可执行的操作。"""

    assignee: TicketStaff | None
    priority: TicketPriority
    can_claim: bool
    can_assign: bool
    can_process: bool


class TicketAssignmentView(BaseModel):
    """客服内部可见的工单归属历史。"""

    id: int
    previous_assignee: TicketStaff | None
    assignee: TicketStaff
    actor: TicketStaff
    action: Literal["claim", "assign", "transfer"]
    reason: str
    occurred_at: str


class AssignTicket(BaseModel):
    """接收人、页面所见的原负责人及分派理由。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    assignee_id: int = Field(gt=0)
    previous_assignee_id: int | None = Field(gt=0)
    reason: str = Field(min_length=1, max_length=500)


class SetTicketPriority(BaseModel):
    """客服手动选择的工单优先级。"""

    priority: TicketPriority


class SupportTicket(BuyerTicket, TicketAccess):
    """客服可核对的原话、AI 证据和完整工单记录。"""

    investigation_id: str | None = None
    question: str | None = None
    evidence: dict | None = None
    title: str
    issue_type: str
    reopen_pending: bool
    evidence_version: EvidenceVersion
    pending_follow_up_ids: list[int]
    tracking_number: str | None
    assignments: list[TicketAssignmentView]


class PublishFeedback(BaseModel):
    """客服依据指定的驿站反馈发布消息。"""

    report_id: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=1500)
    evidence_version: EvidenceVersion | None = None


class TicketMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=1500)


class TicketDraft(TicketMessage):
    title: str = Field(min_length=1, max_length=80)
    issue_type: Literal['签收核实', '物流异常', '包裹破损', '订单问题', '其他订单问题']


class LegacyTicketConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateTicket(TicketDraft):
    order_number: str = Field(min_length=1, max_length=64)


class SupportTicketSummary(TicketSummary, TicketAccess):
    """客服队列所需的公开进展和内部跟进数量。"""

    reopen_pending: bool
    latest_event_kind: str | None
    latest_event_at: str | None
    latest_event_id: int | None
    pending_follow_up_count: int
    title: str
    issue_type: str


SupportReplyAction = Literal['reply', 'progress', 'complete', 'close']


class SupportMessage(TicketMessage):
    """客服提交的回复及其状态操作，附带审核时的证据版本。"""

    action: SupportReplyAction
    evidence_version: EvidenceVersion | None = None


class VerificationNote(BaseModel):
    """客服记录的核实对象、结果和可选的待跟进事项。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    source: str = Field(min_length=1, max_length=100)
    findings: str = Field(min_length=1, max_length=1000)
    follow_up: str = Field(default="", max_length=500)


class VerificationFollowUpResult(TicketMessage):
    """客服实际跟进后记录的内部结果。"""


class ReopenDecision(TicketMessage):
    approve: bool


class TicketReadMark(BaseModel):
    event_id: int = Field(gt=0)


class TicketNotification(BaseModel):
    ticket_id: int
    event_id: int
    kind: str
    title: str
    occurred_at: str
    unread: bool
