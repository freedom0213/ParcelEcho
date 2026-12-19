# 记录助手运行中的工具、耗时和证据摘要，并发布适合给买家查看的处理进度。

from collections.abc import Callable
from datetime import datetime, timezone
from threading import Lock
from time import perf_counter
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.knowledge.schemas import KnowledgeSource
from .models import AssistantRunContext, InvestigationHandoff, InvestigationRun, SupportInvestigationResult
from .repository import save_run
from .schemas import PublicActivity

BUYER_ACTIVITY = {
    "list_my_orders": "查询名下订单",
    "query_tracking": "获取物流记录",
    "investigate_signature": "调查签收问题",
    "read_signature": "核对签收扫描",
    "read_station_records": "查询驿站入库与取件记录",
    "read_delivery_proof": "查询上门签收凭证",
    "search_logistics_faq": "查询物流服务规则",
    "answer_ready": "整理回复完成",
}


class RunTrace:
    """记录工具耗时与证据摘要，不保存密钥或买家聊天正文。"""

    # 初始化本轮追踪编号、计时、提示词版本、证据收集容器及可选的事件出口。
    def __init__(self, order_number: str | None, *, prompt_key: str, prompt_version: int,
                 ticket_id: int | None = None, emit=None):
        """初始化单次运行的步骤与来源。"""
        self.agent_prompts = None
        self.number = uuid4().hex
        self.order_number = order_number
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.started = perf_counter()
        self.steps: list[dict] = []
        self.prompt_key = prompt_key
        self.prompt_version = prompt_version
        self.ticket_id = ticket_id
        self.knowledge_status = "not_run"
        self.knowledge_elapsed_ms = 0
        self.sources: dict[int, KnowledgeSource] = {}
        self.lock = Lock()
        self.emit = emit
        self.public_activity: dict[int, PublicActivity] = {}

    # 把白名单内的步骤名称转换成买家可读的进度，并按需推送给前端。
    def publish(self, index: int, name: str, status):
        if name not in BUYER_ACTIVITY:
            return
        entry = PublicActivity(id=index, label=BUYER_ACTIVITY[name], status=status)
        with self.lock:
            self.public_activity[index] = entry
        if self.emit:
            self.emit({"type": "activity", "activity": entry.model_dump()})

    def run(self, agent, name, action, summary):
        """执行一个工具，依调用顺序保留结果和耗时。"""
        step = {"agent": agent, "tool": name}
        with self.lock:
            index = len(self.steps)
            self.steps.append(step)
        self.publish(index, name, "running")
        start = perf_counter()
        try:
            result = action()
            step.update(status="成功", evidence=summary(result))
            if isinstance(result, dict) and result.get("订单号"):
                step["order_number"] = result["订单号"]
            return result
        except Exception:
            step.update(status="失败", evidence="工具执行失败")
            raise
        finally:
            step["elapsed_ms"] = round((perf_counter() - start) * 1000)
            self.publish(index, name, "done" if step.get("status") == "成功" else "failed")

    # 合并不同检索的耗时、来源和状态，并记录一条知识库追踪事件。
    def record_knowledge(self, agent: str, tool: str, elapsed_ms: int,
                         status: str, sources: list[KnowledgeSource]) -> None:
        with self.lock:
            self.sources.update({source.chunk_id: source for source in sources})
            self.knowledge_elapsed_ms += elapsed_ms
            if self.knowledge_status == "not_run" or status == "matched" or (
                self.knowledge_status == "no_match" and status == "unavailable"
            ):
                self.knowledge_status = status
            index = len(self.steps)
            self.steps.append({
                "agent": agent, "tool": tool, "elapsed_ms": elapsed_ms,
                "status": "失败" if status == "unavailable" else "成功",
                "evidence": "知识库暂不可用" if status == "unavailable" else f"命中 {len(sources)} 个片段",
            })
        self.publish(index, tool, "failed" if status == "unavailable" else "done")

    def mark_answer_ready(self, *, agent: str = "主 Agent", evidence: str = "已生成给买家的答复。") -> None:
        """主图已有最终答案时记录完成事件，答复正文不进入后台轨迹。"""
        with self.lock:
            index = len(self.steps)
            self.steps.append({
                "agent": agent,
                "tool": "answer_ready",
                "status": "成功",
                "evidence": evidence,
            })
        self.publish(index, "answer_ready", "done")

    def persist(self, sessions: sessionmaker, status: str, handoff: InvestigationHandoff | None = None,
                *, result: SupportInvestigationResult | None = None,
                before_result: Callable[[Session], None] | None = None):
        """保存运行轨迹，并在同一事务中写入本次调查可复用的原始证据。"""
        with sessions() as db:
            if before_result is not None:
                # 与转派争用同一写锁，确保结果落库前仍有权处理工单。
                db.execute(text("BEGIN IMMEDIATE"))
                before_result(db)
            save_run(db, InvestigationRun(
                number=self.number, started_at=self.started_at, order_number=self.order_number,
                status=status, elapsed_ms=round((perf_counter() - self.started) * 1000),
                steps=self.steps,
            ), handoff, AssistantRunContext(
                number=self.number, prompt_key=self.prompt_key, prompt_version=self.prompt_version,
                agent_prompts=self.agent_prompts, ticket_id=self.ticket_id, knowledge_status=self.knowledge_status,
                knowledge_elapsed_ms=self.knowledge_elapsed_ms,
                sources=[source.model_dump() for source in self.sources.values()],
            ), result=result)
