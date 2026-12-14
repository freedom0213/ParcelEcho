from datetime import datetime
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.orders.models import Order
from app.tickets.models import Ticket, TicketForm, TicketParcel
from .models import Parcel, ParcelEvidence
from .parcels import EXCEPTION_SCANS, IN_TRANSIT_SCANS, PARCEL_FACTS, SCAN_GAP_HOURS, parcel_evidence, tracking_for_parcel
from .schemas import EventView
from .signature import SignatureEvidence


class ParcelChoice(BaseModel):
    """供买家识别和选择本人订单里的目标包裹。"""

    id: int
    tracking_number: str
    carrier: str
    status: str


class ParcelQuery(BaseModel):
    """校验客服包裹列表的筛选与分页条件。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    q: str = Field(default="", max_length=100)
    carrier: str = Field(default="", max_length=60)
    status: str | None = Field(default=None, max_length=40)
    updated_from: datetime | None = None
    updated_to: datetime | None = None
    exception: Literal["carrier", "stalled", "conflict", "proof", "dispute"] | None = None
    has_ticket: bool | None = None
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def validate_dates(self) -> "ParcelQuery":
        """校验带时区的时间范围，避免不同时间标准混用。"""
        if any(value and value.utcoffset() is None for value in (self.updated_from, self.updated_to)):
            raise ValueError("更新时间必须包含时区。")
        if self.updated_from and self.updated_to and self.updated_from > self.updated_to:
            raise ValueError("更新时间起点必须早于或等于终点。")
        return self


class SupportParcelRow(ParcelChoice):
    """客服包裹列表和详情共用的物流状态与异常口径。"""

    order_number: str
    buyer_label: str
    last_scan_at: str | None
    last_location: str | None
    ticket_count: int
    alerts: list[str]


class SupportParcelPage(BaseModel):
    """返回与组合筛选一致的分页结果。"""

    items: list[SupportParcelRow]
    total: int
    page: int
    page_size: int


class ParcelMaterial(BaseModel):
    """在对应扫描上下文中呈现包裹的原始材料。"""

    id: str
    kind: str
    location: str
    summary: str
    scan_sequence: int
    scan_at: str
    source: str


class ParcelTicket(BaseModel):
    """仅供客服查看的关联工单摘要。"""

    id: int
    title: str
    status: str


class SupportParcelDetail(SupportParcelRow):
    """当前包裹的时间线、凭证和工单关联。"""

    events: list[EventView]
    evidence: list[ParcelMaterial]
    tickets: list[ParcelTicket]


ALERT_LABELS = {
    "carrier": "承运方标记异常", "stalled": "疑似停滞", "conflict": "状态与扫描不一致",
    "proof": "签收凭证待核对", "dispute": "有未结束争议",
}


def _linked_tickets(facts):
    """同时校验包裹编号和订单归属，防止错误关联混入结果。"""
    return (select(Ticket.id).join(TicketParcel, TicketParcel.ticket_id == Ticket.id)
            .where(TicketParcel.parcel_id == facts.id, Ticket.order_number == facts.order_number))


def _support_parcel_facts():
    """按真实扫描、材料和未结束工单计算可筛选的异常标记。"""
    facts = PARCEL_FACTS.c
    tickets = _linked_tickets(facts)
    ticket_count = tickets.with_only_columns(func.count(), maintain_column_froms=True).correlate(PARCEL_FACTS)
    dispute = (tickets.outerjoin(TicketForm, TicketForm.ticket_id == Ticket.id)
               .where(Ticket.status.not_in(("已解决", "已关闭")), or_(
                   TicketForm.issue_type.is_(None), TicketForm.issue_type.in_(("签收核实", "物流异常", "包裹破损")),
               )).correlate(PARCEL_FACTS).exists())
    latest_sequence = PARCEL_FACTS.c.last_sequence
    expected_kind = case((facts.last_scan_status == "驿站代收", "station_intake"),
                         (facts.last_source == "驿站取件记录", "pickup"), else_="delivery_proof")
    legacy_proof = select(SignatureEvidence.evidence_id).where(
        SignatureEvidence.order_number == facts.order_number, SignatureEvidence.scan_sequence == latest_sequence,
        SignatureEvidence.kind == expected_kind,
    ).correlate(PARCEL_FACTS).exists()
    parcel_proof = select(ParcelEvidence.evidence_id).where(
        ParcelEvidence.parcel_id == facts.id, ParcelEvidence.scan_sequence == latest_sequence,
        ParcelEvidence.kind == expected_kind,
    ).correlate(PARCEL_FACTS).exists()
    snapshot_stage = case((facts.snapshot_status == "驿站代收", "待取件"), else_=facts.snapshot_status)
    return (select(
        PARCEL_FACTS, func.substr(func.trim(Account.display_name), 1, 1).concat("**").label("buyer_label"),
        ticket_count.scalar_subquery().label("ticket_count"),
        facts.status.in_(EXCEPTION_SCANS).label("carrier_alert"),
        func.coalesce(and_(facts.last_scan_status.in_(IN_TRANSIT_SCANS),
                           func.datetime(facts.last_scan_at) <= func.datetime("now", f"-{SCAN_GAP_HOURS} hours")), False)
        .label("stalled_alert"),
        and_(facts.last_scan_status.is_not(None), snapshot_stage != facts.status).label("conflict_alert"),
        func.coalesce(and_(facts.last_scan_status.in_(("已签收", "驿站代收")),
                           ~case((facts.legacy, legacy_proof), else_=parcel_proof)), False).label("proof_alert"),
        dispute.label("dispute_alert"),
    ).join(Order, Order.number == facts.order_number).join(Account, Account.id == Order.buyer_id)).subquery()


SUPPORT_PARCELS = _support_parcel_facts()


def _row(values) -> SupportParcelRow:
    """按各判定类型附上适合客服阅览的异常提示。"""
    return SupportParcelRow.model_validate({
        **values, "alerts": [label for key, label in ALERT_LABELS.items() if values[f"{key}_alert"]],
    })


def buyer_order_parcels(db: Session, authorized_order: Order) -> list[ParcelChoice]:
    """只返回已验证归属的订单的包裹选择项。"""
    facts = PARCEL_FACTS.c
    rows = db.execute(select(PARCEL_FACTS).where(facts.order_number == authorized_order.number)
                      .order_by(facts.id)).mappings()
    return [ParcelChoice.model_validate(row) for row in rows]


def list_support_parcels(db: Session, filters: ParcelQuery) -> SupportParcelPage:
    """在客服授权的单平台范围内进行包裹查询和分页。"""
    facts = SUPPORT_PARCELS.c
    query = select(SUPPORT_PARCELS)
    if filters.q:
        query = query.where(or_(facts.order_number.icontains(filters.q, autoescape=True),
                                facts.tracking_number.icontains(filters.q, autoescape=True)))
    if filters.carrier:
        query = query.where(facts.carrier.icontains(filters.carrier, autoescape=True))
    if filters.status:
        query = query.where(facts.status == filters.status)
    if filters.updated_from:
        query = query.where(func.datetime(facts.last_scan_at) >= func.datetime(filters.updated_from.isoformat()))
    if filters.updated_to:
        query = query.where(func.datetime(facts.last_scan_at) <= func.datetime(filters.updated_to.isoformat()))
    if filters.exception:
        query = query.where(facts[f"{filters.exception}_alert"])
    if filters.has_ticket is not None:
        query = query.where((facts.ticket_count > 0) == filters.has_ticket)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = min(filters.page, max(1, (total + filters.page_size - 1) // filters.page_size))
    rows = db.execute(query.order_by(facts.last_scan_at.desc(), facts.id.desc())
                      .limit(filters.page_size).offset((page - 1) * filters.page_size)).mappings()
    return SupportParcelPage(items=[_row(row) for row in rows], total=total, page=page, page_size=filters.page_size)


def support_parcel_detail(db: Session, parcel_id: int) -> SupportParcelDetail:
    """读取该包裹的详情，并只显示已发生扫描所对应的凭证。"""
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "包裹不存在或不可见。")
    row = db.execute(select(SUPPORT_PARCELS).where(SUPPORT_PARCELS.c.id == parcel.id)).mappings().one()
    tracking = tracking_for_parcel(db, parcel)
    scans = {event.sequence: event for event in tracking.events}
    materials = [ParcelMaterial(
        id=item.evidence_id, kind=item.kind, location=item.location, summary=item.summary,
        scan_sequence=item.scan_sequence, scan_at=scans[item.scan_sequence].occurred_at,
        source=scans[item.scan_sequence].source,
    ) for item in parcel_evidence(db, parcel) if item.scan_sequence in scans]
    tickets = db.execute(select(Ticket.id, func.coalesce(TicketForm.title, "包裹签收核实").label("title"), Ticket.status)
                         .join(TicketParcel, TicketParcel.ticket_id == Ticket.id)
                         .outerjoin(TicketForm, TicketForm.ticket_id == Ticket.id)
                         .where(TicketParcel.parcel_id == parcel.id, Ticket.order_number == parcel.order_number)
                         .order_by(Ticket.id.desc())).mappings()
    return SupportParcelDetail(
        **_row(row).model_dump(), events=tracking.events, evidence=materials,
        tickets=[ParcelTicket.model_validate(ticket) for ticket in tickets],
    )
