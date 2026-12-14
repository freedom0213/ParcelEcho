from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

PUBLIC_TICKET_EVENT_KINDS = (
    "submitted", "buyer_message", "started", "reply", "completed", "resolved", "closed",
    "reopen_requested", "reopened", "reopen_rejected",
)


class Ticket(Base):
    """一笔由买家提交的物流核实工单。"""

    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(ForeignKey("orders.number"))
    status: Mapped[str]
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    priority: Mapped[str] = mapped_column(server_default="普通")


class TicketParcel(Base):
    """记录工单明确关联的包裹，兼容未关联运单的历史工单。"""

    __tablename__ = "ticket_parcels"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    parcel_id: Mapped[int] = mapped_column(ForeignKey("parcels.id"), index=True)


class TicketAssignment(Base):
    """记录领取和转派的实际人员、理由及接收人。"""

    __tablename__ = "ticket_assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    previous_assignee_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    assignee_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    actor_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    action: Mapped[str]
    reason: Mapped[str]
    occurred_at: Mapped[str]


class TicketCase(Base):
    """来源调查与工单一对一绑定，支持已有数据库升级。"""

    __tablename__ = "ticket_cases"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigation_handoffs.number"), unique=True)


class TicketEvent(Base):
    """记录公开工单进度及内部核实材料。"""

    __tablename__ = "ticket_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    kind: Mapped[str]
    text: Mapped[str]
    occurred_at: Mapped[str]
    outcome: Mapped[str | None]
    source_report_id: Mapped[int | None] = mapped_column(ForeignKey("ticket_events.id"), unique=True)

    @property
    def follow_up_pending(self) -> bool:
        """判断核实记录是否还有待办，并兼容早期按正文保存的记录。"""
        return self.kind == "verification_note" and (
            self.outcome == "follow_up_pending"
            or (self.outcome is None and "\n待跟进 · " in self.text)
        )


class TicketForm(Base):
    __tablename__ = "ticket_forms"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    title: Mapped[str]
    issue_type: Mapped[str]


class StaffReplyDraft(Base):
    """保存单一客服在一张工单上的私有回复草稿与编辑版本。"""

    __tablename__ = "staff_reply_drafts"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    text: Mapped[str]
    reply_action: Mapped[str]
    report_id: Mapped[int | None] = mapped_column(ForeignKey("ticket_events.id"))
    evidence_version: Mapped[str]
    revision: Mapped[str]
    editor_id: Mapped[str]
    edit_sequence: Mapped[int]
    updated_at: Mapped[str]


class ReplyPublication(Base):
    """保存公开回复的发布人、发布结果及安全重试所需的请求标识。"""

    __tablename__ = "ticket_reply_publications"
    __table_args__ = (UniqueConstraint("actor_id", "request_id"),)
    event_id: Mapped[int] = mapped_column(ForeignKey("ticket_events.id"), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    actor_display_name: Mapped[str]
    action: Mapped[str]
    status_after: Mapped[str]
    request_id: Mapped[str | None]
    request_hash: Mapped[str | None]


class VerificationRecord(Base):
    """给新增核实事件补充可信记录人、核实时间和可选材料来源。"""

    __tablename__ = "ticket_verification_records"
    __table_args__ = (UniqueConstraint("staff_id", "request_id"),)
    note_id: Mapped[int] = mapped_column(ForeignKey("ticket_events.id"), primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    verified_at: Mapped[str]
    reference: Mapped[str]
    request_id: Mapped[str | None]


class VerificationTask(Base):
    """记录核实事项下可独立完成的待办，待办随所属工单负责人交接。"""

    __tablename__ = "ticket_verification_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("ticket_verification_records.note_id"))
    text: Mapped[str]
    due_at: Mapped[str | None]
    result_event_id: Mapped[int | None] = mapped_column(ForeignKey("ticket_events.id"))
    completed_by_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))


class TicketRead(Base):
    __tablename__ = "ticket_reads"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("ticket_events.id"))
