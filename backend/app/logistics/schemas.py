from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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


class DemoDelivery(BaseModel):
    origin: str
    destination: str
    origin_coordinates: tuple[float, float]
    destination_coordinates: tuple[float, float]
    destination_is_approximate: bool = True


class PlannedNode(BaseModel):
    location: str
    coordinates: tuple[float, float]


class TrackingView(BaseModel):
    """按最新事件优先返回整张运单视图。"""

    order: OrderDetail
    events: list[EventView]
    delivery: DemoDelivery | None = None
    delivery_mode: Literal["station", "door", "unknown"] = "unknown"
    remaining_nodes: list[PlannedNode] = Field(default_factory=list)
