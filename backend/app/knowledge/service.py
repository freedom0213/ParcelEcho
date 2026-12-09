import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import BinaryIO

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth.models import Account
from .chunking import CHUNK_MAX_CHARS, CHUNK_OVERLAP_CHARS, Chunk, split_document
from .indexing import version_texts
from .models import KnowledgeChunk, KnowledgeDocument, KnowledgeVersion
from .schemas import Audience, ChunkPage, ChunkView, ImportResult
from .vectors import VectorUnavailable, configured_index

MAX_FILE_BYTES = 1024 * 1024
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ImportedText:
    filename: str
    source_format: str
    content: str
    content_sha256: str
    chunks: list[Chunk]


def read_upload(filename: str | None, file: BinaryIO) -> ImportedText:
    path = PurePosixPath((filename or "").replace("\\", "/"))
    source_format = path.suffix.lower().removeprefix(".")
    if source_format not in {"md", "txt"}:
        raise HTTPException(415, "仅支持 Markdown（.md）和 TXT（.txt）")
    if len(path.name) > 255 or any(ord(char) < 32 for char in path.name):
        raise HTTPException(422, "文件名无效")
    raw = file.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(413, "文件大小不能超过 1 MiB")
    try:
        content = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise HTTPException(422, "文件必须使用 UTF-8 编码") from None
    if not content.strip() or any(ord(char) < 32 and char not in "\n\t" for char in content):
        raise HTTPException(422, "文件为空或包含无效的文本字符")
    chunks = list(split_document(content, source_format))
    if not chunks:
        raise HTTPException(422, "文件没有可切分的正文")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return ImportedText(path.name, source_format, content, digest, chunks)


def list_documents(db: Session, offset: int, limit: int, *, published_only: bool = False) -> list[KnowledgeDocument]:
    """在分页前按调用者范围筛出可见知识文档。"""
    statement = select(KnowledgeDocument)
    if published_only:
        statement = statement.where(KnowledgeDocument.active_version.is_not(None), KnowledgeDocument.archived_at.is_(None))
    return list(db.scalars(statement.order_by(KnowledgeDocument.id.desc()).offset(offset).limit(limit)))


def get_document(db: Session, document_id: int, *, published_only: bool = False) -> KnowledgeDocument:
    """读取文档，并隔离普通客服不可见的未发布或下架内容。"""
    document = db.get(KnowledgeDocument, document_id)
    if document is None or published_only and (document.active_version is None or document.archived_at is not None):
        raise HTTPException(404, "知识库文档不存在")
    return document


def list_versions(db: Session, document_id: int, offset: int, limit: int) -> list[KnowledgeVersion]:
    get_document(db, document_id)
    statement = (select(KnowledgeVersion).where(KnowledgeVersion.document_id == document_id)
                 .order_by(KnowledgeVersion.version.desc()).offset(offset).limit(limit))
    return list(db.scalars(statement))


def get_version(db: Session, document_id: int, version: int) -> KnowledgeVersion:
    item = db.scalar(select(KnowledgeVersion).where(
        KnowledgeVersion.document_id == document_id, KnowledgeVersion.version == version,
    ))
    if item is None:
        raise HTTPException(404, "该文档版本不存在")
    return item


def preview_chunks(db: Session, document_id: int, version: int, offset: int, limit: int) -> ChunkPage:
    item = get_version(db, document_id, version)
    statement = (select(KnowledgeChunk).where(KnowledgeChunk.version_id == item.id)
                 .order_by(KnowledgeChunk.position).offset(offset).limit(limit))
    return ChunkPage(document_id=document_id, version=version, total=item.chunk_count,
                     items=[ChunkView.model_validate(chunk) for chunk in db.scalars(statement)])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_unarchived(document: KnowledgeDocument) -> None:
    if document.archived_at is not None:
        raise HTTPException(409, "文档已下架")


def _find_duplicate(db: Session, document: KnowledgeDocument, upload: ImportedText) -> KnowledgeVersion | None:
    return db.scalar(select(KnowledgeVersion).where(
        KnowledgeVersion.document_id == document.id,
        KnowledgeVersion.source_format == upload.source_format,
        KnowledgeVersion.content_sha256 == upload.content_sha256,
    ))


def _save_version(db: Session, document: KnowledgeDocument, user: Account,
                  upload: ImportedText, version: int) -> ImportResult:
    item = KnowledgeVersion(
        document_id=document.id, version=version, filename=upload.filename, source_format=upload.source_format,
        content_sha256=upload.content_sha256, content=upload.content, chunk_count=len(upload.chunks),
        chunk_max_chars=CHUNK_MAX_CHARS, chunk_overlap_chars=CHUNK_OVERLAP_CHARS,
        created_by=user.id, created_at=_now(),
    )
    db.add(item)
    db.flush()
    db.add_all(KnowledgeChunk(version_id=item.id, position=position, section_path=chunk.section_path, text=chunk.text)
               for position, chunk in enumerate(upload.chunks, start=1))
    db.commit()
    return ImportResult(document=document, version=item, reused=False)


def import_document(db: Session, user: Account, title: str, audience: Audience, upload: ImportedText) -> ImportResult:
    title = title.strip()
    if not title:
        raise HTTPException(422, "请输入文档标题")
    # 写事务覆盖查重、版本分配和写入，文件解析在事务外完成。
    db.execute(text("BEGIN IMMEDIATE"))
    document = db.scalar(select(KnowledgeDocument).where(
        KnowledgeDocument.title == title, KnowledgeDocument.audience == audience,
    ))
    if document is not None:
        _require_unarchived(document)
        duplicate = _find_duplicate(db, document, upload)
        if duplicate is None:
            raise HTTPException(409, "同名文档已存在，请为该文档导入新版")
        return ImportResult(document=document, version=duplicate, reused=True)
    document = KnowledgeDocument(title=title, audience=audience, created_by=user.id, created_at=_now())
    db.add(document)
    db.flush()
    return _save_version(db, document, user, upload, 1)


def import_version(db: Session, user: Account, document_id: int, upload: ImportedText) -> ImportResult:
    db.execute(text("BEGIN IMMEDIATE"))
    document = get_document(db, document_id)
    _require_unarchived(document)
    duplicate = _find_duplicate(db, document, upload)
    if duplicate is not None:
        return ImportResult(document=document, version=duplicate, reused=True)
    latest = db.scalar(select(func.max(KnowledgeVersion.version)).where(KnowledgeVersion.document_id == document_id))
    return _save_version(db, document, user, upload, (latest or 0) + 1)


def _check_publish(db: Session, document_id: int, version: int,
                   expected_active_version: int | None) -> tuple[KnowledgeDocument, KnowledgeVersion]:
    document = get_document(db, document_id)
    _require_unarchived(document)
    item = get_version(db, document_id, version)
    if document.active_version not in (version, expected_active_version):
        raise HTTPException(409, "生效版本已变化，请刷新后再发布")
    return document, item


def publish_version(db: Session, user: Account, document_id: int, version: int,
                    expected_active_version: int | None) -> KnowledgeDocument:
    document, item = _check_publish(db, document_id, version, expected_active_version)
    if document.active_version == version:
        return document
    user_id = user.id
    try:
        vectors = configured_index()
        if vectors is not None:
            version_id = item.id
            chunks = version_texts(db, version_id, document.title)
            db.rollback()
            vectors.index_version(version_id, chunks)
    except VectorUnavailable as error:
        logger.warning("knowledge_vector_publish_failed document=%s version=%s reason=%s", document_id, version, error)
        raise HTTPException(503, "向量索引写入失败，文档未发布。请稍后重试。") from None

    # 外部索引写入时不持有 SQLite 写锁。切换前重新核对当前版本，解决并发发布和下架。
    db.execute(text("BEGIN IMMEDIATE"))
    db.expire_all()
    document, item = _check_publish(db, document_id, version, expected_active_version)
    if document.active_version == version:
        return document
    document.active_version = version
    item.published_at = _now()
    item.published_by = user_id
    db.commit()
    return document


def archive_document(db: Session, user: Account, document_id: int) -> KnowledgeDocument:
    db.execute(text("BEGIN IMMEDIATE"))
    document = get_document(db, document_id)
    if document.archived_at is None:
        document.active_version = None
        document.archived_at = _now()
        document.archived_by = user.id
        db.commit()
    return document
