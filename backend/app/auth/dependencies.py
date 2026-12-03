import os
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from .models import Account
from .service import COOKIE_NAME, current_account, require_role

Database = Annotated[Session, Depends(get_db)]


def authenticated(request: Request, db: Database) -> Account:
    """供各业务路由注入经过服务端验证的账号。"""
    return current_account(db, request.cookies.get(COOKIE_NAME))


CurrentAccount = Annotated[Account, Depends(authenticated)]


def support_account(user: CurrentAccount) -> Account:
    require_role(user, "support")
    return user


SupportAccount = Annotated[Account, Depends(support_account)]


def can_manage_configuration(user: Account) -> bool:
    managers = {name.strip() for name in os.getenv("KNOWLEDGE_MANAGERS", "").split(",") if name.strip()}
    return user.role == "support" and user.username in managers


def configuration_manager(user: SupportAccount) -> Account:
    if not can_manage_configuration(user):
        raise HTTPException(403, "当前账号没有知识库与 Prompt 管理权限")
    return user


ConfigurationManager = Annotated[Account, Depends(configuration_manager)]
