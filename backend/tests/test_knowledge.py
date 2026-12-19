from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import sign_in_as_admin
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.auth.service import COOKIE_NAME, login
from app.core.database import Base
from app.core.migrations import (
    ASSISTANT_CONTEXT_REVISION, BUYER_CONVERSATIONS_REVISION, BUYER_CONVERSATION_DELETE_REVISION,
    AGENT_PROMPTS_REVISION, KNOWLEDGE_REVISION, MIGRATED_TABLES, PARCEL_REVISION, PROMPT_REVISION, REPLY_PUBLICATION_REVISION, SHIPPING_NOTIFICATIONS_REVISION,
    STAFF_REPLY_DRAFT_REVISION, SUPPORT_INVESTIGATION_REVISION, TICKET_ASSIGNMENT_REVISION,
    TICKET_WORKFLOW_REVISION, VERIFICATION_TASK_REVISION, revisions,
)
from app.knowledge.chunking import CHUNK_MAX_CHARS, CHUNK_OVERLAP_CHARS
from app.knowledge.search_index import SEARCH_REVISION
from app.knowledge.service import MAX_FILE_BYTES
from app.main import create_app
from app.tickets.models import Ticket
from demo.seed import DEMO_PASSWORD, seed_demo

DOCUMENTS = "/api/support/knowledge/documents"
SEARCH = "/api/support/knowledge/search"
MARKDOWN = "# 物流手册\n\n## 驿站代收\n\n问：显示代收后在哪里取？\n\n答：请先核对驿站名称。"


def sign_in(client, username=None):
    if username is None:
        return sign_in_as_admin(client)
    response = client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD})
    assert response.status_code == 200


def upload(client, content=MARKDOWN, *, path=DOCUMENTS, filename="guide.md", title="物流手册", audience=None):
    fields = {"title": title} if path == DOCUMENTS else {}
    if audience is not None:
        fields["audience"] = audience
    return client.post(path, data=fields, files={"file": (filename, content, "text/plain")})


def publish(client, document, version, expected):
    return client.post(f"{document}/versions/{version}/publish", json={"expected_active_version": expected})


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "knowledge.db")) as http:
        sign_in(http)
        yield http


def test_import_preview_publish_and_archive(client):
    imported = upload(client)
    assert imported.status_code == 201
    payload = imported.json()
    document = f"{DOCUMENTS}/{payload['document']['id']}"
    assert payload["document"]["audience"] == "support_internal"
    assert payload["document"]["active_version"] is None
    assert payload["version"]["version"] == 1
    assert payload["version"]["published_at"] is None
    assert client.get(DOCUMENTS).json()[0]["title"] == "物流手册"

    preview = client.get(f"{document}/versions/1/chunks").json()
    assert preview["total"] == 1
    assert preview["items"][0]["position"] == 1
    assert preview["items"][0]["section_path"] == ["物流手册", "驿站代收"]
    assert preview["items"][0]["text"] == "问：显示代收后在哪里取？\n\n答：请先核对驿站名称。"
    assert client.get(f"{document}/versions/1/chunks?offset=1&limit=1").json()["items"] == []

    initial = publish(client, document, 1, None)
    assert initial.status_code == 200
    assert initial.json()["active_version"] == 1
    history = client.get(f"{document}/versions").json()
    assert history[0]["published_at"] and history[0]["published_by"] == payload["document"]["created_by"]
    assert publish(client, document, 1, None).status_code == 200
    assert client.get(f"{document}/versions").json() == history

    archived = client.post(f"{document}/archive").json()
    assert archived["archived_at"] and archived["active_version"] is None
    assert client.post(f"{document}/archive").json() == archived
    assert publish(client, document, 1, None).status_code == 409
    assert client.get(f"{document}/versions/1/chunks").json() == preview


def test_new_version_and_publish_conflict_keep_existing_release(client):
    data = upload(client).json()
    document = f"{DOCUMENTS}/{data['document']['id']}"
    assert publish(client, document, 1, None).status_code == 200
    version_url = f"{document}/versions"
    assert upload(client, b"\xff", path=version_url).status_code == 422
    assert client.get(document).json()["active_version"] == 1
    assert len(client.get(version_url).json()) == 1
    assert upload(client, MARKDOWN + "更新", path=version_url).json()["version"]["version"] == 2
    assert client.get(document).json()["active_version"] == 1
    assert publish(client, document, 2, None).status_code == 409
    assert publish(client, document, 999, 1).status_code == 404
    assert client.get(document).json()["active_version"] == 1
    assert publish(client, document, 2, 1).json()["active_version"] == 2
    assert [item["version"] for item in client.get(version_url).json()] == [2, 1]


def test_dedup_normalizes_utf8_bom_and_crlf_without_changing_audience(client):
    initial = upload(client, audience="buyer_public")
    again = upload(client, ("\ufeff" + MARKDOWN.replace("\n", "\r\n")).encode("utf-8"), audience="buyer_public")
    assert again.status_code == 200
    assert again.json()["reused"]
    assert again.json()["version"] == initial.json()["version"]
    assert upload(client, MARKDOWN + "新版", audience="buyer_public").status_code == 409
    separate = upload(client)
    assert separate.status_code == 201
    assert separate.json()["document"]["id"] != initial.json()["document"]["id"]


def test_txt_long_paragraph_splits_with_overlap_and_stable_numbering(client):
    content = "".join(chr(0x4e00 + index) for index in range(CHUNK_MAX_CHARS + 30))
    response = upload(client, content, filename="manual.TXT")
    assert response.status_code == 201
    document = f"{DOCUMENTS}/{response.json()['document']['id']}"
    items = client.get(f"{document}/versions/1/chunks").json()["items"]
    assert [item["position"] for item in items] == [1, 2]
    assert items[0]["section_path"] == items[1]["section_path"] == []
    assert len(items[0]["text"]) == CHUNK_MAX_CHARS
    assert items[0]["text"][-CHUNK_OVERLAP_CHARS:] == items[1]["text"][:CHUNK_OVERLAP_CHARS]
    assert items[0]["text"] + items[1]["text"][CHUNK_OVERLAP_CHARS:] == content


def test_fenced_markdown_does_not_create_false_heading(client):
    markdown = "# 说明\n\n```txt\n# 这行是示例\n```\n\n## 后续\n\n联系驿站。"
    document_id = upload(client, markdown).json()["document"]["id"]
    items = client.get(f"{DOCUMENTS}/{document_id}/versions/1/chunks").json()["items"]
    assert [item["section_path"] for item in items] == [["说明"], ["说明", "后续"]]
    assert "# 这行是示例" in items[0]["text"]


@pytest.mark.parametrize(("filename", "content", "expected"), [
    ("manual.pdf", b"not a supported document", 415),
    ("manual.md", b"\xff", 422),
    ("manual.md", "# 只有标题", 422),
    ("manual.txt", " \n", 422),
    ("manual.txt", b"abc\x00def", 422),
    ("manual.txt", b"a" * (MAX_FILE_BYTES + 1), 413),
])
def test_invalid_upload_does_not_create_document(client, filename, content, expected):
    assert upload(client, content, filename=filename).status_code == expected
    assert client.get(DOCUMENTS).json() == []


def test_admin_can_manage_documents_and_buyer_cannot(client):
    document = f"{DOCUMENTS}/{upload(client).json()['document']['id']}"
    assert client.get(f"{document}/versions/1/chunks").status_code == 200
    assert client.get("/api/auth/me").json()["can_manage_configuration"] is True
    assert upload(client).status_code == 200
    assert publish(client, document, 1, None).status_code == 200
    assert client.post(f"{document}/archive").status_code == 200

    sign_in(client, "buyer01")
    assert client.get("/api/auth/me").json()["can_manage_configuration"] is False
    assert publish(client, document, 1, None).status_code == 403
    assert client.post(f"{document}/archive").status_code == 403
    assert client.get(DOCUMENTS).status_code == 403
    assert upload(client).status_code == 403
    client.post("/api/auth/logout")
    assert client.get(DOCUMENTS).status_code == 401


def test_concurrent_upload_reuses_version(client):
    document = f"{DOCUMENTS}/{upload(client).json()['document']['id']}"
    with ThreadPoolExecutor(max_workers=2) as executor:
        def submit(_):
            return upload(client, MARKDOWN + "\n新版", path=f"{document}/versions")

        results = list(executor.map(submit, range(2)))
    assert sorted(result.status_code for result in results) == [200, 201]
    assert {result.json()["version"]["version"] for result in results} == {2}


def test_migrates_legacy_database_and_keeps_sessions_and_data(tmp_path):
    """确认旧库完成全部迁移后仍保留登录会话、工单和已发布文档。"""
    # 模拟升级前已运行的数据库，只有原有业务表和一条未结工单。
    path = tmp_path / "legacy.db"
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine, tables=[
        table for table in Base.metadata.tables.values() if table not in MIGRATED_TABLES
    ])
    with Session(engine) as db:
        seed_demo(db)
        db.add(Ticket(order_number="PE-1001", status="待核实"))
        db.commit()
        _, token = login(db, "support01", DEMO_PASSWORD, None)
    assert "kb_documents" not in inspect(engine).get_table_names()
    engine.dispose()

    with TestClient(create_app(path)) as http:
        http.cookies.set(COOKIE_NAME, token)
        assert http.get("/api/auth/me").json()["username"] == "support01"
        assert http.get("/api/support/tickets").json()[0]["order_number"] == "PE-1001"

    with TestClient(create_app(path)) as http:
        sign_in_as_admin(http)
        version = upload(http)
        assert version.status_code == 201
        document = f"{DOCUMENTS}/{version.json()['document']['id']}"
        assert publish(http, document, 1, None).status_code == 200

    with TestClient(create_app(path)) as http:
        http.cookies.set(COOKIE_NAME, token)
        assert http.get(document).json()["active_version"] == 1
        assert http.get(f"{document}/versions/1/chunks").json()["total"] == 1
        with http.app.state.sessions() as db:
            assert set(db.scalars(select(revisions.c.revision))) == {
                "0010_account_security", KNOWLEDGE_REVISION, SEARCH_REVISION, PROMPT_REVISION, ASSISTANT_CONTEXT_REVISION,
                BUYER_CONVERSATIONS_REVISION, BUYER_CONVERSATION_DELETE_REVISION, TICKET_WORKFLOW_REVISION,
                SHIPPING_NOTIFICATIONS_REVISION, SUPPORT_INVESTIGATION_REVISION, TICKET_ASSIGNMENT_REVISION,
                STAFF_REPLY_DRAFT_REVISION, VERIFICATION_TASK_REVISION, REPLY_PUBLICATION_REVISION, PARCEL_REVISION, AGENT_PROMPTS_REVISION,
            }


def test_search_returns_section_citation_for_natural_question(client):
    content = "# 配送帮助\n\n## 星河驿站代收\n\n请带取件码到前台核对。"
    imported = upload(client, content, title="派送手册")
    doc_id = imported.json()["document"]["id"]
    assert publish(client, f"{DOCUMENTS}/{doc_id}", 1, None).status_code == 200
    response = client.post(SEARCH, json={"query": "显示星河驿站代收了怎么办？", "limit": 1})
    assert response.status_code == 200
    result = response.json()
    assert result["strategy"] == "fts5"
    assert len(result["items"]) == 1
    match = result["items"][0]
    assert match["document_id"] == doc_id and match["version"] == 1 and match["position"] == 1
    assert match["section_path"] == ["配送帮助", "星河驿站代收"]
    assert match["snippet"] == "请带取件码到前台核对。"
    chunks = client.get(f"{DOCUMENTS}/{doc_id}/versions/1/chunks").json()
    assert match["chunk_id"] == chunks["items"][0]["id"]


def test_search_prefers_full_phrase_and_honors_result_limit(client):
    partial = upload(client, "驿站代收是一种派送方式。", title="配送方式")
    exact = upload(client, "凭取件码在前台领取。", title="驿站代收取件流程")
    for imported in [partial, exact]:
        doc_id = imported.json()["document"]["id"]
        assert publish(client, f"{DOCUMENTS}/{doc_id}", 1, None).status_code == 200
    query = {"query": "驿站代收取件"}
    all_matches = client.post(SEARCH, json=query).json()["items"]
    assert [item["title"] for item in all_matches] == ["驿站代收取件流程", "配送方式"]
    assert client.post(SEARCH, json={**query, "limit": 1}).json()["items"] == all_matches[:1]


def test_search_respects_audience_and_requires_staff(client):
    public = upload(client, "签收异常请联系客服。", title="买家手册", audience="buyer_public")
    private = upload(client, "签收异常转人工复核。", title="内部流程")
    public_id = public.json()["document"]["id"]
    private_id = private.json()["document"]["id"]
    for doc_id in [public_id, private_id]:
        assert publish(client, f"{DOCUMENTS}/{doc_id}", 1, None).status_code == 200

    public_result = client.post(SEARCH, json={"query": "签收异常", "audience": "buyer_public"}).json()
    assert [hit["document_id"] for hit in public_result["items"]] == [public_id]
    staff_result = client.post(SEARCH, json={"query": "签收异常"}).json()
    assert {hit["document_id"] for hit in staff_result["items"]} == {public_id, private_id}
    sign_in(client, "buyer01")
    assert client.post(SEARCH, json={"query": "签收异常", "audience": "buyer_public"}).status_code == 403
    client.post("/api/auth/logout")
    assert client.post(SEARCH, json={"query": "签收异常"}).status_code == 401


def test_search_index_follows_publish_replace_rollback_and_archive(client):
    payload = upload(client, "星河驿站是临时领取点。", filename="pickup.txt").json()
    document = f"{DOCUMENTS}/{payload['document']['id']}"
    assert client.post(SEARCH, json={"query": "星河驿站"}).json()["items"] == []
    assert publish(client, document, 1, None).status_code == 200
    assert client.post(SEARCH, json={"query": "星河驿站"}).json()["items"][0]["version"] == 1
    assert upload(client, "松林网点是临时领取点。", path=f"{document}/versions", filename="pickup.txt").status_code == 201
    assert client.post(SEARCH, json={"query": "松林网点"}).json()["items"] == []
    assert publish(client, document, 2, None).status_code == 409
    assert client.post(SEARCH, json={"query": "星河驿站"}).json()["items"][0]["version"] == 1
    assert publish(client, document, 2, 1).status_code == 200
    assert client.post(SEARCH, json={"query": "星河驿站"}).json()["items"] == []
    assert client.post(SEARCH, json={"query": "松林网点"}).json()["items"][0]["version"] == 2
    assert publish(client, document, 1, 2).status_code == 200
    assert client.post(SEARCH, json={"query": "松林网点"}).json()["items"] == []
    assert client.post(SEARCH, json={"query": "星河驿站"}).json()["items"][0]["version"] == 1
    assert client.post(f"{document}/archive").status_code == 200
    assert client.post(SEARCH, json={"query": "星河驿站"}).json()["items"] == []
    with client.app.state.sessions() as db:
        assert db.connection().exec_driver_sql("SELECT count(*) FROM kb_chunks_fts").scalar_one() == 0


def test_two_character_search_and_empty_or_invalid_query(client):
    content = "普通说明。" * 30 + "丢件要进入人工复核。" + "后续说明。" * 30
    imported = upload(client, content, filename="help.txt")
    doc_id = imported.json()["document"]["id"]
    assert publish(client, f"{DOCUMENTS}/{doc_id}", 1, None).status_code == 200
    result = client.post(SEARCH, json={"query": "“丢件？”"}).json()
    assert result["strategy"] == "substring"
    assert "丢件要进入人工复核" in result["items"][0]["snippet"]
    assert len(result["items"][0]["snippet"]) <= 162
    assert client.post(SEARCH, json={"query": '无关词 " OR *'}).json()["items"] == []
    assert client.post(SEARCH, json={"query": "？！"}).status_code == 422
    assert client.post(SEARCH, json={"query": "丢件", "limit": 21}).status_code == 422


def test_search_migration_backfills_existing_published_version(tmp_path):
    """确认搜索索引回填已发布版本，并保留完整迁移记录。"""
    path = tmp_path / "before-search.db"
    with TestClient(create_app(path)) as http:
        sign_in(http)
        document_id = upload(http, "星河驿站取件说明。", filename="pickup.txt").json()["document"]["id"]
        document = f"{DOCUMENTS}/{document_id}"
        assert publish(http, document, 1, None).status_code == 200
        assert upload(http, "松林网点取件说明。", path=f"{document}/versions", filename="pickup.txt").status_code == 201
        with http.app.state.sessions() as db:
            # 恢复到第一阶段的结构，保留旧库里的发布版和草稿。
            db.connection().exec_driver_sql("DROP TRIGGER kb_sync_document_search")
            db.connection().exec_driver_sql("DROP TABLE kb_chunks_fts")
            db.execute(revisions.delete().where(revisions.c.revision == SEARCH_REVISION))
            db.commit()
        token = http.cookies.get(COOKIE_NAME)

    with TestClient(create_app(path)) as http:
        http.cookies.set(COOKIE_NAME, token)
        assert http.post(SEARCH, json={"query": "星河驿站"}).json()["items"][0]["version"] == 1
        assert http.post(SEARCH, json={"query": "松林网点"}).json()["items"] == []
        with http.app.state.sessions() as db:
            assert set(db.scalars(select(revisions.c.revision))) == {
                "0010_account_security", KNOWLEDGE_REVISION, SEARCH_REVISION, PROMPT_REVISION, ASSISTANT_CONTEXT_REVISION,
                BUYER_CONVERSATIONS_REVISION, BUYER_CONVERSATION_DELETE_REVISION, TICKET_WORKFLOW_REVISION,
                SHIPPING_NOTIFICATIONS_REVISION, SUPPORT_INVESTIGATION_REVISION, TICKET_ASSIGNMENT_REVISION,
                STAFF_REPLY_DRAFT_REVISION, VERIFICATION_TASK_REVISION, REPLY_PUBLICATION_REVISION, PARCEL_REVISION, AGENT_PROMPTS_REVISION,
            }
