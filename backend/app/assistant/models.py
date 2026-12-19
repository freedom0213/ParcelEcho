# 定义 AI 调查、人工核实材料、追踪上下文和买家会话的数据库表模型。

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
    agent_prompts: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))


class SupportInvestigationResult(Base):
    """保存客服签收调查的原始证据、模型结论和复用时所需的证据版本。"""

    __tablename__ = "support_investigation_results"

    number: Mapped[str] = mapped_column(ForeignKey("ai_run_context.number"), primary_key=True)
    evidence_version: Mapped[str]
    observations: Mapped[dict] = mapped_column(JSON)
    assessment: Mapped[dict] = mapped_column(JSON)


# 保存买家会话的所有者、关联订单、标题、版本和软删除时间。
class BuyerConversation(Base):
    __tablename__ = "buyer_conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    order_number: Mapped[str | None] = mapped_column(ForeignKey("orders.number"))
    title: Mapped[str]
    revision: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[str]
    deleted_at: Mapped[str | None]


# 保存会话某个版本的一轮提问及完整回复。
class BuyerExchange(Base):
    __tablename__ = "buyer_conversation_exchanges"

    conversation_id: Mapped[int] = mapped_column(ForeignKey("buyer_conversations.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str]
    reply: Mapped[dict] = mapped_column(JSON)
