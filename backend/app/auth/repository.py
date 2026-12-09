from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import Account, LoginSession


def find_account(db: Session, username: str) -> Account | None:
    """按唯一账号名读取登录资料。"""
    return db.scalar(select(Account).where(Account.username == username))


def session_account(db: Session, digest: str, now: int) -> Account | None:
    """仅返回持有有效会话的账号。"""
    return db.scalar(select(Account).join(LoginSession).where(
        LoginSession.digest == digest, LoginSession.expires_at > now, Account.enabled.is_(True)
    ))


def remove_session(db: Session, digest: str) -> None:
    """撤销指定登录凭证。"""
    db.execute(delete(LoginSession).where(LoginSession.digest == digest))


def revoke_account_sessions(db: Session, account_id: int) -> None:
    """撤销这个账号的全部现有会话，由调用方提交事务。"""
    db.execute(delete(LoginSession).where(LoginSession.account_id == account_id))


def save_session(db: Session, session: LoginSession, now: int) -> None:
    """在登录事务中清理过期会话并保存新会话。"""
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    db.add(session)
