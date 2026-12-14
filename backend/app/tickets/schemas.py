from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

EvidenceVersion = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
DraftRevision = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
SupportReplyAction = Literal['reply', 'progress', 'complete', 'close']
ReplyTargetStatus = Literal["待买家补充", "核实中", "待买家确认", "已关闭"]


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
    parcel_id: int | None = None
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
TicketIssue = Literal["签收核实", "物流异常", "包裹破损", "订单问题", "其他订单问题"]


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
    parcel_id: int | None = None
    assignments: list[TicketAssignmentView]
    verification_records: list["VerificationRecordView"]
    reply_publications: list["ReplyPublicationView"]
    publication_receipt: "ReplyPublicationView | None" = None


class ReplyPublicationView(BaseModel):
    """提供某次发布的原始结果和操作人，仅供授权客服查阅。"""

    event_id: int
    published_by: TicketStaff
    published_at: str
    text: str
    action: SupportReplyAction
    status_after: ReplyTargetStatus


class PublishFeedback(BaseModel):
    """客服依据指定的驿站反馈发布消息。"""

    report_id: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=1500)
    evidence_version: EvidenceVersion | None = None
    draft_revision: DraftRevision | None = None
    expected_status: ReplyTargetStatus | None = None
    request_id: DraftRevision | None = None


class TicketMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=1500)


class TicketDraft(TicketMessage):
    title: str = Field(min_length=1, max_length=80)
    issue_type: TicketIssue


class LegacyTicketConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateTicket(TicketDraft):
    order_number: str = Field(min_length=1, max_length=64)
    parcel_id: int | None = Field(default=None, gt=0, le=2**63 - 1)


class SupportTicketSummary(TicketSummary, TicketAccess):
    """客服队列所需的公开进展和内部跟进数量。"""

    reopen_pending: bool
    latest_event_kind: str | None
    latest_event_at: str | None
    latest_event_id: int | None
    pending_follow_up_count: int
    title: str
    issue_type: str


TicketQueueName = Literal["claim", "mine", "follow_up", "all", "feedback", "reopen",
                          "active", "attention", "waiting", "resolved_today"]
TicketSource = Literal["buyer", "assistant", "legacy"]
TicketInvestigationState = Literal["none", "recorded", "failed"]


class TicketQueueQuery(BaseModel):
    """校验服务端队列、组合筛选、排序与分页参数。"""

    queue: TicketQueueName = "all"
    q: str = Field(default="", max_length=100)
    ticket_id: int | None = Field(default=None, gt=0, le=2**63 - 1)
    order: str = Field(default="", max_length=64)
    tracking: str = Field(default="", max_length=64)
    title: str = Field(default="", max_length=80)
    issue_type: TicketIssue | None = None
    status: Literal["待核实", "核实中", "待买家确认", "待买家补充", "已解决", "已关闭"] | None = None
    source: TicketSource | None = None
    investigation: TicketInvestigationState | None = None
    assignee: str | None = Field(default=None, pattern=r"^(me|unassigned|[1-9][0-9]{0,17})$")
    priority: TicketPriority | None = None
    has_follow_up: bool | None = None
    created_from: date | None = None
    created_to: date | None = None
    updated_from: date | None = None
    updated_to: date | None = None
    sort: Literal["task", "updated_desc", "created_desc", "created_asc", "priority"] = "task"
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=100)

    @model_validator(mode="after")
    def check_dates(self) -> "TicketQueueQuery":
        """拒绝开始日期晚于结束日期的筛选。"""
        for start, end in ((self.created_from, self.created_to), (self.updated_from, self.updated_to)):
            if start and end and start > end:
                raise ValueError("开始日期必须早于或等于结束日期")
        return self


class TicketQueueRow(SupportTicketSummary):
    """工单表格使用的运单、创建来源、实际调查记录及时间。"""

    tracking_number: str | None
    source: TicketSource
    investigation: TicketInvestigationState | None
    created_at: str | None
    updated_at: str | None
    latest_reply_at: str | None


class TicketQueuePage(BaseModel):
    """返回筛选后的完整计数和当前页的工单。"""

    items: list[TicketQueueRow]
    total: int
    page: int
    page_size: int


class RecentTicketAssignment(BaseModel):
    """管理员工作台可以跳转的近期领取及分派记录。"""

    ticket_id: int
    title: str
    assignee: str
    action: Literal["claim", "assign", "transfer"]
    occurred_at: str


class TicketWorkbench(BaseModel):
    """使用相同队列口径的工作台计数与近期任务。"""

    counts: dict[str, int]
    attention: list[TicketQueueRow]
    follow_ups: list[TicketQueueRow]
    recent_assignments: list[RecentTicketAssignment]


class StaffReplyDraftView(BaseModel):
    """此登录客服可恢复的回复、处理方式及当时的证据版本。"""

    model_config = ConfigDict(from_attributes=True)
    text: str
    reply_action: SupportReplyAction
    report_id: int | None
    evidence_version: EvidenceVersion
    revision: DraftRevision
    updated_at: str


class SaveStaffReplyDraft(BaseModel):
    """保存私有回复，并带上页面来源和先前版本供并发校验。"""

    text: str = Field(max_length=1500)
    reply_action: SupportReplyAction
    report_id: int | None = Field(default=None, gt=0)
    evidence_version: EvidenceVersion
    expected_username: str = Field(min_length=1, max_length=100)
    expected_revision: DraftRevision | None
    editor_id: DraftRevision
    edit_sequence: int = Field(gt=0, le=2**31 - 1)


class CloseFollowUpResolution(BaseModel):
    """记录关闭时如何处理本次确认所见的剩余内部待办。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    action: Literal["cancel", "explain"]
    reason: str = Field(min_length=1, max_length=1000)


class SupportMessage(TicketMessage):
    """客服提交的回复及其状态操作，附带审核时的证据版本。"""

    action: SupportReplyAction
    evidence_version: EvidenceVersion | None = None
    draft_revision: DraftRevision | None = None
    expected_status: ReplyTargetStatus | None = None
    follow_up_resolution: CloseFollowUpResolution | None = None
    request_id: DraftRevision | None = None

    @model_validator(mode="after")
    def check_follow_up_resolution(self) -> "SupportMessage":
        """待办处置只能随关闭提交，且必须绑定客服核对过的证据版本。"""
        if self.follow_up_resolution and (self.action != "close" or self.evidence_version is None):
            raise ValueError("关闭时处理待办必须附带已确认的工单版本。")
        return self


class VerificationNote(BaseModel):
    """客服记录的核实对象、结果和可选的待跟进事项。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    source: str = Field(min_length=1, max_length=100)
    findings: str = Field(min_length=1, max_length=1000)
    follow_up: str = Field(default="", max_length=500)
    verified_at: AwareDatetime | None = None
    reference: str = Field(default="", max_length=300)
    request_id: DraftRevision | None = None
    tasks: list["VerificationTaskInput"] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def check_task_format(self) -> "VerificationNote":
        """避免新旧字段同时创建同一批待办。"""
        if self.follow_up and self.tasks:
            raise ValueError("旧式待跟进字段和多项待办不能同时填写。")
        return self


class VerificationTaskInput(BaseModel):
    """一项人工待办的内容及可选的预计跟进时间。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=500)
    due_at: AwareDatetime | None = None


class VerificationTaskView(BaseModel):
    """客服可见的一项跟进任务和独立完成结果。"""

    id: int
    text: str
    due_at: str | None
    result: str | None
    completed_at: str | None
    completed_by: TicketStaff | None
    disposition: TicketEventView | None = None
    disposition_by: TicketStaff | None = None


class VerificationRecordView(BaseModel):
    """新增核实记录的结构化信息，按原内部事件关联。"""

    note_id: int
    recorded_by: TicketStaff
    verified_at: str
    reference: str
    tasks: list[VerificationTaskView]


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
