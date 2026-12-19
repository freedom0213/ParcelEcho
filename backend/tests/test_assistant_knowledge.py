import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from conftest import sign_in_as_admin
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import SkipValidation
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from app.assistant import knowledge, service, ticket_assistant
from app.assistant.models import InvestigationHandoff, InvestigationRun, SupportInvestigationResult
from app.auth.models import Account
from app.auth.service import COOKIE_NAME
from app.core.migrations import ASSISTANT_CONTEXT_REVISION, SUPPORT_INVESTIGATION_REVISION, revisions
from app.logistics.models import TrackingEvent
from app.logistics.signature import SignatureEvidence
from app.main import create_app
from app.tickets.models import Ticket, TicketCase, TicketEvent
from app.tickets.service import record_station_report
from demo.seed import DEMO_PASSWORD
from demo.tracking import apply_demo

PROMPTS = "/api/support/prompts"
DOCUMENTS = "/api/support/knowledge/documents"
OBSERVABILITY = "/api/support/assistant"
BUYER_SCENE = "buyer_logistics_reply"
SUPPORT_SCENE = "support_ticket_draft"
LEGACY_RUN = "a" * 32


def sign_in(client, username):
    assert client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD}).status_code == 200


def publish_document(client, title, body, audience):
    result = client.post(DOCUMENTS, data={"title": title, "audience": audience},
                         files={"file": ("guide.md", body)})
    assert result.status_code == 201
    doc_id = result.json()["document"]["id"]
    assert client.post(f"{DOCUMENTS}/{doc_id}/versions/1/publish",
                       json={"expected_active_version": None}).status_code == 200
    return doc_id


def publish_style(client, scene, style):
    created = client.post(f"{PROMPTS}/{scene}/versions", json={"content": style})
    assert created.status_code == 201
    version = created.json()["version"]["version"]
    activated = client.post(f"{PROMPTS}/{scene}/activate", json={"version": version, "expected_active_version": 1})
    assert activated.status_code == 200
    return version


def add_ticket(app):
    """准备已进入核实且由测试管理员负责的两张工单。"""
    with app.state.sessions() as db:
        buyer = db.scalars(select(Account).where(Account.username == "buyer01")).one()
        staff = db.scalars(select(Account).where(Account.username == "test-admin")).one()
        db.add(InvestigationRun(number=LEGACY_RUN, order_number="PE-1001", status="完成",
                                started_at="2026-01-01T00:00:00+00:00", elapsed_ms=15, steps=[]))
        ticket = Ticket(order_number="PE-1001", status="核实中", assignee_id=staff.id)
        other_ticket = Ticket(order_number="PE-1002", status="核实中", assignee_id=staff.id)
        db.add_all([ticket, other_ticket])
        db.flush()
        db.add(InvestigationHandoff(
            number=LEGACY_RUN, buyer_id=buyer.id, order_number=ticket.order_number,
            question="显示驿站代收了但没收到。",
            evidence={
                "运单号": "YD-TEST", "签收": {"status": "驿站代收", "location": "星河驿站"},
                "凭证": [], "待核实": "是否实际入库", "调查摘要": "此摘要不是独立证据",
            },
        ))
        db.flush()
        db.add(TicketCase(ticket_id=ticket.id, investigation_id=LEGACY_RUN))
        db.commit()
        record_station_report(db, ticket.id, "missing")
        record_station_report(db, ticket.id, "found")
        record_station_report(db, other_ticket.id, "missing")
        first_report, last_report, other_report = db.scalars(
            select(TicketEvent.id).where(TicketEvent.kind == "station_report").order_by(TicketEvent.id)
        )
        return ticket.id, first_report, last_report, other_report


def read_context(client, number):
    result = client.get(OBSERVABILITY, params={"number": number})
    assert result.status_code == 200
    return result.json()["runs"][0]["context"]


@pytest.fixture
def clients(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "model_key", lambda: "test-key")
    app = create_app(tmp_path / "assistant-knowledge.db")
    with TestClient(app) as support, TestClient(app) as buyer:
        sign_in_as_admin(support)
        sign_in(buyer, "buyer01")
        yield app, support, buyer


def test_ticket_draft_uses_active_style_and_selected_evidence_without_publishing(clients, monkeypatch):
    app, support, buyer = clients
    doc_id = publish_document(support, "驿站代收处理", "# 驿站代收\n\n内部流程：先复核交接记录。", "support_internal")
    style = "先陈述已核实事实，再给出下一步。"
    version = publish_style(support, SUPPORT_SCENE, style)
    assert support.post(f"{PROMPTS}/{SUPPORT_SCENE}/versions", json={"content": "未发布风格"}).status_code == 201
    ticket_id, first_report, last_report, other_report = add_ticket(app)
    detail = f"/api/support/tickets/{ticket_id}"
    endpoint = detail + "/assistant"
    seen = []

    def invoke(messages):
        seen.append((messages[0][1], json.loads(messages[1][1])))
        return SimpleNamespace(text=json.dumps({"review": "再核对快递交接记录。", "draft": "核实暂未找到，需继续核对交接。"}))

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    request = {"message": "按驿站代收流程写回复", "report_id": first_report}
    assert buyer.post(endpoint, json=request).status_code == 403
    assert support.post(endpoint, json={**request, "report_id": other_report}).status_code == 404
    assert support.post("/api/support/tickets/99999/assistant", json=request).status_code == 404
    assert seen == []

    public_before = buyer.get("/api/orders/PE-1001/tickets").json()
    ticket_before = support.get(detail).json()
    result = support.post(endpoint, json=request)
    assert result.status_code == 200
    reply = result.json()
    assert reply["ticket_id"] == ticket_id and reply["report_id"] == first_report
    assert reply["review"] == "再核对快递交接记录。" and reply["latest_event_id"] == last_report
    assert reply["prompt_version"] == version and reply["draft"] == "核实暂未找到，需继续核对交接。"
    assert [item["document_id"] for item in reply["sources"]] == [doc_id]
    rules, payload = seen[0]
    assert "具体工单事实只能来自" in rules
    assert "工单只支持文字留言" in rules and "不要索取取件码" in rules
    assert "补充文字留言" in payload["发布后买家可用的操作"]
    assert "结单" not in payload["发布后买家可用的操作"]
    assert "调查摘要" not in payload["证据"]
    assert payload["证据"]["签收"]["status"] == "驿站代收"
    assert payload["驿站反馈"]["outcome"] == "missing"
    assert payload["风格偏好"] == style
    assert payload["通用处理资料"][0]["内容"] == "内部流程：先复核交接记录。"
    assert support.get(detail).json() == ticket_before
    assert buyer.get("/api/orders/PE-1001/tickets").json() == public_before

    context = read_context(support, reply["investigation_id"])
    assert context["knowledge_status"] == "matched" and context["sources"] == reply["sources"]
    assert context["knowledge_elapsed_ms"] >= 0 and context["ticket_id"] == ticket_id
    assert context["prompt_key"] == SUPPORT_SCENE and context["prompt_version"] == version
    assert read_context(support, LEGACY_RUN) is None
    assert support.post(endpoint, json={"message": "准备回复"}).json()["report_id"] == last_report
    direct = support.post(endpoint, json={"message": "直接关闭说明", "reply_action": "close"})
    assert direct.json()["report_id"] is None
    assert seen[-1][1]["当前回复方式"] == "说明原因并关闭工单"
    assert "申请重新开启" in seen[-1][1]["发布后买家可用的操作"]


def test_buyer_followup_moves_ticket_to_support_and_informs_editable_draft(clients, monkeypatch):
    _, support, buyer = clients
    created = buyer.post("/api/buyer/tickets", json={
        "order_number": "PE-1001", "title": "外箱破损", "issue_type": "包裹破损", "text": "外箱有破损。",
    }).json()
    buyer_path = f"/api/buyer/tickets/{created['id']}"
    detail = f"/api/support/tickets/{created['id']}"

    def queue_row():
        return next(row for row in support.get("/api/support/tickets").json() if row["id"] == created["id"])

    assert support.post(detail + "/claim").is_success
    assert support.post(detail + "/start").status_code == 200
    assert queue_row()["latest_event_kind"] == "started"
    assert support.post(detail + "/messages", json={"action": "reply", "text": "请补充破损位置。"}).status_code == 200
    assert queue_row()["status"] == "待买家补充"
    updated = buyer.post(buyer_path + "/messages", json={"text": "外箱右上角破损。"}).json()
    latest = updated["events"][-1]
    row = queue_row()
    assert row["status"] == "核实中" and row["latest_event_kind"] == "buyer_message"
    assert row["latest_event_id"] == latest["id"] and row["latest_event_at"] == latest["occurred_at"]

    def invoke(messages):
        payload = json.loads(messages[1][1])
        assert payload["买家最新补充或重开说明"] == "外箱右上角破损。"
        assert payload["近期往来"][-2] == {"类型": "reply", "内容": "请补充破损位置。"}
        assert payload["当前回复方式"] == "回复并请买家补充"
        assert payload["驿站反馈"] is None
        return SimpleNamespace(text='{"review":"还缺商品情况。","draft":"请说明商品是否受损。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    result = support.post(detail + "/assistant", json={"message": "准备回复", "reply_action": "reply"})
    assert result.status_code == 200
    assert result.json()["latest_event_id"] == latest["id"] and result.json()["report_id"] is None
    assert buyer.get(buyer_path).json() == updated
    edited = "您好，请补充商品是否受损。"
    assert support.post(detail + "/messages", json={"action": "reply", "text": edited}).status_code == 200
    visible = buyer.get(buyer_path).json()
    assert visible["status"] == "待买家补充" and visible["events"][-1]["text"] == edited
    assert queue_row()["latest_event_kind"] == "reply"


def test_support_evidence_review_uses_live_ticket_order_and_keeps_reports_private(clients, monkeypatch):
    """核对签收证据的读取范围、处理分支及公开权限。"""
    app, support, buyer = clients

    def create_ticket(order, issue_type="签收核实"):
        response = buyer.post("/api/buyer/tickets", json={
            "order_number": order, "title": "核对包裹", "issue_type": issue_type, "text": "我没有找到包裹。",
        })
        assert response.status_code == 201
        ticket_id = response.json()["id"]
        assert support.post(f"/api/support/tickets/{ticket_id}/claim").is_success
        return ticket_id, f"/api/support/tickets/{ticket_id}"

    with app.state.sessions() as db:
        for _ in range(2):
            apply_demo(db, "PE-1001", "advance")
            db.commit()

    _, intake = create_ticket("PE-1002")
    missing_id, missing = create_ticket("PE-1001")
    _, ordinary = create_ticket("PE-1001", "订单问题")
    assert buyer.get(missing + "/evidence").status_code == 403
    assert support.get(ordinary + "/evidence").status_code == 422
    assert support.get("/api/support/tickets/99999/evidence").status_code == 404

    def review(path):
        response = support.get(path + "/evidence")
        assert response.status_code == 200
        return response.json()

    with monkeypatch.context() as offline:
        offline.setattr(service, "model_key", lambda: "")
        receipt = review(intake)
        missing_review = review(missing)
    assert receipt["next_step"] == "complete" and receipt["station_report"] is None
    assert {item["类型"] for item in receipt["evidence"]} == {"station_intake"}
    assert missing_review["next_step"] == "reply" and missing_review["evidence"] == []
    assert "尚未查到对应的驿站入库或取件凭证" in missing_review["pending"]
    assert missing_review["latest_scan"]["status"] == "驿站代收"
    assert missing_review["tracking_number"] != receipt["tracking_number"]

    assert support.post(missing + "/start").status_code == 200
    with app.state.sessions() as db:
        record_station_report(db, missing_id, "found")
    buyer_path = f"/api/buyer/tickets/{missing_id}"
    public_before = buyer.get(buyer_path).json()
    found = review(missing)
    assert found["next_step"] == "complete" and "领取" in found["recommendation"]
    assert "B-03" in found["station_report"]["text"] and not found["evidence"]
    assert buyer.get(buyer_path).json() == public_before

    def invoke(messages):
        payload = json.loads(messages[1][1])
        assert payload["证据"]["签收"]["sequence"] == found["signature"]["sequence"]
        assert payload["证据"]["最新物流"]["status"] == "驿站代收"
        assert payload["驿站反馈"]["id"] == found["station_report"]["id"]
        return SimpleNamespace(text='{"review":"待确认领取。","draft":"请到驿站 B-03 货架核对领取。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    drafted = support.post(missing + "/assistant", json={
        "message": "按核实结果回复", "report_id": found["station_report"]["id"], "use_current_evidence": True,
    })
    assert drafted.status_code == 200 and drafted.json()["latest_event_id"] == found["latest_event_id"]
    assert buyer.get(buyer_path).json() == public_before


def test_tracking_review_distinguishes_exception_from_scan_gap_and_publishes_progress(clients, monkeypatch):
    app, support, buyer = clients
    now = datetime.now(timezone.utc)
    with app.state.sessions() as db:
        for order, ages in {"PE-1005": (6, 10), "PE-1001": (60, 80), "PE-1003": (3, 8)}.items():
            scans = db.scalars(select(TrackingEvent).where(TrackingEvent.order_number == order)
                               .order_by(TrackingEvent.occurred_at.desc())).all()
            for index, scan in enumerate(scans):
                hours = ages[index] if index < len(ages) else ages[-1] + index
                scan.occurred_at = (now - timedelta(hours=hours)).isoformat()
        db.commit()

    def review(order):
        response = buyer.post("/api/buyer/tickets", json={
            "order_number": order, "issue_type": "物流异常", "title": "物流未更新", "text": "请核实当前物流进度。",
        })
        assert response.status_code == 201
        ticket_id = response.json()["id"]
        staff = f"/api/support/tickets/{ticket_id}"
        assert support.post(staff + "/claim").is_success
        response = support.get(staff + "/evidence")
        assert response.status_code == 200
        return ticket_id, staff, response.json()

    _, _, abnormal = review("PE-1005")
    ticket_id, staff, stalled = review("PE-1001")
    _, _, normal = review("PE-1003")
    _, _, delivered = review("PE-1004")
    assert abnormal["latest_scan"]["status"] == "运输异常" and "后续处置" in abnormal["pending"]
    assert abnormal["scan_gap_hours"] == 6 and abnormal["previous_scan"]["status"] == "运输中"
    assert stalled["latest_scan"]["status"] == "运输中" and "至少 48 小时" in stalled["pending"]
    assert stalled["scan_gap_hours"] == 60 and stalled["signature"] is None
    assert normal["scan_gap_hours"] == 3 and "下一节点尚无记录" in normal["pending"]
    assert delivered["latest_scan"]["status"] == "已签收" and "小时" not in delivered["pending"]
    assert all(item["next_step"] == "progress" for item in (abnormal, stalled, normal, delivered))

    def invoke(messages):
        prompt, payload = messages[0][1], json.loads(messages[1][1])
        assert "不能声称已联系承运方" in prompt
        assert "避免写成正在联系或已经发起核查" in prompt
        assert payload["证据"]["距最近扫描小时数"] == 60
        assert payload["证据"]["最新物流"]["sequence"] == stalled["latest_scan"]["sequence"]
        assert "只同步已经查到的进展" in payload["发布后买家可用的操作"]
        return SimpleNamespace(text='{"review":"向承运方核对交接。","draft":"最近扫描显示包裹在运输中，我们会继续核实。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    assert support.post(staff + "/start").status_code == 200
    result = support.post(staff + "/assistant", json={
        "message": "按目前记录同步物流进展", "reply_action": "progress", "use_current_evidence": True,
    })
    assert result.status_code == 200
    body = {"action": "progress", "text": result.json()["draft"]}
    first = support.post(staff + "/messages", json=body)
    assert first.status_code == 200 and first.json()["status"] == "核实中"
    assert support.post(staff + "/messages", json=body).json() == first.json()
    visible = buyer.get(f"/api/buyer/tickets/{ticket_id}").json()
    assert visible["status"] == "核实中" and visible["latest_reply"] == body["text"]
    assert visible["unread_reply"] and visible["events"][-1]["kind"] == "reply"


def test_damage_review_updates_after_buyer_supplies_details(clients, monkeypatch):
    """覆盖破损初次核对、买家补充以及客服继续核实的跨端流程。"""
    _, support, buyer = clients
    original = "外包装右上角破损。"
    extra = "今天拆箱时看到杯口缺了一角。"
    created = buyer.post("/api/buyer/tickets", json={
        "order_number": "PE-1004", "title": "包裹有破损", "issue_type": "包裹破损", "text": original,
    })
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    staff, public = f"/api/support/tickets/{ticket_id}", f"/api/buyer/tickets/{ticket_id}"
    assert buyer.get(staff + "/evidence").status_code == 403
    assert support.post(staff + "/claim").is_success
    assert support.post(staff + "/start").status_code == 200

    before = buyer.get(public).json()
    first_review = support.get(staff + "/evidence").json()
    assert first_review["next_step"] == "reply"
    assert first_review["latest_scan"]["status"] == "已签收"
    assert first_review["evidence"] == [] and first_review["signature"] is None
    assert [item["text"] for item in first_review["buyer_statements"]] == [original]
    assert buyer.get(public).json() == before

    seen = []

    def invoke(messages):
        """记录模型接收到的材料，用确定回复隔离外部服务。"""
        prompt, payload = messages[0][1], json.loads(messages[1][1])
        assert "无法判定破损责任" in prompt
        assert payload["证据"]["最新物流"]["status"] == "已签收"
        assert payload["买家原话"] == original
        if payload["当前回复方式"] == "回复并请买家补充":
            assert "只问尚未明确且需要核实的细节" in prompt
        else:
            assert "仍需核实的细节只写在 review" in prompt
            assert "只问尚未明确且需要核实的细节" not in prompt
        seen.append(payload)
        return SimpleNamespace(text='{"review":"待客服核实商品情况。","draft":"您的破损说明已记录。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    assist = {"message": "根据破损核对结果准备回复", "use_current_evidence": True}
    assert support.post(staff + "/assistant", json={**assist, "reply_action": "reply"}).status_code == 200
    assert "初次描述" in seen[-1]["证据"]["待核实"]
    assert support.post(staff + "/messages", json={"action": "reply", "text": "请说明商品是否有破损。"}).status_code == 200
    supplemented = buyer.post(public + "/messages", json={"text": extra}).json()
    assert supplemented["status"] == "核实中"

    followup = support.get(staff + "/evidence").json()
    assert followup["next_step"] == "progress" and "已收到买家补充" in followup["pending"]
    assert followup["latest_event_id"] != first_review["latest_event_id"]
    assert [item["text"] for item in followup["buyer_statements"]] == [original, extra]
    result = support.post(staff + "/assistant", json={**assist, "reply_action": "progress"})
    assert result.status_code == 200 and seen[-1]["买家最新补充或重开说明"] == extra
    assert buyer.get(public).json() == supplemented

    published = support.post(staff + "/messages", json={"action": "progress", "text": result.json()["draft"]})
    assert published.json()["status"] == "核实中"
    assert buyer.get(public).json()["latest_reply"] == result.json()["draft"]


@pytest.mark.parametrize("use_report", [False, True], ids=["tracking-scan", "signature-evidence"])
def test_changed_evidence_blocks_publication_until_reviewed(clients, monkeypatch, use_report):
    """验证直接回复和驿站反馈都在发布前核对证据，并允许复核后保留编辑稿。"""
    app, support, buyer = clients
    if use_report:
        ticket_id, _, report_id, _ = add_ticket(app)
        order = "PE-1001"
        request = {"report_id": report_id}
        endpoint = "feedback"
    else:
        order = "PE-1005"
        created = buyer.post("/api/buyer/tickets", json={
            "order_number": order, "issue_type": "物流异常", "title": "物流异常", "text": "请核对最新进度。",
        })
        assert created.status_code == 201
        ticket_id = created.json()["id"]
        assert support.post(f"/api/support/tickets/{ticket_id}/claim").is_success
        assert support.post(f"/api/support/tickets/{ticket_id}/start").status_code == 200
        request = {"reply_action": "progress"}
        endpoint = "messages"

    def invoke(messages):
        """返回可编辑的固定草稿，隔离外部模型。"""
        return SimpleNamespace(text='{"review":"等待客服复核。","draft":"这是草稿。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    detail = f"/api/support/tickets/{ticket_id}"
    public = f"/api/buyer/tickets/{ticket_id}"
    initial_version = support.get(detail + "/evidence").json()["evidence_version"]
    draft_body = {**request, "message": "起草回复", "use_current_evidence": True, "evidence_version": initial_version}
    draft = support.post(detail + "/assistant", json=draft_body)
    assert draft.status_code == 200 and draft.json()["evidence_version"] == initial_version
    previous = buyer.get(public).json()

    # 同一个订单的证据变化可发生在没有写入任何工单事件的情况下。
    with app.state.sessions() as db:
        if use_report:
            db.add(SignatureEvidence(order_number=order, scan_sequence=4, kind="station_intake",
                                     evidence_id="NEW-STATION-REPORT", location="驿站", summary="补登记入库凭证。"))
        else:
            db.add(TrackingEvent(order_number=order, sequence=800, occurred_at=datetime.now(timezone.utc).isoformat(),
                                 status="派送中", location="配送站", source="配送扫描", description="开始派送。"))
        db.commit()
    current = support.get(detail + "/evidence").json()
    assert current["latest_event_id"] == draft.json()["latest_event_id"]
    assert current["evidence_version"] != initial_version

    publish_body = {"text": "客服编辑并核对后的回复。", "evidence_version": initial_version}
    publish_body.update(request if use_report else {"action": "progress"})
    for rejected in (support.post(detail + "/assistant", json=draft_body),
                     support.post(f"{detail}/{endpoint}", json=publish_body)):
        assert rejected.status_code == 409 and rejected.json()["detail"]["code"] == "ticket_evidence_changed"
    assert buyer.get(public).json() == previous

    published = support.post(f"{detail}/{endpoint}", json={**publish_body, "evidence_version": current["evidence_version"]})
    assert published.status_code == 200
    assert buyer.get(public).json()["latest_reply"] == publish_body["text"]


class FakeSupportInvestigationModel(BaseChatModel):
    """根据输入的签收扫描模拟模型选择工具，供工单调查接口测试。"""

    without_tools: bool = False

    @property
    def _llm_type(self):
        """返回测试模型在 LangChain 中的标识。"""
        return "support-investigation-test"

    def bind_tools(self, tools, **kwargs):
        """接收工具绑定，以便真实 Agent 图执行模型请求的调用。"""
        assert {tool.name for tool in tools} == {
            "read_station_records", "read_delivery_proof", "read_station_feedback", "SignatureAssessment",
        }
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        """首轮根据运单扫描选择补查，拿到工具结果后给出测试结论。"""
        last = messages[-1]
        payload = {} if isinstance(last, ToolMessage) else json.loads(last.content)
        if "可选任务" in payload:
            choices = payload["可选任务"]
            name = "knowledge" if "处理流程" in payload["客服问题"] and "knowledge" in choices else choices[0]
            answer = AIMessage(content=json.dumps({"next_agent": name, "task": "核对材料", "reason": "测试"}))
        elif "include_draft" in payload:
            answer = AIMessage(content=json.dumps({
                "confirmed": "已有物流扫描。", "pending": "核实实际收件情况。", "recommendation": "由客服判断下一步。",
            }))
        elif isinstance(last, ToolMessage) or self.without_tools:
            answer = AIMessage(content="", tool_calls=[{
                "name": "SignatureAssessment", "id": "assessment",
                "args": {"confirmed": "已有物流扫描。", "pending": "核实实际收件情况。", "recommendation": "由客服判断下一步。"},
            }])
        else:
            scan = payload["签收扫描"]
            station = scan["status"] == "驿站代收"
            tools = ["read_station_records" if station else "read_delivery_proof"]
            if station and payload["工单有驿站反馈"]:
                tools.append("read_station_feedback")
            calls = [
                {"name": name, "args": {}, "id": name} for name in tools
            ]
            answer = AIMessage(content="", tool_calls=calls)
        return ChatResult(generations=[ChatGeneration(message=answer)])


def test_support_agent_routes_read_only_signature_investigation(clients, monkeypatch):
    """覆盖待取、材料缺失、驿站后续反馈和上门凭证，以及本单权限和人工发布边界。"""
    app, support, buyer = clients
    monkeypatch.setattr(service, "build_model", lambda key: FakeSupportInvestigationModel())
    with app.state.sessions() as db:
        for _ in range(2):
            apply_demo(db, "PE-1001", "advance")
            db.commit()

    def make_ticket(order, kind="签收核实"):
        """通过买家入口创建可调查的工单。"""
        response = buyer.post("/api/buyer/tickets", json={
            "order_number": order, "title": "核对签收", "issue_type": kind, "text": "显示已签收但没收到。",
        })
        assert response.status_code == 201
        ticket_id = response.json()["id"]
        assert support.post(f"/api/support/tickets/{ticket_id}/claim").is_success
        return ticket_id

    def investigate(ticket_id, question=""):
        """验证调查有真实追踪记录，且买家端公开状态和消息保持一致。"""
        path = f"/api/support/tickets/{ticket_id}"
        before = buyer.get(f"/api/buyer/tickets/{ticket_id}").json()
        version = support.get(path).json()["evidence_version"]
        response = support.post(path + "/assistant/investigate", json={"evidence_version": version, "question": question})
        assert response.status_code == 200, response.text
        assert buyer.get(f"/api/buyer/tickets/{ticket_id}").json() == before
        item = response.json()
        assert item["evidence_version"] == version
        assert item["steps"][0]["tool"] == "read_signature"
        assert read_context(support, item["investigation_id"])["ticket_id"] == ticket_id
        if question:
            assert [source["title"] for source in item["sources"]] == ["驿站代收处理流程"]
        return {step["tool"]: step["evidence"] for step in item["steps"]}

    receipt = make_ticket("PE-1002")
    missing = make_ticket("PE-1001")
    door = make_ticket("PE-1004")
    ordinary = make_ticket("PE-1001", "物流异常")
    assert buyer.post(f"/api/support/tickets/{receipt}/assistant/investigate", json={}).status_code == 403
    assert support.post(f"/api/support/tickets/{ordinary}/assistant/investigate", json={}).status_code == 422
    assert support.post("/api/support/tickets/99999/assistant/investigate", json={}).status_code == 404

    steps = investigate(receipt)
    assert "ST-5311-04" in steps["read_station_records"] and "read_delivery_proof" not in steps
    publish_document(support, "驿站代收处理流程", "驿站代收需要核对入库和取件记录。", "support_internal")
    assert "search_ticket_knowledge" in investigate(receipt, "请同时核对驿站代收处理流程。")
    assert investigate(missing)["read_station_records"] == "未查到对应凭证"
    door_steps = investigate(door)
    assert "read_delivery_proof" in door_steps and "read_station_records" not in door_steps

    assert support.post(f"/api/support/tickets/{missing}/start").status_code == 200
    with app.state.sessions() as db:
        record_station_report(db, missing, "found")
    steps = investigate(missing)
    assert steps["read_station_records"] == "未查到对应凭证" and "B-03" in steps["read_station_feedback"]

    monkeypatch.setattr(service, "build_model", lambda key: FakeSupportInvestigationModel(without_tools=True))
    skipped = support.post(f"/api/support/tickets/{receipt}/assistant/investigate", json={})
    assert skipped.status_code == 502 and "未查全" in skipped.json()["detail"]


def test_saved_signature_investigation_can_supply_current_facts_to_draft(clients, monkeypatch):
    """验证回看、同单复用、读写权限以及起草期间收到新扫描的情况。"""
    app, support, buyer = clients

    def create_ticket():
        """创建同一运单上的独立工单，验证证据不能跨单复用。"""
        response = buyer.post("/api/buyer/tickets", json={
            "order_number": "PE-1002", "title": "签收调查", "issue_type": "签收核实", "text": "显示签收却没有收到。",
        })
        assert response.status_code == 201
        ticket_id = response.json()["id"]
        assert support.post(f"/api/support/tickets/{ticket_id}/claim").is_success
        return ticket_id

    ticket_id, other_id = create_ticket(), create_ticket()
    staff = f"/api/support/tickets/{ticket_id}/assistant"
    other = f"/api/support/tickets/{other_id}/assistant"
    public = f"/api/buyer/tickets/{ticket_id}"
    investigation = staff + "/investigate"
    assert support.post(f"/api/support/tickets/{ticket_id}/start").status_code == 200
    monkeypatch.setattr(service, "build_model", lambda key: FakeSupportInvestigationModel())
    first = support.post(investigation, json={}).json()
    latest = support.post(investigation, json={}).json()
    source_id = latest["investigation_id"]
    assert support.get(investigation).json() == latest
    assert support.get(investigation, params={"investigation_id": first["investigation_id"]}).json() == first
    assert buyer.get(investigation).status_code == 403
    assert support.get(other + "/investigate", params={"investigation_id": source_id}).status_code == 404
    draft_request = {"message": "按调查结果回复", "reply_action": "complete", "source_investigation_id": source_id}
    assert support.post(other, json=draft_request).status_code == 404
    assert buyer.post(staff, json=draft_request).status_code == 403

    def no_duplicate_query(*_):
        """确保草稿使用保存的原始证据，即使同时传入旧的核对选项。"""
        pytest.fail("起草时重复查询了物流或签收证据")

    monkeypatch.setattr(ticket_assistant, "read_current_ticket_evidence", no_duplicate_query)
    before = buyer.get(public).json()

    def invoke(messages):
        """检查模型收到调查证据与独立的参考结论。"""
        payload = json.loads(messages[1][1])
        assert payload["证据"]["签收"]["status"] == "驿站代收"
        assert payload["证据"]["凭证"][0]["材料编号"] == "ST-5311-04"
        assert payload["证据"]["已查凭证类型"] == ["station_intake", "pickup"]
        assert payload["关联签收调查"]["编号"] == source_id
        assert "已查到的事实" not in payload["证据"]
        assert "问题解决后确认结单" in payload["发布后买家可用的操作"]
        assert "点击「确认已解决」" in payload["发布后买家可用的操作"]
        return SimpleNamespace(text='{"review":"尚无取件记录。","draft":"已登记入库，请到驿站核对领取。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    drafted = support.post(staff, json={**draft_request, "use_current_evidence": True})
    assert drafted.status_code == 200
    reply = drafted.json()
    assert reply["source_investigation_id"] == source_id and reply["reply_action"] == "complete"
    assert reply["evidence_version"] == latest["evidence_version"]
    assert buyer.get(public).json() == before
    assert support.post(staff, json={**draft_request, "source_investigation_id": reply["investigation_id"]}).status_code == 404

    def invoke_with_new_scan(messages):
        """模拟一次起草尚未完成时，承运方写入新的取件扫描。"""
        reply = invoke(messages)
        with app.state.sessions() as db:
            apply_demo(db, "PE-1002", "advance")
            db.commit()
        return reply

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke_with_new_scan))
    stale = support.post(staff, json=draft_request)
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "ticket_evidence_changed"
    assert support.post(staff, json=draft_request).status_code == 409
    past = support.get(investigation).json()
    assert past["investigation_id"] == source_id and not past["is_current"]
    after = buyer.get(public).json()
    assert after["events"] == before["events"] and after["status"] == before["status"]


def test_saved_investigation_selects_only_its_station_feedback(clients, monkeypatch):
    """保存调查实际读取的那条驿站记录，起草时拒绝未核对的其他报告。"""
    app, support, _ = clients
    ticket_id, previous_report, latest_report, _ = add_ticket(app)
    with app.state.sessions() as db:
        for _ in range(2):
            apply_demo(db, "PE-1001", "advance")
            db.commit()
    staff = f"/api/support/tickets/{ticket_id}/assistant"
    monkeypatch.setattr(service, "build_model", lambda key: FakeSupportInvestigationModel())
    investigation = support.post(staff + "/investigate", json={})
    assert investigation.status_code == 200
    request = {"message": "按驿站反馈起草", "source_investigation_id": investigation.json()["investigation_id"]}
    assert support.post(staff, json={**request, "report_id": previous_report}).status_code == 422

    def invoke(messages):
        """核对建议所依据的驿站反馈及买家下一步操作。"""
        payload = json.loads(messages[1][1])
        assert payload["驿站反馈"]["id"] == latest_report
        assert "B-03" in payload["驿站反馈"]["text"]
        return SimpleNamespace(text='{"review":"驿站已反馈找到。","draft":"请前往驿站核对领取。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    result = support.post(staff, json=request)
    assert result.status_code == 200
    assert result.json()["report_id"] == latest_report and result.json()["reply_action"] == "complete"


def test_internal_verification_notes_are_private_and_reused_in_drafts(clients, monkeypatch):
    """核对内部记录的权限、买家可见边界及草稿使用的证据版本。"""
    _, support, buyer = clients
    ticket = buyer.post("/api/buyer/tickets", json={
        "order_number": "PE-1002", "title": "核实签收", "issue_type": "签收核实", "text": "显示签收却没收到。",
    }).json()
    ticket_id = ticket["id"]
    support_path, buyer_path = f"/api/support/tickets/{ticket_id}", f"/api/buyer/tickets/{ticket_id}"
    endpoint = support_path + "/verification-notes"
    note = {"source": "驿站值班人员", "findings": "驿站反馈包裹在指定货架。", "follow_up": "明天复核取件登记。"}
    assert buyer.post(endpoint, json=note).status_code == 403
    assert support.post(endpoint, json=note).status_code == 409
    assert support.post(support_path + "/claim").is_success
    assert support.post(support_path + "/start").status_code == 200
    current = support.get(support_path).json()
    visible_before = {
        path: buyer.get(path).json() for path in (
            buyer_path, "/api/buyer/tickets", "/api/orders/PE-1002/tickets", "/api/buyer/ticket-notifications",
        )
    }
    queue_before = support.get("/api/support/tickets").json()
    assert support.post(endpoint, json={**note, "findings": " "}).status_code == 422
    saved = support.post(endpoint, json=note)
    assert saved.status_code == 200
    updated = saved.json()
    entry = updated["events"][-1]
    assert entry["kind"] == "verification_note" and all(value in entry["text"] for value in note.values())
    assert updated["status"] == "核实中" and updated["evidence_version"] != current["evidence_version"]
    assert support.post(endpoint, json=note).json() == updated
    assert support.get(support_path).json() == updated
    assert support.get("/api/support/tickets").json() == [
        {**row, "pending_follow_up_count": int(row["id"] == ticket_id)} for row in queue_before
    ]
    assert {path: buyer.get(path).json() for path in visible_before} == visible_before
    assert buyer.post(buyer_path + "/read", json={"event_id": entry["id"]}).status_code == 404
    stale = support.post(support_path + "/messages", json={
        "action": "progress", "text": "这是旧稿。", "evidence_version": current["evidence_version"],
    })
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "ticket_evidence_changed"

    def invoke(messages):
        """确认原始记录仅作为内部起草资料并保留相应输出约束。"""
        assert "不引用内部人名" in messages[0][1]
        payload = json.loads(messages[1][1])
        assert payload["客服内部核实记录"] == [{"记录": entry["text"], "时间": entry["occurred_at"]}]
        return SimpleNamespace(text='{"review":"仍需复核取件登记。","draft":"驿站反馈包裹仍在站内，我们会继续核实。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    draft = support.post(support_path + "/assistant", json={"message": "同步进展", "reply_action": "progress"})
    assert draft.status_code == 200 and draft.json()["evidence_version"] == updated["evidence_version"]
    public_reply = draft.json()["draft"]
    assert support.post(support_path + "/messages", json={
        "action": "progress", "text": public_reply, "evidence_version": updated["evidence_version"],
    }).status_code == 200
    view = buyer.get(buyer_path).json()
    assert view["latest_reply"] == public_reply
    assert all(event["kind"] != "verification_note" for event in view["events"])

    completion = endpoint + f"/{entry['id']}/complete"
    result = {"text": "驿站复核后确认，包裹仍在柜台，可正常领取。"}
    assert buyer.post(completion, json=result).status_code == 403
    assert support.post(completion, json={"text": " "}).status_code == 422
    before_completion = support.get(support_path).json()
    completed = support.post(completion, json=result).json()
    assert completed["pending_follow_up_ids"] == []
    assert completed["status"] == before_completion["status"]
    assert completed["evidence_version"] != before_completion["evidence_version"]
    saved_result = completed["events"][-1]
    assert saved_result["kind"] == "verification_follow_up_result"
    assert saved_result["source_report_id"] == entry["id"] and saved_result["text"] == result["text"]
    assert next(event for event in completed["events"] if event["id"] == entry["id"])["text"] == entry["text"]
    assert support.post(completion, json=result).json() == completed
    assert support.post(completion, json={"text": "不同的结果"}).status_code == 409
    assert buyer.get(buyer_path).json() == view
    assert buyer.post(buyer_path + "/read", json={"event_id": saved_result["id"]}).status_code == 404
    queue_after = support.get("/api/support/tickets").json()
    row = next(row for row in queue_after if row["id"] == ticket_id)
    assert row["pending_follow_up_count"] == 0 and row["latest_event_id"] != saved_result["id"]

    def invoke_after_follow_up(messages):
        """确认 AI 同时收到原记录和实际跟进结果。"""
        payload = json.loads(messages[1][1])
        assert payload["客服内部核实记录"] == [{
            "记录": entry["text"], "时间": entry["occurred_at"], "跟进状态": "已跟进",
            "跟进结果": result["text"], "跟进时间": saved_result["occurred_at"],
        }]
        return SimpleNamespace(text='{"review":"驿站已复核。","draft":"驿站反馈包裹仍在柜台，可到站领取。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke_after_follow_up))
    new_draft = support.post(support_path + "/assistant", json={"message": "同步进展", "reply_action": "progress"})
    assert new_draft.is_success and "柜台" in new_draft.json()["draft"]


def test_verification_follow_up_tracks_each_note_and_reads_legacy_records(clients):
    """逐条完成跟进，并确保旧待办、普通记录和已关闭工单分别处理。"""
    app, support, buyer = clients
    ticket_id = buyer.post("/api/buyer/tickets", json={
        "order_number": "PE-1002", "title": "核对承运交接", "issue_type": "物流异常", "text": "包裹未更新。",
    }).json()["id"]
    path = f"/api/support/tickets/{ticket_id}"
    assert support.post(path + "/claim").is_success
    assert support.post(path + "/start").is_success
    endpoint = path + "/verification-notes"
    note = {"source": "驿站", "findings": "驿站反馈无入库。", "follow_up": "联系承运方"}
    legacy = support.post(endpoint, json=note).json()["events"][-1]["id"]
    with app.state.sessions() as db:
        entry = db.get(TicketEvent, legacy)
        entry.outcome = None
        db.commit()
    second = support.post(endpoint, json={**note, "source": "仓库", "follow_up": "核对出库单"}).json()["events"][-1]["id"]
    plain = support.post(endpoint, json={**note, "follow_up": "", "findings": "邮件原文如下：\n待跟进 · 交接。"}).json()
    assert plain["pending_follow_up_ids"] == [legacy, second]
    result = {"text": "承运方已提供交接单。"}
    assert support.post(endpoint + f"/{plain['events'][-1]['id']}/complete", json=result).status_code == 409
    finished = support.post(endpoint + f"/{legacy}/complete", json=result).json()
    assert finished["pending_follow_up_ids"] == [second]

    message = {"action": "close", "text": "已完成本次处理，工单现已关闭。", "expected_status": "已关闭"}
    rejected = support.post(path + "/messages", json=message)
    assert rejected.status_code == 409 and rejected.json()["detail"]["code"] == "close_follow_ups_pending"
    resolution = {"action": "explain", "reason": "后续由承运方通过交接登记继续跟进。"}
    stale = {**message, "evidence_version": finished["evidence_version"], "follow_up_resolution": resolution}
    added = support.post(endpoint, json={"source": "仓库", "findings": "已查到出库记录。",
                                        "tasks": [{"text": "补存出库单"}]}).json()
    new_task, = added["verification_records"][-1]["tasks"]
    response = support.post(path + "/messages", json=stale)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "ticket_evidence_changed"
    assert support.get(path).json() == added
    current = {**stale, "evidence_version": added["evidence_version"]}
    mismatch = support.post(path + "/messages", json={**current, "expected_status": "核实中"})
    assert mismatch.status_code == 409 and mismatch.json()["detail"]["code"] == "reply_target_changed"

    closed = support.post(path + "/messages", json=current).json()
    assert closed["status"] == "已关闭"
    task, = closed["verification_records"][-1]["tasks"]
    assert task["id"] == new_task["id"] and task["completed_at"] is None
    assert task["disposition"]["text"] == resolution["reason"] and task["disposition"]["outcome"] == "explain"
    assert task["disposition_by"] == closed["assignee"]
    legacy_disposition, = (event for event in closed["events"] if event["kind"] == "verification_follow_up_disposition")
    assert legacy_disposition["source_report_id"] == second
    assert legacy_disposition["text"] == resolution["reason"]
    assert support.post(path + "/messages", json=current).status_code == 409
    assert support.get(path).json() == closed
    assert support.post(endpoint + f"/{second}/complete", json=result).status_code == 409
    public = f"/api/buyer/tickets/{ticket_id}"
    buyer_view = buyer.get(public)
    assert resolution["reason"] not in buyer_view.text
    assert [event["kind"] for event in buyer_view.json()["events"][-2:]] == ["reply", "closed"]
    assert buyer.post(public + "/reopen", json={"text": "需要再核对。"}).is_success
    reopened = support.post(path + "/reopen", json={"approve": True, "text": "继续核实。"}).json()
    assert reopened["pending_follow_up_ids"] == []
    assert reopened["verification_records"][-1]["tasks"] == [task]
    assert support.post(path + f"/verification-tasks/{task['id']}/complete",
                        json={"text": resolution["reason"]}).status_code == 409
    row = next(row for row in support.get("/api/support/tickets").json() if row["id"] == ticket_id)
    assert row["pending_follow_up_count"] == 0


class FakeBuyerModel(BaseChatModel):
    observed: SkipValidation[dict]

    @property
    def _llm_type(self):
        return "knowledge-test"

    def bind_tools(self, tools, **kwargs):
        self.observed["tools"] = [tool.name for tool in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.observed["system"] = messages[0].content
        last = messages[-1]
        if isinstance(last, ToolMessage):
            reply = AIMessage(content=last.content)
        else:
            faq = "search_logistics_faq" in self.observed["tools"]
            reply = AIMessage(content="", tool_calls=[{
                "name": "search_logistics_faq" if faq else "query_tracking",
                "args": {"query": last.content} if faq else {},
                "id": "retrieve",
            }])
        return ChatResult(generations=[ChatGeneration(message=reply)])


def test_buyer_faq_uses_only_public_knowledge_and_keeps_order_tools(clients, monkeypatch):
    _, support, buyer = clients
    public_id = publish_document(support, "公开驿站代收说明", "驿站代收时请凭取件码领取。", "buyer_public")
    publish_document(support, "内部驿站代收规范", "驿站代收时要读内部标记。", "support_internal")
    style = "把客服指引写成两句短句。"
    version = publish_style(support, BUYER_SCENE, style)
    observed = {}
    monkeypatch.setattr(service, "build_model", lambda key: FakeBuyerModel(observed=observed))
    result = buyer.post("/api/assistant/messages", json={"message": "驿站代收是什么意思？"})
    assert result.status_code == 200
    answer = result.json()
    assert answer["tools"] == ["search_logistics_faq"]
    assert [item["document_id"] for item in answer["sources"]] == [public_id]
    assert "请凭取件码领取" in answer["answer"] and "内部标记" not in answer["answer"]
    assert style in observed["system"] and "先通过业务工具核实事实" in observed["system"]
    context = read_context(support, answer["investigation_id"])
    assert context["prompt_version"] == version and context["knowledge_status"] == "matched"
    assert context["sources"] == answer["sources"]
    missing = buyer.post("/api/assistant/messages", json={"message": "皇冠会员积分"}).json()
    assert missing["sources"] == []
    assert read_context(support, missing["investigation_id"])["knowledge_status"] == "no_match"

    tracking = buyer.post("/api/orders/PE-1001/messages", json={"message": "这单物流到哪了？"}).json()
    assert tracking["tools"] == ["query_tracking"]
    assert "search_logistics_faq" not in observed["tools"]
    assert json.loads(tracking["answer"])["记录"][0]["节点"] == "上海青浦转运中心（模拟）"
    assert tracking["sources"] == []
    assert read_context(support, tracking["investigation_id"])["knowledge_status"] == "not_run"


def test_knowledge_failure_preserves_draft_generation_and_marks_trace(clients, monkeypatch):
    app, support, _ = clients
    ticket_id, _, _, _ = add_ticket(app)

    def unavailable(*_):
        raise OperationalError("fts", {}, RuntimeError("unavailable"))

    def invoke(messages):
        assert json.loads(messages[1][1])["通用处理资料"] == []
        return SimpleNamespace(text="现有结果需要复核。")

    monkeypatch.setattr(knowledge, "retrieve_chunks", unavailable)
    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    result = support.post(f"/api/support/tickets/{ticket_id}/assistant", json={"message": "驿站代收怎么回复？"})
    assert result.status_code == 200
    assert result.json()["sources"] == []
    assert read_context(support, result.json()["investigation_id"])["knowledge_status"] == "unavailable"


def test_context_migration_preserves_old_investigations(tmp_path):
    path = tmp_path / "before-context.db"
    with TestClient(create_app(path)) as app:
        sign_in_as_admin(app)
        add_ticket(app.app)
        token = app.cookies.get(COOKIE_NAME)
        with app.app.state.sessions() as db:
            db.connection().exec_driver_sql("DROP TABLE ai_run_context")
            db.execute(revisions.delete().where(revisions.c.revision == ASSISTANT_CONTEXT_REVISION))
            db.commit()
    with TestClient(create_app(path)) as app:
        app.cookies.set(COOKIE_NAME, token)
        assert read_context(app, LEGACY_RUN) is None
        with app.app.state.sessions() as db:
            assert db.execute(text("SELECT count(*) FROM ai_run_context")).scalar_one() == 0


def test_support_investigation_migration_preserves_legacy_runs(tmp_path):
    """旧库升级时保留原调查轨迹，并新增存放完整调查结果的表。"""
    path = tmp_path / "before-support-investigation.db"
    with TestClient(create_app(path)) as client:
        sign_in_as_admin(client)
        ticket_id, _, _, _ = add_ticket(client.app)
        token = client.cookies.get(COOKIE_NAME)
        with client.app.state.sessions() as db:
            SupportInvestigationResult.__table__.drop(db.connection())
            db.execute(revisions.delete().where(revisions.c.revision == SUPPORT_INVESTIGATION_REVISION))
            db.commit()

    with TestClient(create_app(path)) as client:
        client.cookies.set(COOKIE_NAME, token)
        saved = client.get(f"/api/support/tickets/{ticket_id}/assistant/investigate")
        assert saved.status_code == 404
        with client.app.state.sessions() as db:
            assert db.get(InvestigationRun, LEGACY_RUN) is not None
            assert db.execute(select(SupportInvestigationResult)).all() == []
            assert db.scalar(select(revisions.c.revision).where(revisions.c.revision == SUPPORT_INVESTIGATION_REVISION))


def test_legacy_endpoints_share_supervisor_without_replacing_investigation(clients, monkeypatch):
    """旧调查、回看与指定调查起草共用主管图，草稿不覆盖调查。"""
    app, support, _ = clients
    ticket_id, _, report_id, _ = add_ticket(app)
    with app.state.sessions() as db:
        for _ in range(2):
            apply_demo(db, "PE-1001", "advance")
            db.commit()
    path = f"/api/support/tickets/{ticket_id}/assistant"
    monkeypatch.setattr(service, "build_model", lambda key: FakeSupportInvestigationModel())
    original = support.post(path + "/investigate", json={}).json()
    assert set(original) == {"assessment", "steps", "sources", "investigation_id", "evidence_version", "is_current"}
    replay = support.get(path + "/orchestrate").json()
    assert replay["investigation_id"] == original["investigation_id"]
    assert [p["agent"] for p in replay["plan"]] == ["logistics", "signature", "report"]
    assert replay["report"] == original["assessment"] and replay["draft"] is None
    assert all(s["tool"] != "plan" for s in original["steps"])

    def invoke(messages):
        """起草读取已核对的那条反馈。"""
        payload = json.loads(messages[1][1])
        assert payload["驿站反馈"]["id"] == report_id
        return SimpleNamespace(text='{"review":"复核反馈","draft":"请核对领取位置。"}')

    monkeypatch.setattr(service, "build_model", lambda key: SimpleNamespace(invoke=invoke))
    result = support.post(path, json={"message": "起草", "source_investigation_id": original["investigation_id"]})
    assert result.status_code == 200
    reply = result.json()
    assert reply["reply_action"] == "complete" and reply["report_id"] == report_id
    run = support.get(OBSERVABILITY, params={"number": reply["investigation_id"]}).json()["runs"][0]
    assert [s["agent"] for s in run["steps"] if s["tool"] == "plan"] == ["主管", "主管"]
    assert [s["agent"] for s in run["steps"] if s["tool"] == "answer_ready"] == ["规则子 Agent", "报告与草稿子 Agent"]
    assert not any(s["tool"] == "query_tracking" for s in run["steps"])
    assert support.get(path + "/investigate").json() == original
    assert support.get(path + "/orchestrate").json() == replay
