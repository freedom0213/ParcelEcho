from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .models import AssistantRunContext, InvestigationHandoff, InvestigationRun


def save_run(db: Session, run: InvestigationRun, handoff: InvestigationHandoff | None = None,
             context: AssistantRunContext | None = None) -> None:
    """将一次调查的完整操作记录作为一笔事务写入。"""
    db.add(run)
    if handoff is not None or context is not None:
        db.flush()
    if handoff is not None:
        db.add(handoff)
    if context is not None:
        db.add(context)
    db.commit()


def owned_handoff(db: Session, number: str, buyer_id: int) -> InvestigationHandoff | None:
    """读取这位买家可以确认提交的人工核实材料。"""
    return db.scalar(select(InvestigationHandoff).where(
        InvestigationHandoff.number == number, InvestigationHandoff.buyer_id == buyer_id,
    ))


def recent_runs(db: Session, number: str | None) -> list[tuple[InvestigationRun, AssistantRunContext | None]]:
    """按调查编号精确查找，或按已授权读取的订单号筛选。"""
    query = select(InvestigationRun, AssistantRunContext).outerjoin(AssistantRunContext)
    if number:
        number = number.strip()
        if number.upper().startswith("PE-"):
            order_number = number.upper()
            step = func.json_each(InvestigationRun.steps).table_valued("value")
            used_order = select(1).select_from(step).where(
                func.json_extract(step.c.value, "$.order_number") == order_number
            ).correlate(InvestigationRun).exists()
            query = query.where(or_(InvestigationRun.order_number == order_number, used_order))
        else:
            query = query.where(InvestigationRun.number == number.lower())
    query = query.order_by(InvestigationRun.started_at.desc(), InvestigationRun.number.desc()).limit(30)
    return [(run, context) for run, context in db.execute(query)]
