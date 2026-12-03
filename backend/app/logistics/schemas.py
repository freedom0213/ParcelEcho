from pydantic import BaseModel, ConfigDict

from app.orders.schemas import OrderDetail


class EventView(BaseModel):
    """事件的时间、来源和可选位置供时间线和地图共同使用。"""

    model_config = ConfigDict(from_attributes=True)
    sequence: int
    occurred_at: str
    status: str
    location: str
    source: str
    description: str
    map_x: int | None
    map_y: int | None
    coordinates: tuple[float, float] | None = None


class TrackingView(BaseModel):
    """按最新事件优先返回整张运单视图。"""

    order: OrderDetail
    events: list[EventView]
