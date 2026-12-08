from fastapi import HTTPException
from sqlalchemy.orm import sessionmaker

from app.auth.models import Account
from app.logistics.service import tracking_for_order
from app.orders.models import Order
from app.tickets.schemas import SupportTicket
from app.tickets.service import support_detail
from .investigation import investigate
from .schemas import TicketEvidenceReview
from .trace import RunTrace


def read_ticket_signature(sessions: sessionmaker, ticket: SupportTicket, trace: RunTrace | None = None) -> dict:
    if ticket.issue_type != "签收核实":
        raise HTTPException(422, "目前仅签收核实工单支持物流证据核对")

    def read_tracking(db, number):
        order = db.get(Order, number)
        if order is None:
            raise HTTPException(404, "工单关联订单不存在")
        return tracking_for_order(db, order)

    return investigate(sessions, ticket.order_number, read_tracking, trace=trace)


def review_ticket_evidence(sessions: sessionmaker, user: Account, ticket_id: int) -> TicketEvidenceReview:
    with sessions() as db:
        ticket = support_detail(db, user, ticket_id)
    result = read_ticket_signature(sessions, ticket)
    report = next((event for event in reversed(ticket.events) if event.kind == "station_report"), None)
    published = report is not None and any(event.source_report_id == report.id for event in ticket.events)

    if report and report.outcome == "found" and published and ticket.status == "核实中":
        pending = "驿站上次反馈已用于回复，需要复核包裹目前能否领取。"
        recommendation, action = "先核对新的驿站反馈，再决定是否提供处理结果。", None
    elif report and report.outcome == "found":
        pending = "尚待买家确认是否已领取。"
        recommendation, action = "按驿站反馈告知领取位置，请买家核对领取结果。", "complete"
    elif report and report.outcome == "missing":
        pending = "驿站暂未找到包裹，快递与驿站之间的交接仍待核实。"
        recommendation, action = "继续核对交接情况，请买家补充到访时间和工作人员答复。", "reply"
    elif result.get("驿站待取"):
        pending = "有待取件记录，尚未查到对应的取件登记。"
        recommendation, action = "告知驿站地点，请买家确认是否能领取。", "complete"
    elif not result.get("签收"):
        pending = "尚未查到签收或驿站代收扫描。"
        recommendation, action = "先核对最新物流节点和买家看到的状态。", "reply"
    elif not result.get("凭证") and "station_intake" in result.get("已查凭证类型", []):
        pending = "尚未查到对应的驿站入库或取件凭证。"
        recommendation, action = "核对驿站入库与取件记录，请买家补充到访经过。", "reply"
    else:
        pending = result.get("待核实") or "现有记录无法确认买家本人是否收到。"
        recommendation, action = "结合现有凭证继续核实，请买家补充查询经过。", "reply"

    return TicketEvidenceReview(
        tracking_number=result["运单号"], latest_scan=result["最新物流"], signature=result.get("签收"),
        evidence=result.get("凭证", []), station_report=report, pending=pending, recommendation=recommendation,
        next_step=action, latest_event_id=ticket.events[-1].id if ticket.events else None,
    )
