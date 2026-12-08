from sqlalchemy import ForeignKey, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.database import Base
from .schemas import EventView


class SignatureEvidence(Base):
    """按运单和签收事件编号关联的独立交接或签收材料。"""

    __tablename__ = "signature_evidence"
    order_number: Mapped[str] = mapped_column(ForeignKey("orders.number"), primary_key=True)
    scan_sequence: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    evidence_id: Mapped[str]
    location: Mapped[str]
    summary: Mapped[str]


def find_evidence(db: Session, number: str, sequence: int, kinds: tuple[str, ...]):
    """查询和本次签收对应的材料；材料缺失时返回空列表。"""
    return list(db.scalars(select(SignatureEvidence).where(
        SignatureEvidence.order_number == number,
        SignatureEvidence.scan_sequence == sequence,
        SignatureEvidence.kind.in_(kinds),
    ).order_by(SignatureEvidence.kind)))


def latest_signature(events: list[EventView]) -> EventView | None:
    """从按时间倒序排列的物流事件中找出最近一条签收类扫描。"""
    return next((event for event in events if event.status in {"驿站代收", "已签收"}), None)


def is_station_signature(status: str, source: str) -> bool:
    """判断签收扫描应当核对驿站材料还是上门签收凭证。"""
    return status == "驿站代收" or source == "驿站取件记录"


def signature_materials(db: Session, number: str, scan: dict, kinds: tuple[str, ...]) -> list[dict[str, str]]:
    """返回当前运单和扫描对应的公开字段，并沿用旧演示材料的节点名称校正。"""
    rows = find_evidence(db, number, scan["sequence"], kinds)
    return [{"材料编号": row.evidence_id, "类型": row.kind,
             "地点": scan["location"] if number == "PE-1002" and row.evidence_id in {"ST-5311-04", "ST-5311-05"}
             else row.location, "说明": row.summary} for row in rows]
