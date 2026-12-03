from datetime import datetime, timezone
from threading import Lock
from time import perf_counter
from uuid import uuid4

from sqlalchemy.orm import sessionmaker

from app.knowledge.schemas import KnowledgeSource
from .models import AssistantRunContext, InvestigationHandoff, InvestigationRun
from .repository import save_run


class RunTrace:
    """记录工具耗时与证据摘要，不保存密钥或买家聊天正文。"""

    def __init__(self, order_number: str | None, *, prompt_key: str, prompt_version: int,
                 ticket_id: int | None = None):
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

    def run(self, agent, name, action, summary):
        """执行一个工具，依调用顺序保留结果和耗时。"""
        step = {"agent": agent, "tool": name}
        with self.lock:
            self.steps.append(step)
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

    def record_knowledge(self, agent: str, tool: str, elapsed_ms: int,
                         status: str, sources: list[KnowledgeSource]) -> None:
        with self.lock:
            self.sources.update({source.chunk_id: source for source in sources})
            self.knowledge_elapsed_ms += elapsed_ms
            if self.knowledge_status == "not_run" or status == "matched" or (
                self.knowledge_status == "no_match" and status == "unavailable"
            ):
                self.knowledge_status = status
            self.steps.append({
                "agent": agent, "tool": tool, "elapsed_ms": elapsed_ms,
                "status": "失败" if status == "unavailable" else "成功",
                "evidence": "知识库暂不可用" if status == "unavailable" else f"命中 {len(sources)} 个片段",
            })

    def mark_answer_ready(self, *, agent: str = "主 Agent", evidence: str = "已生成给买家的答复。") -> None:
        """主图已有最终答案时记录完成事件，答复正文不进入后台轨迹。"""
        self.steps.append({
            "agent": agent,
            "tool": "answer_ready",
            "status": "成功",
            "evidence": evidence,
        })

    def persist(self, sessions: sessionmaker, status: str, handoff: InvestigationHandoff | None = None):
        """问答结束后持久保存成功或失败的追踪结果。"""
        with sessions() as db:
            save_run(db, InvestigationRun(
                number=self.number, started_at=self.started_at, order_number=self.order_number,
                status=status, elapsed_ms=round((perf_counter() - self.started) * 1000),
                steps=self.steps,
            ), handoff, AssistantRunContext(
                number=self.number, prompt_key=self.prompt_key, prompt_version=self.prompt_version,
                ticket_id=self.ticket_id, knowledge_status=self.knowledge_status,
                knowledge_elapsed_ms=self.knowledge_elapsed_ms,
                sources=[source.model_dump() for source in self.sources.values()],
            ))
