from sqlalchemy import ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Parcel(Base):
    """订单下的独立运单，只有旧运单可以读取订单级旧物流记录。"""

    __tablename__ = "parcels"
    __table_args__ = (
        UniqueConstraint("order_number", "tracking_number"),
        Index("ix_parcels_legacy_order", "order_number", unique=True, sqlite_where=text("legacy = 1")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(ForeignKey("orders.number"), index=True)
    tracking_number: Mapped[str] = mapped_column(index=True)
    carrier: Mapped[str]
    status: Mapped[str]
    legacy: Mapped[bool] = mapped_column(default=False, server_default=text("0"))


class ParcelScan(Base):
    """保存独立包裹的扫描，序号只在该包裹内唯一。"""

    __tablename__ = "parcel_scans"
    parcel_id: Mapped[int] = mapped_column(ForeignKey("parcels.id"), primary_key=True)
    sequence: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[str]
    status: Mapped[str]
    location: Mapped[str]
    source: Mapped[str]
    description: Mapped[str]
    longitude: Mapped[float | None]
    latitude: Mapped[float | None]


class ParcelEvidence(Base):
    """将凭证绑定到同一包裹的具体扫描，避免跨包裹引用。"""

    __tablename__ = "parcel_evidence"
    __table_args__ = (ForeignKeyConstraint(
        ("parcel_id", "scan_sequence"), ("parcel_scans.parcel_id", "parcel_scans.sequence"),
    ),)
    parcel_id: Mapped[int] = mapped_column(primary_key=True)
    scan_sequence: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    evidence_id: Mapped[str]
    location: Mapped[str]
    summary: Mapped[str]


class TrackingEvent(Base):
    """一条已发生的物流事件；坐标是本地示意图中的位置，可缺省。"""

    __tablename__ = "tracking_events"
    order_number: Mapped[str] = mapped_column(ForeignKey("orders.number"), primary_key=True)
    sequence: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[str]
    status: Mapped[str]
    location: Mapped[str]
    source: Mapped[str]
    description: Mapped[str]
    map_x: Mapped[int | None]
    map_y: Mapped[int | None]


class ShippingNotificationRead(Base):
    __tablename__ = "shipping_notification_reads"

    buyer_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    notification_id: Mapped[str] = mapped_column(primary_key=True)
