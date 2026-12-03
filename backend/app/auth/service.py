import hashlib
import hmac
import secrets
import time

from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import repository
from .models import Account, LoginSession

COOKIE_NAME = "parcel_session"
SESSION_SECONDS = 8 * 60 * 60


def hash_password(password: str, salt: str | None = None) -> str:
    """使用独立随机盐和 PBKDF2 派生密码摘要。"""
    salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return f"{salt}:{derived.hex()}"


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(db: Session, username: str, password: str, old_token: str | None,
          *, expected_role: str | None = None) -> tuple[Account, str]:
    """校验密码、轮换当前浏览器凭证，并返回已验证身份。"""
    user = repository.find_account(db, username)
    if user is None or not hmac.compare_digest(
        hash_password(password, user.password_hash.split(":")[0]), user.password_hash
    ):
        raise HTTPException(401, "账号或密码错误")
    if expected_role is not None and user.role != expected_role:
        raise HTTPException(403, "当前账号不适用于此登录入口")
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    if old_token:
        repository.remove_session(db, _digest(old_token))
    repository.save_session(db, LoginSession(
        digest=_digest(token), account_id=user.id, expires_at=now + SESSION_SECONDS
    ), now)
    db.commit()
    return user, token


def current_account(db: Session, token: str | None) -> Account:
    """从 Cookie 对应的服务器会话识别当前身份。"""
    user = repository.session_account(db, _digest(token), int(time.time())) if token else None
    if user is None:
        raise HTTPException(401, "请先登录")
    return user


def require_role(account: Account, role: str) -> None:
    """后端独立校验角色，防止手输地址跨端访问。"""
    if account.role != role:
        raise HTTPException(403, "当前账号没有访问权限")


def logout(db: Session, token: str | None) -> None:
    """重复退出也能安全完成。"""
    if token:
        repository.remove_session(db, _digest(token))
        db.commit()
