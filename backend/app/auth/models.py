from sqlalchemy import ForeignKey, true, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Account(Base):
    """本地登录账号；角色由服务端保存。"""

    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    role: Mapped[str]
    password_hash: Mapped[str]
    enabled: Mapped[bool] = mapped_column(server_default=true())
    must_change_password: Mapped[bool] = mapped_column(server_default=false())


class AccountAudit(Base):
    """保存账号安全操作及可信执行来源，不保存凭证。"""

    __tablename__ = "account_audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    target_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    action: Mapped[str]
    occurred_at: Mapped[str]


class LoginSession(Base):
    """保存随机登录凭证的摘要，支持立即注销。"""

    __tablename__ = "login_sessions"
    digest: Mapped[str] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    expires_at: Mapped[int]
