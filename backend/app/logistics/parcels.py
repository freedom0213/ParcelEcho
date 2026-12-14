from collections.abc import Sequence

from fastapi import HTTPException
from sqlalchemy import and_, case, func, select, union_all
from sqlalchemy.orm import Session

from app.orders.models import Order
from app.orders.schemas import OrderDetail
from .models import Parcel, ParcelEvidence, ParcelScan, TrackingEvent
from .scenarios import shipment_stage
from .schemas import EventView, TrackingView
from .service import tracking_for_order
from .signature import SignatureEvidence, signature_materials

EXCEPTION_SCANS = ("异常", "运输异常", "派送异常", "退回中", "已退回")
IN_TRANSIT_SCANS = ("已揽收", "运输中", "派送中")
SCAN_GAP_HOURS = 48


def _parcel_facts():
    """合并明确关联的旧运单与独立包裹扫描，按各自最新节点投影。"""
    scan_columns = ("sequence", "occurred_at", "status", "location", "source")
    scans = union_all(
        select(Parcel.id.label("parcel_id"), *(getattr(TrackingEvent, key) for key in scan_columns))
        .join(TrackingEvent, TrackingEvent.order_number == Parcel.order_number).where(Parcel.legacy),
        select(ParcelScan.parcel_id, *(getattr(ParcelScan, key) for key in scan_columns))
        .join(Parcel, Parcel.id == ParcelScan.parcel_id).where(~Parcel.legacy),
    ).subquery()
    latest = select(scans, func.row_number().over(
        partition_by=scans.c.parcel_id, order_by=(scans.c.occurred_at.desc(), scans.c.sequence.desc()),
    ).label("rank")).subquery()
    snapshot = case((Parcel.legacy, Order.status), else_=Parcel.status)
    stage = func.coalesce(latest.c.status, snapshot)
    status = case((stage == "驿站代收", "待取件"), else_=stage)
    return (select(
        Parcel.id, Parcel.order_number, Parcel.tracking_number, Parcel.carrier, Parcel.legacy,
        status.label("status"), snapshot.label("snapshot_status"),
        latest.c.sequence.label("last_sequence"), latest.c.status.label("last_scan_status"),
        latest.c.occurred_at.label("last_scan_at"),
        latest.c.location.label("last_location"), latest.c.source.label("last_source"),
    ).join(Order, Order.number == Parcel.order_number)
        .outerjoin(latest, and_(latest.c.parcel_id == Parcel.id, latest.c.rank == 1))).subquery()


PARCEL_FACTS = _parcel_facts()


def select_order_parcel(db: Session, order_number: str, parcel_id: int | None = None) -> Parcel | None:
    """校验包裹所属订单，只有单包裹订单可以自动选定。"""
    query = select(Parcel).where(Parcel.order_number == order_number)
    if parcel_id is not None:
        parcel = db.scalar(query.where(Parcel.id == parcel_id))
        if parcel is None:
            raise HTTPException(404, "包裹不存在或不属于当前订单。")
        return parcel
    parcels = db.scalars(query.limit(2)).all()
    if len(parcels) > 1:
        raise HTTPException(409, {"code": "parcel_required", "message": "该订单有多个包裹，请选择目标运单。"})
    return parcels[0] if parcels else None


def tracking_for_parcel(db: Session, parcel: Parcel) -> TrackingView:
    """仅在目标是迁移的旧运单时读取原有物流，否则按包裹主键读取。"""
    order = db.get_one(Order, parcel.order_number)
    if parcel.legacy:
        tracking = tracking_for_order(db, order)
        tracking.order.tracking_number = parcel.tracking_number
        return tracking
    scans = db.scalars(select(ParcelScan).where(ParcelScan.parcel_id == parcel.id)
                       .order_by(ParcelScan.occurred_at.desc(), ParcelScan.sequence.desc())).all()
    events = [EventView(
        sequence=scan.sequence, occurred_at=scan.occurred_at, status=scan.status, location=scan.location,
        source=scan.source, description=scan.description, map_x=None, map_y=None,
        coordinates=(scan.longitude, scan.latitude) if scan.longitude is not None and scan.latitude is not None else None,
    ) for scan in scans]
    order_view = OrderDetail.model_validate(order)
    order_view.tracking_number = parcel.tracking_number
    order_view.carrier = parcel.carrier
    order_view.status = shipment_stage(events[0].status if events else parcel.status)
    return TrackingView(order=order_view, events=events)


def parcel_evidence(db: Session, parcel: Parcel) -> Sequence[SignatureEvidence | ParcelEvidence]:
    """按包裹读取材料，旧数据只通过迁移后的原运单访问。"""
    model = SignatureEvidence if parcel.legacy else ParcelEvidence
    scope = model.order_number == parcel.order_number if parcel.legacy else model.parcel_id == parcel.id
    return db.scalars(select(model).where(scope).order_by(model.scan_sequence, model.kind)).all()


def parcel_signature_materials(db: Session, parcel: Parcel, scan: dict, kinds: tuple[str, ...]) -> list[dict[str, str]]:
    """按目标包裹、扫描序号和材料类型读取签收证据。"""
    if parcel.legacy:
        return signature_materials(db, parcel.order_number, scan, kinds)
    rows = db.scalars(select(ParcelEvidence).where(
        ParcelEvidence.parcel_id == parcel.id, ParcelEvidence.scan_sequence == scan["sequence"],
        ParcelEvidence.kind.in_(kinds),
    ).order_by(ParcelEvidence.kind))
    return [{"材料编号": row.evidence_id, "类型": row.kind, "地点": row.location, "说明": row.summary} for row in rows]
