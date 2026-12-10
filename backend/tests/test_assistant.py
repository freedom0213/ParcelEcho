import json
import re

from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

from app.assistant import service
from app.main import create_app
from conftest import sign_in_as_admin
from demo.seed import DEMO_PASSWORD
from demo.tracking import apply_demo


class EchoTrackingModel(BaseChatModel):
    """通过真实 Agent 工具循环回显查件结果，避免依赖外部模型。"""

    @property
    def _llm_type(self):
        return "test-tracking"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last = messages[-1]
        if isinstance(last, ToolMessage):
            reply = AIMessage(content=last.content)
        else:
            reply = AIMessage(content="", tool_calls=[{
                "name": "query_tracking", "args": {}, "id": "check-tracking",
            }])
        return ChatResult(generations=[ChatGeneration(message=reply)])


def test_assistant_queries_current_order_and_enforces_ownership(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(service, "KEY_FILE", tmp_path / ".env.deepseek")
    monkeypatch.setattr(service, "build_model", lambda _: EchoTrackingModel())
    endpoint = "/api/orders/PE-1001/messages"
    question = {"message": "这单到哪了？"}
    with TestClient(create_app(tmp_path / "assistant.db")) as client:
        assert client.post(endpoint, json=question).status_code == 401
        client.post("/api/auth/login", json={"username": "buyer01", "password": DEMO_PASSWORD})
        reply = client.post(endpoint, json=question).json()
        assert reply["tools"] == ["query_tracking"]
        assert json.loads(reply["answer"])["记录"][0]["节点"] == "上海青浦转运中心（模拟）"

        client.post("/api/auth/login", json={"username": "buyer02", "password": DEMO_PASSWORD})
        assert client.post(endpoint, json=question).status_code == 404
        client.post("/api/auth/login", json={"username": "support01", "password": DEMO_PASSWORD})
        assert client.post("/api/assistant/messages", json=question).status_code == 403


class StreamingTrackingModel(EchoTrackingModel):
    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        if isinstance(messages[-1], ToolMessage):
            for text in ("已查询", "物流记录。"):
                yield ChatGenerationChunk(message=AIMessageChunk(content=text))
        else:
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=[{
                "name": "query_tracking", "args": '{"order_number":"PE-1002"}', "id": "check-tracking", "index": 0,
            }]))


class MultipleTrackingModel(EchoTrackingModel):
    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        if isinstance(messages[-1], ToolMessage):
            yield ChatGenerationChunk(message=AIMessageChunk(content="查件完成。"))
            return
        order_numbers = re.findall(r"PE-\d+", messages[-1].content) or [""]
        yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=[
            {"name": "query_tracking", "args": json.dumps({"order_number": number}),
             "id": f"tracking-{index}", "index": index} for index, number in enumerate(order_numbers)
        ]))


def test_buyer_stream_and_saved_conversation_across_sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(service, "KEY_FILE", tmp_path / ".env.deepseek")
    monkeypatch.setattr(service, "build_model", lambda _: StreamingTrackingModel())
    path = tmp_path / "conversations.db"
    endpoint = "/api/assistant/conversations"

    def login(client, buyer):
        assert client.post("/api/auth/login", json={"username": buyer, "password": DEMO_PASSWORD}).is_success

    with TestClient(create_app(path)) as client:
        login(client, "buyer01")
        saved = client.post(endpoint, json={"order_number": "PE-1001"}).json()
        detail_url = f"{endpoint}/{saved['id']}"
        question = {"message": "请查 PE-1002 到哪了？", "revision": 0}
        response = client.post(detail_url + "/stream", json=question)
        assert response.headers["content-type"].startswith("text/event-stream")
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        assert [event for event in events if event["type"] == "delta"] == [
            {"type": "delta", "text": "已查询"}, {"type": "delta", "text": "物流记录。"},
        ]
        assert [event["activity"]["status"] for event in events if event["type"] == "activity"] == [
            "running", "done", "done",
        ]
        assert events[-1]["type"] == "done"
        assert events[-1]["reply"]["tools"] == ["query_tracking"]
        assert [parcel["number"] for parcel in events[-1]["reply"]["parcels"]] == ["PE-1002"]
        assert events[-1]["reply"]["parcels"][0]["status"] == "待取件"
        assert [entry["status"] for entry in events[-1]["reply"]["activity"]] == ["done", "done"]
        assert client.post(detail_url + "/stream", json=question).status_code == 409
        login(client, "buyer02")
        assert client.get(endpoint).json() == []
        assert client.get(detail_url).status_code == 404
        assert client.post(detail_url + "/stream", json=question).status_code == 404
        assert client.post(endpoint, json={"order_number": "PE-1001"}).status_code == 404

    with TestClient(create_app(path)) as second_browser:
        login(second_browser, "buyer01")
        summary = second_browser.get(endpoint).json()[0]
        assert summary["title"] == "请查 PE-1002 到哪了" and summary["revision"] == 1
        assert summary["updated_at"]
        detail = second_browser.get(detail_url).json()
        assert detail["exchanges"] == [{"question": question["message"], "reply": events[-1]["reply"]}]


def test_round_lookup_scope_survives_order_change_and_conversation_management(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(service, "KEY_FILE", tmp_path / ".env.deepseek")
    monkeypatch.setattr(service, "build_model", lambda _: MultipleTrackingModel())
    with TestClient(create_app(tmp_path / "lookup.db")) as client:
        client.post("/api/auth/login", json={"username": "buyer01", "password": DEMO_PASSWORD})
        endpoint = "/api/assistant/conversations"
        conversation = client.post(endpoint, json={"order_number": "PE-1001"}).json()
        endpoint += f"/{conversation['id']}"

        def send(question, revision):
            response = client.post(endpoint + "/stream", json={"message": question, "revision": revision})
            events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
            assert events[-1]["type"] == "done", response.text
            return events[-1]["reply"]["query_context"]

        for revision, (question, expected) in enumerate([
            ("查 PE-1001", {"PE-1001"}),
            ("查 PE-1002", {"PE-1002"}),
            ("查 PE-1002 和 PE-1003", {"PE-1002", "PE-1003"}),
            ("这单到哪了", {"PE-1001"}),
        ]):
            context = send(question, revision)
            assert context["default_order"]["number"] == "PE-1001"
            assert {order["number"] for order in context["queried_orders"]} == expected
        assert client.patch(endpoint, json={"order_number": "PE-1002"}).json()["order_number"] == "PE-1002"
        assert send("这单到哪了", 4)["queried_orders"][0]["number"] == "PE-1002"
        assert client.patch(endpoint, json={"title": "物流验收"}).json()["title"] == "物流验收"
        detail = client.get(endpoint).json()
        assert detail["exchanges"][1]["reply"]["query_context"]["default_order"]["number"] == "PE-1001"
        assert detail["exchanges"][-1]["reply"]["query_context"]["default_order"]["number"] == "PE-1002"
        client.post("/api/auth/login", json={"username": "buyer02", "password": DEMO_PASSWORD})
        assert client.patch(endpoint, json={"title": "无权改名"}).status_code == 404
        assert client.delete(endpoint).status_code == 404
        client.post("/api/auth/login", json={"username": "buyer01", "password": DEMO_PASSWORD})
        assert client.delete(endpoint).status_code == 204
        assert client.get(endpoint).status_code == 404
        assert client.get("/api/assistant/conversations").json() == []


class SignatureModel(EchoTrackingModel):
    """让主 Agent 调用真实子图，并用测试模型代替外部服务。"""

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if isinstance(messages[-1], ToolMessage):
            return super()._generate(messages, stop, run_manager, **kwargs)
        if messages[0].content.startswith("你是物流调查员"):
            reply = AIMessage(content="已按签收事件核对驿站记录。")
        else:
            reply = AIMessage(content="", tool_calls=[{
                "name": "investigate_signature", "args": {}, "id": "investigate-demo",
            }])
        return ChatResult(generations=[ChatGeneration(message=reply)])


def test_signature_dispute_traces_distinct_results(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(service, "KEY_FILE", tmp_path / ".env.deepseek")
    monkeypatch.setattr(service, "build_model", lambda _: SignatureModel())
    app = create_app(tmp_path / "signature.db")
    with TestClient(app) as client:
        with app.state.sessions() as db, db.begin():
            apply_demo(db, "PE-1001", "advance")
        with app.state.sessions() as db, db.begin():
            apply_demo(db, "PE-1001", "advance")

        client.post("/api/auth/login", json={"username": "buyer01", "password": DEMO_PASSWORD})
        question = {"message": "显示签收了，但我没收到"}
        missing = client.post("/api/orders/PE-1001/messages", json=question).json()
        waiting = client.post("/api/orders/PE-1002/messages", json=question).json()
        assert json.loads(missing["answer"])["待核实"] == "驿站是否实际入库或已取件"
        assert json.loads(waiting["answer"])["凭证"][0]["材料编号"] == "ST-5311-04"
        assert json.loads(waiting["answer"])["运单号"] == "YD-5311"
        assert client.get("/api/support/assistant").status_code == 403

        client.post("/api/auth/login", json={"username": "support01", "password": DEMO_PASSWORD})
        assert client.get("/api/support/assistant").status_code == 403
        sign_in_as_admin(client)
        overview = client.get("/api/support/assistant", params={"number": waiting["investigation_id"]}).json()
        assert overview["model"] == "deepseek-flash"
        assert [step["tool"] for step in overview["runs"][0]["steps"]] == [
            "investigate_signature", "read_signature", "read_station_records", "assess_signature",
            "answer_ready",
        ]
        assert "ST-5311-04" in overview["runs"][0]["steps"][2]["evidence"]
        by_order = client.get("/api/support/assistant", params={"number": "pe-1001"}).json()
        assert [run["number"] for run in by_order["runs"]] == [missing["investigation_id"]]


def test_handoff_lifecycle(tmp_path, monkeypatch):
    from app.tickets.service import record_station_report

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(service, "KEY_FILE", tmp_path / ".env.deepseek")
    monkeypatch.setattr(service, "build_model", lambda _: SignatureModel())
    app = create_app(tmp_path / "handoff.db")
    with TestClient(app) as buyer, TestClient(app) as support:
        for _ in range(2):
            with app.state.sessions() as db, db.begin():
                apply_demo(db, "PE-1001", "advance")
        buyer.post("/api/auth/login", json={"username": "buyer01", "password": DEMO_PASSWORD})
        support.post("/api/auth/login", json={"username": "support01", "password": DEMO_PASSWORD})
        question = "显示签收了，但驿站说没有"
        checked = buyer.post("/api/orders/PE-1001/messages", json={"message": question}).json()
        assert checked["handoff_order"] == "PE-1001"
        assert checked["handoff_preview"]["order"]["number"] == "PE-1001"
        assert checked["handoff_preview"]["summary"] != question
        assert checked["signatures"][0]["station_scan"]
        assert checked["signatures"][0]["station_intake"] is False
        assert buyer.get("/api/orders/PE-1001/tickets").json() == []
        submit = f"/api/investigations/{checked['investigation_id']}/ticket"
        first = buyer.post(submit).json()
        assert buyer.post(submit, json={}).json() == first
        ticket_id = first["id"]
        detail = f"/api/support/tickets/{ticket_id}"
        buyer_list = "/api/buyer/tickets"
        buyer_detail = f"{buyer_list}/{ticket_id}"
        resolve = f"/api/tickets/{ticket_id}/confirm-resolution"
        summary, = buyer.get(buyer_list).json()
        assert summary["id"] == ticket_id
        assert summary["product"] and summary["tracking_number"] == "YD-5308"
        assert summary["updated_at"] and summary["latest_reply"] is None
        assert buyer.get(buyer_list, params={"order": "PE-1001"}).json() == [summary]
        assert buyer.get(buyer_list, params={"order": "PE-1002"}).json() == []
        assert buyer.get(buyer_detail).json()["submitted_question"] == question
        assert support.get(buyer_detail).status_code == 403
        assert buyer.get(detail).status_code == 403
        assert support.get(detail).json()["question"] == question
        related = detail + "/source-investigation"
        assert buyer.get(related).status_code == 403
        assert support.post(detail + "/claim").is_success
        record = support.get(related).json()
        assert record["number"] == checked["investigation_id"]
        assert record["steps"] and all(set(step) == {"tool", "status"} for step in record["steps"])
        assert buyer.post(resolve).status_code == 409
        assert support.post(detail + "/start").json()["status"] == "核实中"
        for outcome, status in [("missing", "待买家补充"), ("found", "待买家确认")]:
            with app.state.sessions() as db:
                record_station_report(db, ticket_id, outcome)
            report = support.get(detail).json()["events"][-1]
            assert report["kind"] == "station_report"
            assert report["id"] not in [e["id"] for e in buyer.get("/api/orders/PE-1001/tickets").json()[0]["events"]]
            assert report["id"] not in [e["id"] for e in buyer.get(buyer_detail).json()["events"]]
            payload = {"report_id": report["id"], "text": f"客服发布 {outcome}", "expected_status": status}
            mismatch = support.post(detail + "/feedback", json={**payload, "expected_status": "核实中"})
            assert mismatch.status_code == 409 and mismatch.json()["detail"]["code"] == "reply_target_changed"
            if outcome == "found":
                payload["request_id"] = "f" * 32
            result = support.post(detail + "/feedback", json=payload).json()
            assert result["status"] == status
            assert support.post(detail + "/feedback", json=payload).json() == result
            public = buyer.get("/api/orders/PE-1001/tickets").json()[0]
            reply = next(event for event in reversed(public["events"]) if event["kind"] == "reply")
            assert reply["text"] == payload["text"]
            assert reply["source_report_id"] is None
            assert buyer.get(buyer_list).json()[0]["latest_reply"] == payload["text"]
            if outcome == "missing":
                assert buyer.post(buyer_detail + "/messages", json={"text": "我可以提供取件时间。"}).status_code == 200
        buyer.post("/api/auth/login", json={"username": "buyer02", "password": DEMO_PASSWORD})
        assert buyer.get(buyer_list).json() == []
        assert buyer.get(buyer_list, params={"order": "PE-1001"}).status_code == 404
        assert buyer.get(buyer_detail).status_code == 404
        assert buyer.post(submit).status_code == 404
        assert buyer.post(resolve).status_code == 404
        buyer.post("/api/auth/login", json={"username": "buyer01", "password": DEMO_PASSWORD})
        closed = buyer.post(resolve).json()
        assert closed["status"] == "已解决"
        assert buyer.post(resolve).json() == closed
        assert buyer.get(buyer_detail).json()["events"] == closed["events"]
        assert buyer.get(buyer_list).json()[0]["status"] == "已解决"
        assert support.get(detail).json()["status"] == "已解决"
        retried = support.post(detail + "/feedback", json=payload).json()
        assert retried["status"] == "已解决"
        assert retried["publication_receipt"] == result["publication_receipt"]
        assert retried["publication_receipt"]["status_after"] == "待买家确认"
        assert len(retried["reply_publications"]) == 2
        assert len([event for event in closed["events"] if event["kind"] == "reply"]) == 2
        assert buyer.get("/api/orders/PE-1001/tracking").json()["order"]["status"] == "待取件"
        investigation = buyer.post("/api/orders/PE-1001/messages", json={"message": question}).json()
        draft_url = f"/api/investigations/{investigation['investigation_id']}/ticket"
        draft = {"title": "驿站未找到包裹", "issue_type": "签收核实", "text": "请核查驿站是否有入库凭证。"}
        drafted = buyer.post(draft_url, json=draft).json()
        saved = buyer.get(f"{buyer_list}/{drafted['id']}").json()
        assert saved["source"] == "AI 客服" and saved["title"] == draft["title"]
        assert saved["events"][-1]["text"] == draft["text"]
        assert buyer.post(draft_url, json=draft).json() == drafted
