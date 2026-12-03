from fastapi import APIRouter

from app.auth.dependencies import CurrentAccount, Database
from .schemas import TrackingView
from .service import tracking_detail

router = APIRouter(prefix="/api/orders", tags=["物流轨迹"])


@router.get("/{number}/tracking", response_model=TrackingView)
def tracking(number: str, user: CurrentAccount, db: Database) -> TrackingView:
    """查询登录买家可见的订单和物流轨迹。"""
    return tracking_detail(db, user, number)
