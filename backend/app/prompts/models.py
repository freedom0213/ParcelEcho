from sqlalchemy import ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PromptTemplate(Base):
    __tablename__ = "prompt_templates"

    key: Mapped[str] = mapped_column(primary_key=True)
    label: Mapped[str]
    active_version: Mapped[int]
    activated_at: Mapped[str]
    activated_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))


class PromptVersion(Base):
    __tablename__ = "prompt_versions"
    __table_args__ = (
        UniqueConstraint("template_key", "version"),
        UniqueConstraint("template_key", "content_sha256"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    template_key: Mapped[str] = mapped_column(ForeignKey("prompt_templates.key"))
    version: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    content_sha256: Mapped[str]
    created_at: Mapped[str]
    created_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    published_at: Mapped[str | None]
    published_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
