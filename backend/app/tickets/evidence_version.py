"""为客服草稿生成与当前工单和物流证据关联的版本。"""

import json
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.logistics.repository import list_events
from app.logistics.signature import SignatureEvidence
from app.orders.models import Order
from .models import Ticket, TicketEvent


def evidence_version(db: Session, ticket: Ticket, events: list[TicketEvent]) -> str:
    """对工单进展、核实事项状态、物流扫描和签收凭证生成稳定摘要。"""
    order = db.get(Order, ticket.order_number)
    scans = list_events(db, ticket.order_number)
    evidence = SignatureEvidence
    documents = db.execute(select(evidence.scan_sequence, evidence.kind, evidence.evidence_id,
                                  evidence.location, evidence.summary)
                           .where(evidence.order_number == ticket.order_number)
                           .order_by(evidence.scan_sequence, evidence.kind))
    snapshot = (
        ticket.id, ticket.order_number, ticket.status, events[-1].id if events else None,
        (order.tracking_number, order.status) if order else None,
        [(scan.sequence, scan.occurred_at, scan.status, scan.location, scan.source, scan.description) for scan in scans],
        [tuple(row) for row in documents],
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
