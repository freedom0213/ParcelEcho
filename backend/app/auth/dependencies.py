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


SessionAccount = Annotated[Account, Depends(authenticated)]


def active_account(user: SessionAccount) -> Account:
    """限制首次改密未完成的会话只能调用身份、改密和退出。"""
    if user.must_change_password:
        raise HTTPException(403, {"code": "password_change_required", "message": "请先修改临时密码"})
    return user


CurrentAccount = Annotated[Account, Depends(active_account)]


def support_account(user: CurrentAccount) -> Account:
    """向后台工单等业务路由提供普通客服或管理员身份。"""
    require_role(user, "support")
    return user


SupportAccount = Annotated[Account, Depends(support_account)]


def admin_account(user: CurrentAccount) -> Account:
    """单独校验管理权限，避免普通客服直接调用管理接口。"""
    require_role(user, "admin")
    return user


AdminAccount = Annotated[Account, Depends(admin_account)]
