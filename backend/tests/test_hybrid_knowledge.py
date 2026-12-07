import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.knowledge import vectors
from app.knowledge.indexing import backfill
from app.main import create_app
from test_knowledge import DOCUMENTS, SEARCH, publish, sign_in, upload


@pytest.fixture
def hybrid(tmp_path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_MILVUS_URL", "http://milvus")
    monkeypatch.setenv("KNOWLEDGE_OLLAMA_URL", "http://ollama")
    monkeypatch.setenv("KNOWLEDGE_EMBED_DIMENSION", "3")
    factory = httpx.Client
    state = {"created": False, "fail": False, "fail_write": False, "ignore_filter": False, "rows": {}}

    def transport(request):
        payload = json.loads(request.content)
        operation = request.url.path
        if operation == "/api/embed":
            assert payload["model"] == "bge-m3"
            assert payload["truncate"] is False
            if state["fail"]:
                return httpx.Response(503)
            return httpx.Response(200, json={"embeddings": [
                [1.0, 0.0, 0.0] if "室外暂存" not in value else [0.0, 1.0, 0.0]
                for value in payload["input"]
            ]})
        if operation.endswith("/has"):
            result = {"has": state["created"]}
        elif operation.endswith("/create"):
            assert payload["schema"]["fields"][-1]["elementTypeParams"] == {"dim": "3"}
            state["created"] = True
            result = {}
        elif operation.endswith("/upsert"):
            if state["fail_write"]:
                return httpx.Response(200, json={"code": 1})
            state["rows"].update({row["id"]: row for row in payload["data"]})
            result = {"upsertCount": len(payload["data"])}
        elif operation.endswith("/search"):
            assert payload["consistencyLevel"] == "Strong"
            active_ids = json.loads(payload["filter"].removeprefix("version_id in "))
            result = [{"id": str(row["id"]), "distance": sum(a * b for a, b in zip(row["vector"], payload["data"][0]))}
                      for row in reversed(list(state["rows"].values()))
                      if state["ignore_filter"] or row["version_id"] in active_ids]
            result.sort(key=lambda hit: -hit["distance"])
        else:
            pytest.fail(f"Unexpected request {operation}")
        return httpx.Response(200, json={"code": 0, "data": result})

    mock = httpx.MockTransport(transport)
    monkeypatch.setattr(vectors.httpx, "Client", lambda **options: factory(transport=mock, **options))
    app = create_app(tmp_path / "hybrid.db")
    with TestClient(app) as client:
        sign_in(client)
        yield app, client, state


def add_doc(client, title, body, audience="buyer_public"):
    draft = upload(client, body, title=title, audience=audience).json()
    return f"{DOCUMENTS}/{draft['document']['id']}"


def test_hybrid_combines_keyword_and_semantic_results(hybrid):
    _, client, state = hybrid
    public = add_doc(client, "签收未收到", "核对代收扫描和交接记录。")
    assert state["rows"] == {}  # 草稿阶段只切分文本。
    assert publish(client, public, 1, None).status_code == 200
    other = add_doc(client, "核对室外暂存", "室外暂存需检查智能柜。")
    assert publish(client, other, 1, None).status_code == 200

    assert client.post(SEARCH, json={"query": "门口空空", "mode": "keyword"}).json()["items"] == []
    semantic = client.post(SEARCH, json={"query": "门口空空", "mode": "vector"}).json()
    assert semantic["strategy"] == "vector" and semantic["items"][0]["title"] == "签收未收到"
    assert len(semantic["items"]) == 1
    combined = client.post(SEARCH, json={"query": "核对"}).json()
    assert combined["strategy"] == "hybrid" and combined["vector_status"] == "ready"
    assert [hit["title"] for hit in combined["items"]] == ["签收未收到", "核对室外暂存"]


def test_publish_failure_and_sql_recheck_protect_visibility(hybrid):
    _, client, state = hybrid
    public = add_doc(client, "公开指引", "第一版的签收复核。")
    internal = add_doc(client, "内部指引", "内部签收审查流程。", "support_internal")
    assert publish(client, public, 1, None).status_code == 200
    assert publish(client, internal, 1, None).status_code == 200
    upload(client, "第二版的签收复核。", path=public + "/versions")
    state["fail_write"] = True
    assert publish(client, public, 2, 1).status_code == 503
    assert client.get(public).json()["active_version"] == 1
    state["fail_write"] = False
    assert publish(client, public, 2, 1).status_code == 200

    state["ignore_filter"] = True  # 即使向量索引返回旧版或内部资料，仍由 SQLite 兜底。
    params = {"query": "签收", "mode": "vector", "audience": "buyer_public"}
    assert [(hit["title"], hit["version"]) for hit in client.post(SEARCH, json=params).json()["items"]] == [("公开指引", 2)]
    assert publish(client, public, 1, 2).status_code == 200
    assert [hit["version"] for hit in client.post(SEARCH, json=params).json()["items"]] == [1]
    assert client.post(public + "/archive").status_code == 200
    assert client.post(SEARCH, json=params).json()["items"] == []


def test_backfill_and_vector_outage_keep_keyword_available(hybrid, monkeypatch):
    app, client, state = hybrid
    monkeypatch.delenv("KNOWLEDGE_MILVUS_URL")
    public = add_doc(client, "签收", "联系承运方，核对交接记录。")
    assert publish(client, public, 1, None).status_code == 200
    assert client.post(SEARCH, json={"query": "签收"}).json()["vector_status"] == "disabled"
    monkeypatch.setenv("KNOWLEDGE_MILVUS_URL", "http://milvus")
    with app.state.sessions() as db:
        index = vectors.configured_index()
        assert backfill(db, index) == 1
        assert backfill(db, index) == 1
    assert len(state["rows"]) == 1
    state["fail"] = True
    fallback = client.post(SEARCH, json={"query": "签收"}).json()
    assert fallback["strategy"] == "substring" and fallback["vector_status"] == "unavailable"
    assert fallback["items"][0]["title"] == "签收"
    assert client.post(SEARCH, json={"query": "签收", "mode": "vector"}).status_code == 503
