import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import repository
from .models import Account, AccountAudit, LoginSession

COOKIE_NAME = "parcel_session"
SESSION_SECONDS = 8 * 60 * 60
STAFF_ROLES = {"support", "admin"}


def hash_password(password: str, salt: str | None = None) -> str:
    """使用独立随机盐和 PBKDF2 派生密码摘要。"""
    salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return f"{salt}:{derived.hex()}"


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_session(db: Session, account_id: int) -> str:
    """生成新会话并将不可复用的凭证摘要写入当前事务。"""
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    repository.save_session(db, LoginSession(
        digest=_digest(token), account_id=account_id, expires_at=now + SESSION_SECONDS
    ), now)
    return token


def _matches_role(account: Account, role: str) -> bool:
    """后台业务由普通客服和管理员共享，管理权限需要精确匹配。"""
    return account.role in STAFF_ROLES if role == "support" else account.role == role


def _audit(db: Session, account: Account, action: str, *, initiated_by_account: bool) -> None:
    """随账号写操作记录执行者；部署初始化没有登录执行者。"""
    db.add(AccountAudit(actor_id=account.id if initiated_by_account else None, target_id=account.id,
                        action=action, occurred_at=datetime.now(timezone.utc).isoformat()))


def validate_new_password(password: str) -> None:
    """检查新设后台凭证的长度及空白输入。"""
    if not 12 <= len(password) <= 256 or not password.strip():
        raise HTTPException(422, "新密码需为 12 至 256 个字符")


def login(db: Session, username: str, password: str, old_token: str | None,
          *, expected_role: str | None = None) -> tuple[Account, str]:
    """校验密码、轮换当前浏览器凭证，并返回已验证身份。"""
    # 与换密串行，避免旧密码通过校验后又创建新会话。
    db.execute(text("BEGIN IMMEDIATE"))
    user = repository.find_account(db, username)
    if user is None or not user.enabled or not hmac.compare_digest(
        hash_password(password, user.password_hash.split(":")[0]), user.password_hash
    ):
        raise HTTPException(401, "账号或密码错误")
    if expected_role is not None and not _matches_role(user, expected_role):
        raise HTTPException(403, "当前账号不适用于此登录入口")
    if old_token:
        repository.remove_session(db, _digest(old_token))
    token = _new_session(db, user.id)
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
    if not _matches_role(account, role):
        raise HTTPException(403, "当前账号没有访问权限")


def change_staff_password(db: Session, token: str | None, old_password: str, new_password: str) -> tuple[Account, str]:
    """重新验证会话及原密码，原子更新密码并替换此账号旧会话。"""
    validate_new_password(new_password)
    if old_password == new_password:
        raise HTTPException(422, "新密码必须与当前密码不同")
    db.execute(text("BEGIN IMMEDIATE"))
    account = current_account(db, token)
    require_role(account, "support")
    if not hmac.compare_digest(hash_password(old_password, account.password_hash.split(":")[0]), account.password_hash):
        raise HTTPException(422, "当前密码不正确")
    account.password_hash = hash_password(new_password)
    account.must_change_password = False
    repository.revoke_account_sessions(db, account.id)
    next_token = _new_session(db, account.id)
    _audit(db, account, "password_changed", initiated_by_account=True)
    db.commit()
    return account, next_token


def initialize_admin(db: Session, username: str, display_name: str, temporary_password: str) -> bool:
    """安全创建首位管理员，重复执行不会修改任何已有账号。"""
    username, display_name = username.strip(), display_name.strip()
    if not 1 <= len(username) <= 100 or not 1 <= len(display_name) <= 100:
        raise HTTPException(422, "账号和姓名需为 1 至 100 个字符")
    validate_new_password(temporary_password)
    db.execute(text("BEGIN IMMEDIATE"))
    existing = repository.find_account(db, username)
    if existing and existing.role != "admin":
        raise HTTPException(409, "该账号已存在，不能提升已有账号")
    if db.scalar(select(Account.id).where(Account.role == "admin").limit(1)) is not None:
        db.commit()
        return False
    account = Account(username=username, display_name=display_name, role="admin",
                      password_hash=hash_password(temporary_password), must_change_password=True)
    db.add(account)
    db.flush()
    _audit(db, account, "admin_initialized", initiated_by_account=False)
    db.commit()
    return True


def logout(db: Session, token: str | None) -> None:
    """重复退出也能安全完成。"""
    if token:
        repository.remove_session(db, _digest(token))
        db.commit()
