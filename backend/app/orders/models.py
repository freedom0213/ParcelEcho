from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Order(Base):
    """模拟订单快照；金额以分保存，运单号用于后续轨迹查询。"""

    __tablename__ = "orders"
    number: Mapped[str] = mapped_column(primary_key=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    product: Mapped[str]
    specification: Mapped[str]
    quantity: Mapped[int]
    total_cents: Mapped[int]
    ordered_on: Mapped[str]
    status: Mapped[str]
    carrier: Mapped[str]
    tracking_number: Mapped[str]
