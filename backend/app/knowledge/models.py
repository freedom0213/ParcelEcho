from sqlalchemy import JSON, CheckConstraint, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class KnowledgeDocument(Base):
    __tablename__ = "kb_documents"
    __table_args__ = (
        UniqueConstraint("audience", "title"),
        CheckConstraint("audience IN ('buyer_public', 'support_internal')"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    audience: Mapped[str]
    active_version: Mapped[int | None]
    created_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[str]
    archived_at: Mapped[str | None]
    archived_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))


class KnowledgeVersion(Base):
    __tablename__ = "kb_document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version"),
        UniqueConstraint("document_id", "source_format", "content_sha256"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("kb_documents.id"))
    version: Mapped[int]
    filename: Mapped[str]
    source_format: Mapped[str]
    content_sha256: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    chunk_count: Mapped[int]
    chunk_max_chars: Mapped[int]
    chunk_overlap_chars: Mapped[int]
    created_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[str]
    published_at: Mapped[str | None]
    published_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))


class KnowledgeChunk(Base):
    __tablename__ = "kb_chunks"
    __table_args__ = (UniqueConstraint("version_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("kb_document_versions.id"))
    position: Mapped[int]
    section_path: Mapped[list[str]] = mapped_column(JSON)
    text: Mapped[str] = mapped_column(Text)
