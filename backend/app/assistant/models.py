from sqlalchemy import JSON, ForeignKey, ForeignKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class InvestigationRun(Base):
    """保留一次问答的操作摘要，供管理端追查调用路径。"""

    __tablename__ = "investigation_runs"
    number: Mapped[str] = mapped_column(primary_key=True)
    started_at: Mapped[str] = mapped_column(index=True)
    order_number: Mapped[str | None]
    status: Mapped[str]
    elapsed_ms: Mapped[int]
    steps: Mapped[list[dict]] = mapped_column(JSON)


class InvestigationHandoff(Base):
    """需要人工核实的单订单调查及其授权归属。"""

    __tablename__ = "investigation_handoffs"
    number: Mapped[str] = mapped_column(ForeignKey("investigation_runs.number"), primary_key=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    order_number: Mapped[str] = mapped_column(ForeignKey("orders.number"))
    question: Mapped[str]
    evidence: Mapped[dict] = mapped_column(JSON)


class AssistantRunContext(Base):
    """一次问答采用的 Prompt 和送给模型的知识来源。"""

    __tablename__ = "ai_run_context"
    __table_args__ = (
        ForeignKeyConstraint(["prompt_key", "prompt_version"], ["prompt_versions.template_key", "prompt_versions.version"]),
    )

    number: Mapped[str] = mapped_column(ForeignKey("investigation_runs.number"), primary_key=True)
    prompt_key: Mapped[str]
    prompt_version: Mapped[int]
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    knowledge_status: Mapped[str]
    knowledge_elapsed_ms: Mapped[int]
    sources: Mapped[list[dict]] = mapped_column(JSON)


class SupportInvestigationResult(Base):
    """保存客服签收调查的原始证据、模型结论和复用时所需的证据版本。"""

    __tablename__ = "support_investigation_results"

    number: Mapped[str] = mapped_column(ForeignKey("ai_run_context.number"), primary_key=True)
    evidence_version: Mapped[str]
    observations: Mapped[dict] = mapped_column(JSON)
    assessment: Mapped[dict] = mapped_column(JSON)


class BuyerConversation(Base):
    __tablename__ = "buyer_conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    order_number: Mapped[str | None] = mapped_column(ForeignKey("orders.number"))
    title: Mapped[str]
    revision: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[str]
    deleted_at: Mapped[str | None]


class BuyerExchange(Base):
    __tablename__ = "buyer_conversation_exchanges"

    conversation_id: Mapped[int] = mapped_column(ForeignKey("buyer_conversations.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str]
    reply: Mapped[dict] = mapped_column(JSON)
