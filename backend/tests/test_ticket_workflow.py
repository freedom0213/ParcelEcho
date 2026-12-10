from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.migrations import TICKET_WORKFLOW_REVISION, revisions
from app.main import create_app
from app.tickets.models import Ticket, TicketEvent
from demo.seed import DEMO_PASSWORD


def test_ticket_workflow_enforces_turns_and_keeps_read_state(tmp_path):
    app = create_app(tmp_path / "tickets.db")
    with TestClient(app) as buyer, TestClient(app) as support, TestClient(app) as second_browser, TestClient(app) as stranger:
        for http, username in ((buyer, "buyer01"), (second_browser, "buyer01"),
                               (support, "support01"), (stranger, "buyer02")):
            assert http.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD}).is_success

        queue = "/api/buyer/tickets"
        notification_path = "/api/buyer/ticket-notifications"
        form = {"order_number": "PE-1001", "title": "核对包裹外包装", "issue_type": "包裹破损", "text": "外箱破损"}
        assert stranger.post(queue, json=form).status_code == 404
        assert buyer.post(queue, json={**form, "text": "   "}).status_code == 422
        created = buyer.post(queue, json=form)
        assert created.status_code == 201
        first = created.json()
        detail = f"{queue}/{first['id']}"
        staff = f"/api/support/tickets/{first['id']}"
        second = buyer.post(queue, json={**form, "title": "第二张工单"}).json()
        assert first["created_at"] and first["title"] == form["title"] and first["source"] == "买家创建"
        assert [event["kind"] for event in first["events"]] == ["submitted", "buyer_message"]
        assert stranger.get(detail).status_code == 404

        reply = {"text": "请说明破损范围。", "action": "reply", "expected_status": "待买家补充"}
        assert buyer.post(detail + "/messages", json={"text": "补充"}).status_code == 409
        assert support.post(staff + "/messages", json=reply).status_code == 409
        assert support.post(staff + "/claim").json()["status"] == "待核实"
        assert support.post(staff + "/start").is_success
        assert support.post(staff + "/messages", json=reply).json()["status"] == "待买家补充"
        assert support.post(staff + "/messages", json=reply).status_code == 409
        assert [item["id"] for item in buyer.get(queue).json()] == [second["id"], first["id"]]
        assert buyer.get(queue).json()[1]["unread_reply"]
        notice, = buyer.get(notification_path).json()
        assert notice["ticket_id"] == first["id"] and notice["unread"]
        event_id = notice["event_id"]
        assert stranger.get(notification_path).json() == []
        assert stranger.post(detail + "/read", json={"event_id": event_id}).status_code == 404
        assert buyer.post(detail + "/read", json={"event_id": event_id}).status_code == 204
        assert not second_browser.get(queue).json()[1]["unread_reply"]
        assert not second_browser.get(notification_path).json()[0]["unread"]

        assert buyer.post(detail + "/messages", json={"text": "外箱右上角破损。"}).json()["status"] == "核实中"
        assert buyer.post(detail + "/messages", json={"text": "重复补充"}).status_code == 409
        complete = support.post(staff + "/messages", json={
            "text": "已核实并处理。", "action": "complete", "expected_status": "待买家确认",
        })
        assert complete.json()["status"] == "待买家确认"
        assert buyer.post(detail + "/messages", json={"text": "仍有问题"}).status_code == 409
        assert buyer.post(detail + "/read", json={"event_id": event_id}).status_code == 204
        assert second_browser.get(queue).json()[1]["unread_reply"]
        assert any(item["kind"] == "completed" and item["unread"] for item in buyer.get(notification_path).json())
        assert buyer.post(detail + "/reopen", json={"text": "破损商品还没有处理。"}).json()["reopen_pending"]
        assert buyer.post(detail + "/reopen", json={"text": "重复申请"}).status_code == 409
        assert any(row["reopen_pending"] for row in support.get("/api/support/tickets").json())
        assert support.post(staff + "/reopen", json={"approve": True, "text": "继续核对商品情况。"}).json()["status"] == "核实中"
        assert buyer.post(detail + "/messages", json={"text": "等待客服"}).status_code == 409
        assert support.post(staff + "/messages", json={"action": "close", "text": "订单问题已处理。"}).json()["status"] == "已关闭"
        assert buyer.get(detail).json()["events"][-1]["kind"] == "closed"


def test_legacy_reply_moves_to_buyer_turn_on_upgrade(tmp_path):
    path = tmp_path / "old-tickets.db"
    with TestClient(create_app(path)) as http:
        with http.app.state.sessions() as db, db.begin():
            db.execute(delete(revisions).where(revisions.c.revision == TICKET_WORKFLOW_REVISION))
            ticket = Ticket(order_number="PE-1001", status="核实中")
            db.add(ticket)
            db.flush()
            ticket_id = ticket.id
            db.add(TicketEvent(ticket_id=ticket_id, kind="reply", text="请提供取件信息。",
                               occurred_at="2026-12-01T10:00:00+00:00", outcome="missing"))
    with TestClient(create_app(path)) as buyer:
        assert buyer.post("/api/auth/login", json={"username": "buyer01", "password": DEMO_PASSWORD}).is_success
        detail = buyer.get(f"/api/buyer/tickets/{ticket_id}").json()
        assert detail["status"] == "待买家补充"
        assert detail["events"][0]["text"] == "请提供取件信息。"
