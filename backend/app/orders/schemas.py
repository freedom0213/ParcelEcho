from pydantic import BaseModel, ConfigDict


class OrderSummary(BaseModel):
    """列表所需字段；内部买家主键不对外公开。"""

    model_config = ConfigDict(from_attributes=True)
    number: str
    product: str
    status: str
    ordered_on: str
    total_cents: int


class OrderDetail(OrderSummary):
    """买家查看自己订单时可读取的商品和配送资料。"""

    specification: str
    quantity: int
    carrier: str
    tracking_number: str
