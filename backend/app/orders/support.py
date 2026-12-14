from datetime import date

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.logistics.parcels import EXCEPTION_SCANS, PARCEL_FACTS
from app.tickets.models import Ticket, TicketForm
from .models import Order


class SupportOrderQuery(BaseModel):
    """校验客服订单组合筛选和分页参数。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    q: str = Field(default="", max_length=100)
    buyer: str = Field(default="", max_length=80)
    status: str | None = Field(default=None, max_length=40)
    ordered_from: date | None = None
    ordered_to: date | None = None
    has_exception: bool | None = None
    has_ticket: bool | None = None
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def check_dates(self) -> "SupportOrderQuery":
        """拒绝起止顺序颠倒的下单日期。"""
        if self.ordered_from and self.ordered_to and self.ordered_from > self.ordered_to:
            raise ValueError("开始日期必须早于或等于结束日期。")
        return self


class SupportOrderRow(BaseModel):
    """客服查询允许返回的订单摘要，买家身份在查询时已脱敏。"""

    number: str
    product: str
    buyer_label: str
    ordered_on: str
    status: str
    tracking_number: str | None
    package_count: int
    ticket_count: int
    has_exception: bool


class SupportOrderPage(BaseModel):
    """提供与筛选口径一致的分页及总数。"""

    items: list[SupportOrderRow]
    total: int
    page: int
    page_size: int


class OrderPackageSummary(BaseModel):
    """展示现有运单和最新扫描的最小字段。"""

    id: int
    tracking_number: str
    carrier: str
    status: str
    last_scan_at: str | None


class OrderTicketSummary(BaseModel):
    """为关联工单链接提供编号、标题及公开状态。"""

    id: int
    title: str
    status: str


class SupportOrderDetail(SupportOrderRow):
    """提供订单预览和详情共用的只读业务数据。"""

    specification: str
    quantity: int
    total_cents: int
    packages: list[OrderPackageSummary]
    tickets: list[OrderTicketSummary]


def _order_facts():
    """分别汇总包裹和工单，避免多对多联接放大计数。"""
    parcels = PARCEL_FACTS.c
    summary = (select(
        parcels.order_number, func.count().label("package_count"),
        func.max(parcels.tracking_number).label("tracking_number"),
        func.count(func.distinct(parcels.status)).label("status_count"), func.max(parcels.status).label("status"),
        func.max(case((parcels.status.in_(EXCEPTION_SCANS), 1), else_=0)).label("has_exception"),
    ).group_by(parcels.order_number).subquery()).c
    package_count = func.coalesce(summary.package_count, 0)
    ticket_count = (select(func.count()).select_from(Ticket).where(Ticket.order_number == Order.number)
                    .correlate(Order).scalar_subquery())
    fallback = case((Order.status == "驿站代收", "待取件"), else_=Order.status)
    status = case((summary.status_count > 1, "各包裹状态不同"), else_=func.coalesce(summary.status, fallback))
    buyer_label = func.substr(func.trim(Account.display_name), 1, 1).concat("**")
    # 当前数据库是单平台。后台权限在路由入口校验，字段只从此投影返回。
    return (select(
        Order.number, Order.product, buyer_label.label("buyer_label"), Order.ordered_on,
        status.label("status"), case((package_count == 1, summary.tracking_number)).label("tracking_number"),
        package_count.label("package_count"), ticket_count.label("ticket_count"),
        func.coalesce(summary.has_exception == 1, fallback.in_(EXCEPTION_SCANS)).label("has_exception"),
        Order.specification, Order.quantity, Order.total_cents,
    ).join(Account, Account.id == Order.buyer_id)
        .outerjoin(summary.order_number.table, summary.order_number == Order.number).subquery())


ORDER_FACTS = _order_facts()


def list_support_orders(db: Session, filters: SupportOrderQuery) -> SupportOrderPage:
    """读取授权后台订单，统一组合筛选、总数和稳定分页。"""
    facts = ORDER_FACTS.c
    query = select(ORDER_FACTS)
    if filters.q:
        parcels = PARCEL_FACTS.c
        matching_parcel = select(parcels.id).where(
            parcels.order_number == facts.number, parcels.tracking_number.icontains(filters.q, autoescape=True),
        ).correlate(ORDER_FACTS).exists()
        query = query.where(or_(facts.number.icontains(filters.q, autoescape=True),
                                facts.product.icontains(filters.q, autoescape=True), matching_parcel))
    if filters.buyer:
        query = query.where(facts.buyer_label.icontains(filters.buyer, autoescape=True))
    if filters.status:
        query = query.where(facts.status == filters.status)
    if filters.ordered_from:
        query = query.where(facts.ordered_on >= filters.ordered_from.isoformat())
    if filters.ordered_to:
        query = query.where(facts.ordered_on <= filters.ordered_to.isoformat())
    if filters.has_exception is not None:
        query = query.where(facts.has_exception == filters.has_exception)
    if filters.has_ticket is not None:
        query = query.where((facts.ticket_count > 0) == filters.has_ticket)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = min(filters.page, max(1, (total + filters.page_size - 1) // filters.page_size))
    rows = db.execute(query.order_by(facts.ordered_on.desc(), facts.number.desc())
                      .limit(filters.page_size).offset((page - 1) * filters.page_size)).mappings()
    return SupportOrderPage(items=[SupportOrderRow.model_validate(row) for row in rows],
                            total=total, page=page, page_size=filters.page_size)


def support_order_detail(db: Session, number: str) -> SupportOrderDetail:
    """读取订单及关联摘要，复用列表的脱敏和物流状态口径。"""
    row = db.execute(select(ORDER_FACTS).where(ORDER_FACTS.c.number == number)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "订单不存在或不可见。")
    tickets = db.execute(select(Ticket.id, func.coalesce(TicketForm.title, "包裹签收核实").label("title"), Ticket.status)
                         .outerjoin(TicketForm, TicketForm.ticket_id == Ticket.id)
                         .where(Ticket.order_number == number).order_by(Ticket.id.desc())).mappings()
    packages = db.execute(select(PARCEL_FACTS).where(PARCEL_FACTS.c.order_number == number)
                          .order_by(PARCEL_FACTS.c.id)).mappings()
    return SupportOrderDetail.model_validate({
        **row, "packages": [OrderPackageSummary.model_validate(package) for package in packages],
        "tickets": [OrderTicketSummary.model_validate(ticket) for ticket in tickets],
    })
