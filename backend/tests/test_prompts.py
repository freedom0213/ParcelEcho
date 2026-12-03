import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.assistant.models import InvestigationRun
from app.auth.service import COOKIE_NAME
from app.core.migrations import PROMPT_REVISION, revisions
from app.main import create_app
from app.prompts.preview import assistant
from demo.seed import DEMO_PASSWORD

PROMPTS = "/api/support/prompts"
BUYER_SCENE = f"{PROMPTS}/buyer_logistics_reply"
SUPPORT_SCENE = f"{PROMPTS}/support_ticket_draft"


def sign_in(client, name="support01"):
    assert client.post("/api/auth/login", json={"username": name, "password": DEMO_PASSWORD}).status_code == 200


def create_draft(client, content="先列出已核实事实。", scene=BUYER_SCENE):
    return client.post(f"{scene}/versions", json={"content": content})


def activate(client, version, expected, scene=BUYER_SCENE):
    return client.post(f"{scene}/activate", json={"version": version, "expected_active_version": expected})


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_MANAGERS", "support01")
    with TestClient(create_app(tmp_path / "prompts.db")) as http:
        sign_in(http)
        yield http


def test_defaults_and_draft_publish_rollback(client):
    templates = client.get(PROMPTS).json()
    assert [(row["key"], row["active_version"]) for row in templates] == [
        ("buyer_logistics_reply", 1), ("support_ticket_draft", 1),
    ]
    default = client.get(f"{BUYER_SCENE}/versions").json()[0]
    assert default["published_at"] and default["created_by"] is None
    created = create_draft(client)
    assert created.status_code == 201
    draft = created.json()["version"]
    assert draft["version"] == 2 and draft["published_at"] is None
    assert client.get(PROMPTS).json()[0]["active_version"] == 1
    assert activate(client, 2, 2).status_code == 409
    assert activate(client, 999, 1).status_code == 404
    published = activate(client, 2, 1)
    assert published.status_code == 200
    assert published.json()["active_version"] == 2
    assert activate(client, 2, 1).json() == published.json()
    details = client.get(f"{BUYER_SCENE}/versions").json()[0]
    assert details["published_at"] and details["published_by"] == draft["created_by"]
    reverted = activate(client, 1, 2).json()
    assert reverted["active_version"] == 1 and reverted["activated_by"] == draft["created_by"]
    assert client.get(f"{BUYER_SCENE}/versions?offset=1&limit=1").json() == [default]
    assert client.get(PROMPTS).json()[1]["active_version"] == 1


def test_drafts_are_immutable_and_deduplicated_per_scene(client):
    created = create_draft(client, "先列事实。\n再说下一步。")
    matching = create_draft(client, "  先列事实。\r\n再说下一步。  ")
    assert matching.status_code == 200
    assert matching.json()["reused"] and matching.json()["version"] == created.json()["version"]
    separate = create_draft(client, "先列事实。\n再说下一步。", SUPPORT_SCENE)
    assert separate.status_code == 201
    assert len(client.get(f"{BUYER_SCENE}/versions").json()) == 2
    assert len(client.get(f"{SUPPORT_SCENE}/versions").json()) == 2


def test_competing_activations_keep_one_winner(client):
    assert create_draft(client, "用较短的答复。").json()["version"]["version"] == 2
    assert create_draft(client, "先给买家可执行建议。").json()["version"]["version"] == 3
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda version: activate(client, version, 1), [2, 3]))
    assert sorted(result.status_code for result in results) == [200, 409]
    accepted = next(result.json() for result in results if result.status_code == 200)
    assert client.get(PROMPTS).json()[0] == accepted
    published = [row["version"] for row in client.get(f"{BUYER_SCENE}/versions").json() if row["published_at"]]
    assert published == [accepted["active_version"], 1]


def test_preview_uses_selected_version_and_sample_without_changing_state(client, monkeypatch):
    content = "先解释驿站代收，再给核实建议。"
    assert create_draft(client, content, SUPPORT_SCENE).status_code == 201
    messages = []

    def invoke(request_messages):
        messages.extend(request_messages)
        return SimpleNamespace(text="目前只确认驿站代收，需要继续核实。")

    monkeypatch.setattr(assistant, "model_key", lambda: "test-credential")
    monkeypatch.setattr(assistant, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    response = client.post(f"{SUPPORT_SCENE}/preview", json={
        "version": 2, "sample": "签收了但没收到", "facts": "只查到驿站代收。",
    })
    assert response.status_code == 200
    assert response.json() == {
        "key": "support_ticket_draft", "version": 2, "model": assistant.MODEL,
        "output": "目前只确认驿站代收，需要继续核实。",
    }
    assert [role for role, _ in messages] == ["system", "human"]
    assert "待人工复核" in messages[0][1]
    assert json.loads(messages[1][1]) == {
        "风格偏好": content, "样例问题": "签收了但没收到", "已知事实": "只查到驿站代收。",
    }
    assert client.get(PROMPTS).json()[1]["active_version"] == 1
    assert client.get(f"{SUPPORT_SCENE}/versions").json()[0]["published_at"] is None
    with client.app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(InvestigationRun)) == 0


def test_missing_model_config_and_model_failure_return_clear_errors(client, monkeypatch):
    path = f"{BUYER_SCENE}/preview"
    request = {"version": 1, "sample": "示例问题"}
    monkeypatch.setattr(assistant, "model_key", lambda: "")
    assert client.post(path, json=request).status_code == 503
    monkeypatch.setattr(assistant, "model_key", lambda: "test-credential")
    monkeypatch.setattr(assistant, "build_model", lambda key: SimpleNamespace(invoke=lambda _: SimpleNamespace(text=" ")))
    failure = client.post(path, json=request)
    assert failure.status_code == 502
    assert failure.json()["detail"] == "Prompt 试跑失败，请稍后重试"


def test_access_and_request_validation(client, monkeypatch):
    assert create_draft(client, " ").status_code == 422
    assert create_draft(client, "abc\x00def").status_code == 422
    assert client.post(f"{BUYER_SCENE}/preview", json={"version": 2, "sample": "一个问题"}).status_code == 404
    assert client.get(f"{PROMPTS}/unknown/versions").status_code == 404
    monkeypatch.delenv("KNOWLEDGE_MANAGERS")
    assert client.get(PROMPTS).status_code == 200
    assert client.get(f"{BUYER_SCENE}/versions").status_code == 200
    assert create_draft(client).status_code == 403
    assert activate(client, 1, 1).status_code == 403
    assert client.post(f"{BUYER_SCENE}/preview", json={"version": 1, "sample": "一个问题"}).status_code == 403
    sign_in(client, "buyer01")
    monkeypatch.setenv("KNOWLEDGE_MANAGERS", "buyer01")
    assert client.get(PROMPTS).status_code == 403
    assert create_draft(client).status_code == 403
    client.post("/api/auth/logout")
    assert client.get(PROMPTS).status_code == 401


def test_prompt_migration_keeps_existing_knowledge_and_survives_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_MANAGERS", "support01")
    path = tmp_path / "before-prompts.db"
    documents = "/api/support/knowledge/documents"
    with TestClient(create_app(path)) as http:
        sign_in(http)
        imported = http.post(documents, data={"title": "签收手册"}, files={"file": ("guide.txt", "驿站代收流程。")})
        doc_id = imported.json()["document"]["id"]
        assert http.post(f"{documents}/{doc_id}/versions/1/publish", json={"expected_active_version": None}).status_code == 200
        with http.app.state.sessions() as db:
            db.connection().exec_driver_sql("DROP TABLE prompt_versions")
            db.connection().exec_driver_sql("DROP TABLE prompt_templates")
            db.execute(revisions.delete().where(revisions.c.revision == PROMPT_REVISION))
            db.commit()
        token = http.cookies.get(COOKIE_NAME)

    with TestClient(create_app(path)) as http:
        http.cookies.set(COOKIE_NAME, token)
        assert http.get(PROMPTS).json()[0]["active_version"] == 1
        assert create_draft(http).status_code == 201
        assert activate(http, 2, 1).status_code == 200
        hits = http.post("/api/support/knowledge/search", json={"query": "驿站代收"}).json()["items"]
        assert hits[0]["document_id"] == doc_id and hits[0]["version"] == 1

    with TestClient(create_app(path)) as http:
        http.cookies.set(COOKIE_NAME, token)
        assert http.get(PROMPTS).json()[0]["active_version"] == 2
        assert [item["version"] for item in http.get(f"{BUYER_SCENE}/versions").json()] == [2, 1]
        with http.app.state.sessions() as db:
            assert list(db.scalars(select(revisions.c.revision).where(
                revisions.c.revision == PROMPT_REVISION,
            ))) == [PROMPT_REVISION]
