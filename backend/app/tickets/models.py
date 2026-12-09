from sqlalchemy import ForeignKey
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


class TicketCase(Base):
    """来源调查与工单一对一绑定，支持已有数据库升级。"""

    __tablename__ = "ticket_cases"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigation_handoffs.number"), unique=True)


class TicketEvent(Base):
    """记录进度、私有驿站报告和公开回复。"""

    __tablename__ = "ticket_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    kind: Mapped[str]
    text: Mapped[str]
    occurred_at: Mapped[str]
    outcome: Mapped[str | None]
    source_report_id: Mapped[int | None] = mapped_column(ForeignKey("ticket_events.id"), unique=True)


class TicketForm(Base):
    __tablename__ = "ticket_forms"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    title: Mapped[str]
    issue_type: Mapped[str]


class TicketRead(Base):
    __tablename__ = "ticket_reads"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("ticket_events.id"))
