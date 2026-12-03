from sqlalchemy import ForeignKey, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.database import Base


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
