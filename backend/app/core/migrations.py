from datetime import datetime, timezone
from hashlib import sha256

from sqlalchemy import Column, DateTime, MetaData, String, Table, select
from sqlalchemy.engine import Engine

from app.assistant.models import AssistantRunContext
from app.knowledge.models import KnowledgeChunk, KnowledgeDocument, KnowledgeVersion
from app.knowledge.search_index import SEARCH_REVISION, create_search_index
from app.prompts.defaults import SCENES
from app.prompts.models import PromptTemplate, PromptVersion
from .database import Base

KNOWLEDGE_REVISION = "0001_knowledge_documents"
KNOWLEDGE_TABLES = (KnowledgeDocument.__table__, KnowledgeVersion.__table__, KnowledgeChunk.__table__)
PROMPT_REVISION = "0003_prompt_versions"
PROMPT_TABLES = (PromptTemplate.__table__, PromptVersion.__table__)
ASSISTANT_CONTEXT_REVISION = "0004_assistant_run_context"
ASSISTANT_CONTEXT_TABLES = (AssistantRunContext.__table__,)
MIGRATED_TABLES = KNOWLEDGE_TABLES + PROMPT_TABLES + ASSISTANT_CONTEXT_TABLES
revisions = Table(
    "schema_migrations", MetaData(),
    Column("revision", String, primary_key=True),
    Column("applied_at", DateTime, nullable=False),
)


def initialize_schema(engine: Engine) -> None:
    """为新库保留原有建表入口，并按顺序应用已定义迁移。"""
    with engine.begin() as connection:
        # SQLite 的 DDL 也要进入同一事务，避免并发启动时重复记录迁移。
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        existing_tables = [table for table in Base.metadata.tables.values() if table not in MIGRATED_TABLES]
        Base.metadata.create_all(connection, tables=existing_tables)
        revisions.create(connection, checkfirst=True)
        applied = set(connection.scalars(select(revisions.c.revision)))
        if KNOWLEDGE_REVISION not in applied:
            Base.metadata.create_all(connection, tables=KNOWLEDGE_TABLES)
            connection.execute(revisions.insert().values(
                revision=KNOWLEDGE_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if SEARCH_REVISION not in applied:
            create_search_index(connection)
            connection.execute(revisions.insert().values(
                revision=SEARCH_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if PROMPT_REVISION not in applied:
            Base.metadata.create_all(connection, tables=PROMPT_TABLES)
            timestamp = datetime.now(timezone.utc)
            connection.execute(PromptTemplate.__table__.insert(), [
                {"key": key, "label": scene.label, "active_version": 1, "activated_at": timestamp.isoformat()}
                for key, scene in SCENES.items()
            ])
            connection.execute(PromptVersion.__table__.insert(), [
                {
                    "template_key": key, "version": 1, "content": scene.default_content,
                    "content_sha256": sha256(scene.default_content.encode("utf-8")).hexdigest(),
                    "created_at": timestamp.isoformat(), "published_at": timestamp.isoformat(),
                }
                for key, scene in SCENES.items()
            ])
            connection.execute(revisions.insert().values(revision=PROMPT_REVISION, applied_at=timestamp))
        if ASSISTANT_CONTEXT_REVISION not in applied:
            Base.metadata.create_all(connection, tables=ASSISTANT_CONTEXT_TABLES)
            connection.execute(revisions.insert().values(
                revision=ASSISTANT_CONTEXT_REVISION, applied_at=datetime.now(timezone.utc),
            ))
