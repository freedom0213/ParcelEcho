from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import Account
from app.logistics.schemas import TrackingView
from app.logistics.service import tracking_for_order
from app.orders.models import Order
from app.tickets.schemas import SupportTicket
from app.tickets.service import support_detail
from .investigation import investigate
from .schemas import TicketEvidenceReview
from .trace import RunTrace

SCAN_GAP_HOURS = 48
EXCEPTION_SCANS = {"异常", "运输异常", "派送异常", "退回中", "已退回"}
IN_TRANSIT_SCANS = {"已揽收", "运输中", "派送中"}


def _tracking_for_ticket(db: Session, number: str) -> TrackingView:
    order = db.get(Order, number)
    if order is None:
        raise HTTPException(404, "工单关联订单不存在")
    return tracking_for_order(db, order)


def _scan_gap(occurred_at: str) -> int | None:
    try:
        scanned_at = datetime.fromisoformat(occurred_at)
    except ValueError:
        return None
    if scanned_at.tzinfo is None:
        return None
    gap = datetime.now(timezone.utc) - scanned_at
    return gap // timedelta(hours=1) if gap >= timedelta() else None


def _review_tracking(sessions: sessionmaker, ticket: SupportTicket, trace: RunTrace | None = None) -> TicketEvidenceReview:
    def read_tracking():
        with sessions() as db:
            return _tracking_for_ticket(db, ticket.order_number)

    tracking = (trace.run("工单助手", "query_tracking", read_tracking,
                          lambda view: f"{view.order.number} · {view.order.status}") if trace else read_tracking())
    latest = next(iter(tracking.events), None)
    previous = tracking.events[1] if len(tracking.events) > 1 else None
    gap = _scan_gap(latest.occurred_at) if latest else None
    if latest is None:
        pending = "当前运单暂无物流扫描，无法判断运输进度。"
        recommendation = "先向承运方核对运单是否已揽收，再同步进展。"
    elif latest.status in EXCEPTION_SCANS:
        pending = f"最近一次扫描标记为「{latest.status}」，后续处置情况仍待核实。"
        recommendation = "按最近的异常节点向承运方核实原因和处置进度，再同步买家。"
    elif latest.status in IN_TRANSIT_SCANS and gap is not None and gap >= SCAN_GAP_HOURS:
        pending = f"运输中的运单已至少 {SCAN_GAP_HOURS} 小时没有新扫描，当前进度待核实。"
        recommendation = "向承运方核实上一节点之后的交接情况，再同步进展。"
    elif latest.status in IN_TRANSIT_SCANS:
        pending = "最近扫描显示包裹仍在运输流程中，下一节点尚无记录。"
        recommendation = "同步最近扫描的时间和地点，继续关注后续更新。"
    else:
        pending = "当前进展以最近扫描为依据，若与买家描述不一致，仍需核实。"
        recommendation = "先同步最近扫描的状态，再按买家反馈核实是否需要继续处理。"

    return TicketEvidenceReview(
        tracking_number=tracking.order.tracking_number, latest_scan=latest, previous_scan=previous,
        scan_gap_hours=gap, signature=None, evidence=[], station_report=None, pending=pending,
        recommendation=recommendation, next_step="progress", latest_event_id=ticket.events[-1].id if ticket.events else None,
    )


def _read_signature(sessions: sessionmaker, ticket: SupportTicket, trace: RunTrace | None = None) -> dict:
    if ticket.issue_type != "签收核实":
        raise HTTPException(422, "目前仅签收核实和物流异常工单支持物流证据核对")
    return investigate(sessions, ticket.order_number, _tracking_for_ticket, trace=trace)


def read_current_ticket_evidence(sessions: sessionmaker, ticket: SupportTicket, trace: RunTrace) -> dict:
    if ticket.issue_type != "物流异常":
        return _read_signature(sessions, ticket, trace)
    review = _review_tracking(sessions, ticket, trace)
    return {
        "运单号": review.tracking_number,
        "最新物流": review.latest_scan.model_dump() if review.latest_scan else None,
        "上一次物流": review.previous_scan.model_dump() if review.previous_scan else None,
        "距最近扫描小时数": review.scan_gap_hours,
        "待核实": review.pending,
        "核对建议": review.recommendation,
    }


def review_ticket_evidence(sessions: sessionmaker, user: Account, ticket_id: int) -> TicketEvidenceReview:
    with sessions() as db:
        ticket = support_detail(db, user, ticket_id)
    if ticket.issue_type == "物流异常":
        return _review_tracking(sessions, ticket)
    result = _read_signature(sessions, ticket)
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
