from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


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
