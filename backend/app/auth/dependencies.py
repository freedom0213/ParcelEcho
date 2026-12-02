from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from .models import Account
from .service import COOKIE_NAME, current_account

Database = Annotated[Session, Depends(get_db)]


def authenticated(request: Request, db: Database) -> Account:
    """供各业务路由注入经过服务端验证的账号。"""
    return current_account(db, request.cookies.get(COOKIE_NAME))


CurrentAccount = Annotated[Account, Depends(authenticated)]
