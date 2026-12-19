from datetime import datetime, timezone
from hashlib import sha256

from sqlalchemy import Column, DateTime, MetaData, String, Table, func, inspect, literal, select
from sqlalchemy.engine import Engine

from app.assistant.models import AssistantRunContext, BuyerConversation, BuyerExchange, SupportInvestigationResult
from app.auth.models import AccountAudit
from app.knowledge.models import KnowledgeChunk, KnowledgeDocument, KnowledgeVersion
from app.knowledge.search_index import SEARCH_REVISION, create_search_index
from app.logistics.models import Parcel, ParcelEvidence, ParcelScan, ShippingNotificationRead
from app.orders.models import Order
from app.prompts.defaults import SCENES
from app.prompts.models import PromptTemplate, PromptVersion
from app.tickets.models import (ReplyPublication, StaffReplyDraft, TicketAssignment, TicketForm, TicketParcel, TicketRead,
                                VerificationRecord, VerificationTask)
from .database import Base

KNOWLEDGE_REVISION = "0001_knowledge_documents"
KNOWLEDGE_TABLES = (KnowledgeDocument.__table__, KnowledgeVersion.__table__, KnowledgeChunk.__table__)
PROMPT_REVISION = "0003_prompt_versions"
PROMPT_TABLES = (PromptTemplate.__table__, PromptVersion.__table__)
ASSISTANT_CONTEXT_REVISION = "0004_assistant_run_context"
ASSISTANT_CONTEXT_TABLES = (AssistantRunContext.__table__,)
BUYER_CONVERSATIONS_REVISION = "0005_buyer_conversations"
BUYER_CONVERSATION_DELETE_REVISION = "0006_buyer_conversation_delete"
BUYER_CONVERSATION_TABLES = (BuyerConversation.__table__, BuyerExchange.__table__)
TICKET_WORKFLOW_REVISION = "0007_ticket_workflow"
TICKET_WORKFLOW_TABLES = (TicketForm.__table__, TicketRead.__table__)
SHIPPING_NOTIFICATIONS_REVISION = "0008_shipping_notification_reads"
SHIPPING_NOTIFICATION_TABLES = (ShippingNotificationRead.__table__,)
SUPPORT_INVESTIGATION_REVISION = "0009_support_investigation_results"
SUPPORT_INVESTIGATION_TABLES = (SupportInvestigationResult.__table__,)
ACCOUNT_SECURITY_REVISION = "0010_account_security"
TICKET_ASSIGNMENT_REVISION = "0011_ticket_assignment"
STAFF_REPLY_DRAFT_REVISION = "0012_staff_reply_drafts"
VERIFICATION_TASK_REVISION = "0013_verification_tasks"
REPLY_PUBLICATION_REVISION = "0014_reply_publications"
AGENT_PROMPTS_REVISION = "0016_agent_prompts"
PARCEL_REVISION = "0015_parcel_scope"
PARCEL_TABLES = (Parcel.__table__, ParcelScan.__table__, ParcelEvidence.__table__, TicketParcel.__table__)
VERIFICATION_TABLES = (VerificationRecord.__table__, VerificationTask.__table__)
MIGRATED_TABLES = (KNOWLEDGE_TABLES + PROMPT_TABLES + ASSISTANT_CONTEXT_TABLES + BUYER_CONVERSATION_TABLES
                   + TICKET_WORKFLOW_TABLES + SHIPPING_NOTIFICATION_TABLES + SUPPORT_INVESTIGATION_TABLES
                   + (TicketAssignment.__table__, StaffReplyDraft.__table__, ReplyPublication.__table__)
                   + VERIFICATION_TABLES + PARCEL_TABLES)
revisions = Table(
    "schema_migrations", MetaData(),
    Column("revision", String, primary_key=True),
    Column("applied_at", DateTime, nullable=False),
)


def initialize_schema(engine: Engine) -> None:
    """按顺序初始化或升级数据库，保留已有业务和调查记录。"""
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
            connection.execute(revisions.insert().values(
                revision=PROMPT_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        # 已应用初始迁移的库也要补齐新增场景，不能覆盖用户发布的版本。
        existing = set(connection.scalars(select(PromptTemplate.key)))
        missing = {key: scene for key, scene in SCENES.items() if key not in existing}
        if missing:
            timestamp = datetime.now(timezone.utc)
            connection.execute(PromptTemplate.__table__.insert(), [
                {"key": key, "label": scene.label, "active_version": 1, "activated_at": timestamp.isoformat()}
                for key, scene in missing.items()
            ])
            connection.execute(PromptVersion.__table__.insert(), [
                {
                    "template_key": key, "version": 1, "content": scene.default_content,
                    "content_sha256": sha256(scene.default_content.encode("utf-8")).hexdigest(),
                    "created_at": timestamp.isoformat(), "published_at": timestamp.isoformat(),
                }
                for key, scene in missing.items()
            ])
        if ASSISTANT_CONTEXT_REVISION not in applied:
            Base.metadata.create_all(connection, tables=ASSISTANT_CONTEXT_TABLES)
            connection.execute(revisions.insert().values(
                revision=ASSISTANT_CONTEXT_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if BUYER_CONVERSATIONS_REVISION not in applied:
            Base.metadata.create_all(connection, tables=BUYER_CONVERSATION_TABLES)
            connection.execute(revisions.insert().values(
                revision=BUYER_CONVERSATIONS_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if BUYER_CONVERSATION_DELETE_REVISION not in applied:
            columns = inspect(connection).get_columns("buyer_conversations")
            if not any(column["name"] == "deleted_at" for column in columns):
                connection.exec_driver_sql("ALTER TABLE buyer_conversations ADD COLUMN deleted_at VARCHAR")
            connection.execute(revisions.insert().values(
                revision=BUYER_CONVERSATION_DELETE_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if TICKET_WORKFLOW_REVISION not in applied:
            Base.metadata.create_all(connection, tables=TICKET_WORKFLOW_TABLES)
            connection.exec_driver_sql("""
                UPDATE tickets SET status = '待买家补充'
                WHERE status = '核实中' AND (
                    SELECT outcome FROM ticket_events
                    WHERE ticket_id = tickets.id AND kind = 'reply'
                    ORDER BY id DESC LIMIT 1
                ) = 'missing'
            """)
            connection.execute(revisions.insert().values(revision=TICKET_WORKFLOW_REVISION, applied_at=datetime.now(timezone.utc)))
        if SHIPPING_NOTIFICATIONS_REVISION not in applied:
            Base.metadata.create_all(connection, tables=SHIPPING_NOTIFICATION_TABLES)
            connection.execute(revisions.insert().values(revision=SHIPPING_NOTIFICATIONS_REVISION, applied_at=datetime.now(timezone.utc)))
        if SUPPORT_INVESTIGATION_REVISION not in applied:
            Base.metadata.create_all(connection, tables=SUPPORT_INVESTIGATION_TABLES)
            connection.execute(revisions.insert().values(
                revision=SUPPORT_INVESTIGATION_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if ACCOUNT_SECURITY_REVISION not in applied:
            columns = {column["name"] for column in inspect(connection).get_columns("accounts")}
            if "enabled" not in columns:
                connection.exec_driver_sql("ALTER TABLE accounts ADD COLUMN enabled BOOLEAN NOT NULL DEFAULT 1")
            if "must_change_password" not in columns:
                connection.exec_driver_sql("ALTER TABLE accounts ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT 0")
            AccountAudit.__table__.create(connection, checkfirst=True)
            connection.execute(revisions.insert().values(
                revision=ACCOUNT_SECURITY_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if TICKET_ASSIGNMENT_REVISION not in applied:
            columns = {column["name"] for column in inspect(connection).get_columns("tickets")}
            if "assignee_id" not in columns:
                connection.exec_driver_sql("ALTER TABLE tickets ADD COLUMN assignee_id INTEGER REFERENCES accounts(id)")
            if "priority" not in columns:
                connection.exec_driver_sql("ALTER TABLE tickets ADD COLUMN priority VARCHAR NOT NULL DEFAULT '普通'")
            connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_tickets_assignee ON tickets (assignee_id)")
            TicketAssignment.__table__.create(connection, checkfirst=True)
            connection.execute(revisions.insert().values(
                revision=TICKET_ASSIGNMENT_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if STAFF_REPLY_DRAFT_REVISION not in applied:
            StaffReplyDraft.__table__.create(connection, checkfirst=True)
            connection.execute(revisions.insert().values(
                revision=STAFF_REPLY_DRAFT_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if VERIFICATION_TASK_REVISION not in applied:
            Base.metadata.create_all(connection, tables=VERIFICATION_TABLES)
            connection.execute(revisions.insert().values(
                revision=VERIFICATION_TASK_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if REPLY_PUBLICATION_REVISION not in applied:
            ReplyPublication.__table__.create(connection, checkfirst=True)
            connection.execute(revisions.insert().values(
                revision=REPLY_PUBLICATION_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if PARCEL_REVISION not in applied:
            Base.metadata.create_all(connection, tables=PARCEL_TABLES)
            waybill = func.trim(Order.tracking_number)
            connection.execute(Parcel.__table__.insert().from_select(
                ["order_number", "tracking_number", "carrier", "status", "legacy"],
                select(Order.number, waybill, Order.carrier, Order.status, literal(True)).where(waybill != ""),
            ))
            connection.exec_driver_sql("""
                INSERT INTO ticket_parcels (ticket_id, parcel_id)
                SELECT tickets.id, parcels.id FROM tickets
                INNER JOIN parcels ON parcels.order_number = tickets.order_number AND parcels.legacy = 1
            """)
            # 既有订单导入仍填写旧运单字段，新增旧式订单时自动建立对应包裹。
            connection.exec_driver_sql("""
                CREATE TRIGGER IF NOT EXISTS create_legacy_parcel
                AFTER INSERT ON orders
                WHEN nullif(trim(NEW.tracking_number), '') IS NOT NULL
                BEGIN
                    INSERT INTO parcels (order_number, tracking_number, carrier, status, legacy)
                    VALUES (NEW.number, trim(NEW.tracking_number), NEW.carrier, NEW.status, 1);
                END
            """)
            connection.execute(revisions.insert().values(
                revision=PARCEL_REVISION, applied_at=datetime.now(timezone.utc),
            ))
        if AGENT_PROMPTS_REVISION not in applied:
            # 新库已由当前 ORM 建列，旧库保留历史空值。
            columns = inspect(connection).get_columns("ai_run_context")
            if not any(column["name"] == "agent_prompts" for column in columns):
                connection.exec_driver_sql("ALTER TABLE ai_run_context ADD COLUMN agent_prompts JSON")
            connection.execute(revisions.insert().values(
                revision=AGENT_PROMPTS_REVISION, applied_at=datetime.now(timezone.utc),
            ))
