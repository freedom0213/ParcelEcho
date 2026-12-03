from pydantic import BaseModel, ConfigDict, Field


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


class SupportTicket(BuyerTicket):
    """客服可核对的原话、AI 证据和完整工单记录。"""

    investigation_id: str | None = None
    question: str | None = None
    evidence: dict | None = None


class PublishFeedback(BaseModel):
    """客服依据指定的驿站反馈发布消息。"""

    report_id: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=1500)
