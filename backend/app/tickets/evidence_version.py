"""为客服草稿生成与当前工单和物流证据关联的版本。"""

import json
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.logistics.parcels import parcel_evidence, tracking_for_parcel
from app.logistics.repository import list_events
from app.orders.models import Order
from . import repository
from .models import Ticket, TicketEvent


def evidence_version(db: Session, ticket: Ticket, events: list[TicketEvent]) -> str:
    """对工单进展、核实事项状态、物流扫描和签收凭证生成稳定摘要。"""
    order = db.get(Order, ticket.order_number)
    parcel = repository.ticket_parcel(db, ticket)
    # 旧运单保留版本计算所用的原始节点名和订单快照。
    scans = (list_events(db, ticket.order_number) if parcel.legacy else tracking_for_parcel(db, parcel).events) if parcel else []
    documents = [(item.scan_sequence, item.kind, item.evidence_id, item.location, item.summary)
                 for item in parcel_evidence(db, parcel)] if parcel else []
    scope = ((parcel.tracking_number, order.status) if parcel.legacy and order
             else (parcel.tracking_number, parcel.status, parcel.id)) if parcel else None
    snapshot = (
        ticket.id, ticket.order_number, ticket.status, events[-1].id if events else None,
        scope,
        [(scan.sequence, scan.occurred_at, scan.status, scan.location, scan.source, scan.description) for scan in scans],
        documents,
    )
    completed = [event.id for event in events if event.kind == "verification_note" and event.outcome == "follow_up_completed"]
    # 没有完成记录的工单保持既有证据版本，避免升级时让无关草稿过期。
    if completed:
        snapshot += (completed,)
    return sha256(json.dumps(snapshot, ensure_ascii=False).encode("utf-8")).hexdigest()


def require_current_evidence(expected: str, current: str) -> None:
    """发现证据版本不同时返回可识别的冲突，供页面保留草稿并提示复核。"""
    if expected != current:
        raise HTTPException(409, {
            "code": "ticket_evidence_changed",
            "message": "工单进展或物流证据已更新，请核对当前依据后重试。",
        })
