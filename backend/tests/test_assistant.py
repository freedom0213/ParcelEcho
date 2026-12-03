import json

from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.assistant import service
from app.main import create_app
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
        assert json.loads(reply["answer"])["记录"][0]["节点"] == "城南分拨中心"

        client.post("/api/auth/login", json={"username": "buyer02", "password": DEMO_PASSWORD})
        assert client.post(endpoint, json=question).status_code == 404
        client.post("/api/auth/login", json={"username": "support01", "password": DEMO_PASSWORD})
        assert client.post("/api/assistant/messages", json=question).status_code == 403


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
        assert buyer.get("/api/orders/PE-1001/tickets").json() == []
        submit = f"/api/investigations/{checked['investigation_id']}/ticket"
        first = buyer.post(submit).json()
        assert buyer.post(submit).json() == first
        ticket_id = first["id"]
        detail = f"/api/support/tickets/{ticket_id}"
        resolve = f"/api/tickets/{ticket_id}/confirm-resolution"
        assert buyer.get(detail).status_code == 403
        assert support.get(detail).json()["question"] == question
        assert buyer.post(resolve).status_code == 409
        assert support.post(detail + "/start").json()["status"] == "核实中"
        for outcome, status in [("missing", "核实中"), ("found", "待买家确认")]:
            with app.state.sessions() as db:
                record_station_report(db, ticket_id, outcome)
            report = support.get(detail).json()["events"][-1]
            assert report["kind"] == "station_report"
            assert report["id"] not in [e["id"] for e in buyer.get("/api/orders/PE-1001/tickets").json()[0]["events"]]
            payload = {"report_id": report["id"], "text": f"客服发布 {outcome}"}
            result = support.post(detail + "/feedback", json=payload).json()
            assert result["status"] == status
            assert support.post(detail + "/feedback", json=payload).json() == result
            public = buyer.get("/api/orders/PE-1001/tickets").json()[0]
            assert public["events"][-1]["text"] == payload["text"]
            assert public["events"][-1]["source_report_id"] is None
        buyer.post("/api/auth/login", json={"username": "buyer02", "password": DEMO_PASSWORD})
        assert buyer.post(submit).status_code == 404
        assert buyer.post(resolve).status_code == 404
        buyer.post("/api/auth/login", json={"username": "buyer01", "password": DEMO_PASSWORD})
        closed = buyer.post(resolve).json()
        assert closed["status"] == "已解决"
        assert buyer.post(resolve).json() == closed
        assert support.get(detail).json()["status"] == "已解决"
        assert buyer.get("/api/orders/PE-1001/tracking").json()["order"]["status"] == "驿站代收"
