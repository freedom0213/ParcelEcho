from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import require_role
from . import repository
from .models import Ticket


def list_tickets(db: Session, user: Account) -> list[Ticket]:
    """仅后台账号可读取工单队列。"""
    require_role(user, "support")
    return repository.list_tickets(db)
