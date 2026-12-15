# 负责落库调查轨迹，并查询人工核实材料和后台调查记录。

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .models import AssistantRunContext, InvestigationHandoff, InvestigationRun, SupportInvestigationResult


def save_run(db: Session, run: InvestigationRun, handoff: InvestigationHandoff | None = None,
             context: AssistantRunContext | None = None, result: SupportInvestigationResult | None = None) -> None:
    """在同一事务中保存调查轨迹、工单关联及可复用的核对结果。"""
    db.add(run)
    if handoff is not None or context is not None:
        db.flush()
    if handoff is not None:
        db.add(handoff)
    if context is not None:
        db.add(context)
    if result is not None:
        db.flush()
        db.add(result)
    db.commit()


def completed_support_investigation(db: Session, ticket_id: int, number: str | None = None):
    """按工单读取已完成且保存了原始证据的指定调查或最近调查。"""
    query = (select(SupportInvestigationResult, InvestigationRun, AssistantRunContext)
             .join(AssistantRunContext, AssistantRunContext.number == SupportInvestigationResult.number)
             .join(InvestigationRun, InvestigationRun.number == SupportInvestigationResult.number)
             .where(AssistantRunContext.ticket_id == ticket_id, InvestigationRun.status == "完成"))
    if number is not None:
        query = query.where(SupportInvestigationResult.number == number)
    return db.execute(query.order_by(InvestigationRun.started_at.desc(), InvestigationRun.number.desc()).limit(1)).first()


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
