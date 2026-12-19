"""客服编排的请求、任务和结果边界。"""
from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from .schemas import KnowledgeSource, SignatureAssessment, SupportInvestigationRequest, SupportInvestigationStep

Agent = Literal["logistics", "signature", "knowledge", "report"]


class OrchestrateRequest(SupportInvestigationRequest):
    """仅允许客服指定问题、版本与草稿开关。"""

    model_config = ConfigDict(extra="forbid")
    include_draft: bool = False


class SupervisorDecision(BaseModel):
    """模型不能指定身份、工具或工单。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    next_agent: Literal[Agent, "finish"]
    task: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=300)


class SubAgentTask(BaseModel):
    """服务端绑定的任务范围。"""

    agent: Agent
    task: str
    ticket_id: int
    order_number: str
    parcel_id: int | None
    evidence_version: str
    context: dict


class SubAgentResult(BaseModel):
    """子图仅向主管返回事实与缺口。"""

    agent: Agent
    status: Literal["ok", "partial", "failed"] = "ok"
    summary: str
    facts: dict = Field(default_factory=dict)
    gaps: list[str] = Field(default_factory=list)
    needs: list[Agent] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    elapsed_ms: int = 0


class SupervisionState(TypedDict, total=False):
    """每轮主管读取的任务板。"""

    results: dict[str, SubAgentResult]
    attempts: dict[str, int]
    decisions: int
    next_agent: str
    task: str
    exhausted: bool


class PlanItem(BaseModel):
    """实际派发的任务。"""

    agent: Agent
    task: str


class AgentStep(SupportInvestigationStep):
    """带执行角色的轨迹。"""

    agent: str


class ReplyDraft(BaseModel):
    """供人工复核的临时草稿。"""

    review: str
    draft: str
    reply_action: Literal["reply", "progress", "complete", "close"]


class OrchestrateReply(BaseModel):
    """一次编排或回看的公开结果。"""

    investigation_id: str
    evidence_version: str
    is_current: bool
    status: Literal["completed", "partial", "failed"]
    plan: list[PlanItem]
    steps: list[AgentStep]
    report: SignatureAssessment
    draft: ReplyDraft | None = None
    sources: list[KnowledgeSource]
    reused: bool
