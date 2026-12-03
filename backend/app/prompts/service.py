import hashlib
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth.models import Account
from .models import PromptTemplate, PromptVersion
from .schemas import ActivationRequest, DraftResult


def list_templates(db: Session) -> list[PromptTemplate]:
    return list(db.scalars(select(PromptTemplate).order_by(PromptTemplate.key)))


def get_template(db: Session, key: str) -> PromptTemplate:
    template = db.get(PromptTemplate, key)
    if template is None:
        raise HTTPException(404, "Prompt 场景不存在")
    return template


def list_versions(db: Session, key: str, offset: int, limit: int) -> list[PromptVersion]:
    get_template(db, key)
    statement = (select(PromptVersion).where(PromptVersion.template_key == key)
                 .order_by(PromptVersion.version.desc()).offset(offset).limit(limit))
    return list(db.scalars(statement))


def get_version(db: Session, key: str, version: int) -> PromptVersion:
    item = db.scalar(select(PromptVersion).where(
        PromptVersion.template_key == key, PromptVersion.version == version,
    ))
    if item is None:
        raise HTTPException(404, "该场景的 Prompt 版本不存在")
    return item


def active_prompt(db: Session, key: str) -> PromptVersion:
    item = db.scalar(
        select(PromptVersion)
        .join(PromptTemplate, (PromptTemplate.key == PromptVersion.template_key)
              & (PromptTemplate.active_version == PromptVersion.version))
        .where(PromptTemplate.key == key, PromptVersion.published_at.is_not(None))
    )
    if item is None:
        raise HTTPException(503, "当前助手没有可用的已发布 Prompt")
    return item


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_draft(db: Session, user: Account, key: str, content: str) -> DraftResult:
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    if any(ord(char) < 32 and char not in "\n\t" for char in normalized):
        raise HTTPException(422, "Prompt 包含无效的文本字符")
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    db.execute(text("BEGIN IMMEDIATE"))
    get_template(db, key)
    duplicate = db.scalar(select(PromptVersion).where(
        PromptVersion.template_key == key, PromptVersion.content_sha256 == digest,
    ))
    if duplicate is not None:
        return DraftResult(version=duplicate, reused=True)
    latest = db.scalar(select(func.max(PromptVersion.version)).where(PromptVersion.template_key == key))
    item = PromptVersion(
        template_key=key, version=(latest or 0) + 1,
        content=normalized, content_sha256=digest, created_at=_now(), created_by=user.id,
    )
    db.add(item)
    db.commit()
    return DraftResult(version=item, reused=False)


def activate_version(db: Session, user: Account, key: str, data: ActivationRequest) -> PromptTemplate:
    db.execute(text("BEGIN IMMEDIATE"))
    template = get_template(db, key)
    item = get_version(db, key, data.version)
    if template.active_version == item.version:
        return template
    if template.active_version != data.expected_active_version:
        raise HTTPException(409, "生效版本已变化，请刷新后再发布")

    timestamp = _now()
    template.active_version = item.version
    template.activated_at = timestamp
    template.activated_by = user.id
    if item.published_at is None:
        item.published_at = timestamp
        item.published_by = user.id
    db.commit()
    return template
