from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.auth.dependencies import CurrentAccount, Database
from . import service

router = APIRouter(prefix="/api/support", tags=["管理端"])


class TicketSummary(BaseModel):
    """工单队列中的最小摘要。"""

    model_config = ConfigDict(from_attributes=True)
    id: int
    order_number: str
    status: str


@router.get("/tickets", response_model=list[TicketSummary])
def list_tickets(user: CurrentAccount, db: Database):
    """返回客服可见的工单列表。"""
    return service.list_tickets(db, user)
