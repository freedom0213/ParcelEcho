from concurrent.futures import ThreadPoolExecutor
from sqlite3 import connect
from threading import Barrier

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.auth.models import Account
from app.auth.service import hash_password
from app.core.migrations import TICKET_ASSIGNMENT_REVISION, revisions
from app.main import create_app
from app.tickets.models import Ticket, TicketAssignment, TicketEvent
from conftest import sign_in_as_admin
from demo.seed import DEMO_PASSWORD


def _login(client, username):
    """登录隔离数据库里的演示账号。"""
    assert client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD}).is_success


def test_claim_transfer_and_internal_access(tmp_path):
    """两个客服同时领取仅一人成功，转派保留核实记录并同步权限。"""
    app = create_app(tmp_path / "assignments.db")
    with (TestClient(app) as buyer, TestClient(app) as first,
          TestClient(app) as second, TestClient(app) as admin):
        with app.state.sessions() as db, db.begin():
            db.add(Account(username="support02", display_name="第二位客服", role="support",
                           password_hash=hash_password(DEMO_PASSWORD)))
            db.add(Account(username="disabled-support", display_name="停用客服", role="support", enabled=False,
                           password_hash=hash_password(DEMO_PASSWORD)))
        for client, name in ((buyer, "buyer01"), (first, "support01"), (second, "support02")):
            _login(client, name)
        sign_in_as_admin(admin)
        created = buyer.post("/api/buyer/tickets", json={
            "order_number": "PE-1002", "title": "核对代收", "issue_type": "签收核实", "text": "请核对代收记录。",
        }).json()
        path = f"/api/support/tickets/{created['id']}"
        public = f"/api/buyer/tickets/{created['id']}"
        assert first.get(path).json()["can_claim"]
        assert first.post(path + "/start").json()["detail"]["code"] == "ticket_unassigned"
        assert buyer.post(path + "/claim").status_code == 403
        assert first.get("/api/support/ticket-assignees").status_code == 403
        assert "停用客服" not in admin.get("/api/support/ticket-assignees").text

        barrier = Barrier(2)

        def claim(client):
            """让两个不同账号同时进入领取接口。"""
            barrier.wait(timeout=10)
            return client.post(path + "/claim")

        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(claim, (first, second)))
        assert sorted(response.status_code for response in responses) == [200, 409]
        winner, loser = (first, second) if responses[0].is_success else (second, first)
        assert winner.post(path + "/claim").json()["status"] == "待核实"
        original = winner.get(path).json()
        assert len(original["assignments"]) == 1
        assert buyer.get(public).json() == created
        assert loser.get(path).json()["assignments"] == []
        assert loser.post(path + "/start").status_code == 403
        assert loser.get(path + "/evidence").status_code == 403
        assert loser.post(path + "/assistant", json={"message": "起草回复"}).status_code == 403
        assert winner.post(path + "/start").is_success
        assert winner.post(path + "/priority", json={"priority": "高"}).json()["priority"] == "高"
        note = {"source": "驿站", "findings": "独立的内部反馈", "follow_up": "确认登记"}
        saved = winner.post(path + "/verification-notes", json=note).json()
        note_id, = saved["pending_follow_up_ids"]
        structured = {
            "source": "承运方", "findings": "查到交接记录", "reference": "登记 A-12",
            "verified_at": "2026-12-01T18:00:00+08:00", "request_id": "a" * 32,
            "tasks": [{"text": "检查入库", "due_at": "2026-12-02T09:00:00+08:00"}, {"text": "复核签收"}],
        }
        saved = winner.post(path + "/verification-notes", json=structured).json()
        record = saved["verification_records"][-1]
        assert record["verified_at"] == "2026-12-01T10:00:00+00:00"
        assert record["reference"] == "登记 A-12"
        assert record["recorded_by"] == saved["assignee"]
        task, remaining = record["tasks"]
        assert task["due_at"] == "2026-12-02T01:00:00+00:00"
        assert winner.post(path + "/verification-notes", json=structured).json() == saved
        assert winner.post(path + "/verification-notes", json={**structured, "tasks": [{"text": " "}]}
                           ).status_code == 422
        row = next(row for row in winner.get("/api/support/tickets").json() if row["id"] == created["id"])
        assert row["pending_follow_up_count"] == 3
        complete = path + f"/verification-tasks/{task['id']}/complete"
        assert buyer.post(complete, json={"text": "买家不能完成"}).status_code == 403
        before = buyer.get(public).json()
        other_name = loser.get("/api/auth/me").json()["display_name"]
        target = next(row["id"] for row in admin.get("/api/support/ticket-assignees").json()
                      if row["display_name"] == other_name)
        payload = {"assignee_id": target, "previous_assignee_id": original["assignee"]["id"], "reason": "值班交接"}
        assert winner.post(path + "/assignment", json=payload).status_code == 403
        response = admin.post(path + "/assignment", json=payload)
        assert response.status_code == 200, response.text
        transferred = response.json()
        assert transferred["status"] == "核实中" and transferred["priority"] == "高"
        assert transferred["events"] == saved["events"]
        assert transferred["verification_records"] == saved["verification_records"]
        assert transferred["pending_follow_up_ids"] == [note_id]
        assert [row["action"] for row in transferred["assignments"]] == ["transfer", "claim"]
        assert transferred["assignments"][0]["reason"] == payload["reason"]
        assert admin.post(path + "/assignment", json=payload).status_code == 409
        assert "独立的内部反馈" not in winner.get(path).text
        assert winner.get(path).json()["verification_records"] == []
        assert winner.post(complete, json={"text": "旧负责人不能完成"}).status_code == 403
        assert winner.post(path + "/messages", json={"action": "progress", "text": "旧负责人回复"}).status_code == 403
        assert winner.get(path + "/assistant/investigate").status_code == 403
        assert loser.post(path + f"/verification-notes/{note_id}/complete", json={"text": "已复核"}).is_success
        before_completion = loser.get(path).json()
        finished = loser.post(complete, json={"text": "入库单已核对"}).json()
        completed_task, pending_task = finished["verification_records"][-1]["tasks"]
        assert completed_task["result"] == "入库单已核对"
        assert completed_task["completed_at"]
        assert completed_task["completed_by"] == transferred["assignee"]
        assert pending_task == remaining
        assert finished["evidence_version"] != before_completion["evidence_version"]
        assert loser.post(complete, json={"text": "入库单已核对"}).json() == finished
        assert loser.post(complete, json={"text": "覆盖原结果"}).status_code == 409
        row = next(row for row in loser.get("/api/support/tickets").json() if row["id"] == created["id"])
        assert row["pending_follow_up_count"] == 1
        assert buyer.get(public).json() == before


def test_assignment_migration_keeps_old_ticket_events_and_status(tmp_path):
    """缺少归属字段的旧库可重复升级，且可领取有重开请求的历史终态工单。"""
    path = tmp_path / "before-assignment.db"
    app = create_app(path)
    with TestClient(app):
        with app.state.sessions() as db:
            open_ticket = Ticket(order_number="PE-1002", status="核实中")
            closed_ticket = Ticket(order_number="PE-1002", status="已关闭")
            db.add_all([open_ticket, closed_ticket])
            db.flush()
            open_id, closed_id = open_ticket.id, closed_ticket.id
            db.add(TicketEvent(ticket_id=open_id, kind="reply", text="历史进展",
                               occurred_at="2026-12-01T10:00:00+00:00"))
            db.commit()
            TicketAssignment.__table__.drop(db.connection())
            db.execute(delete(revisions).where(revisions.c.revision == TICKET_ASSIGNMENT_REVISION))
            db.commit()
    # 用旧版原始列重建测试副本，避免 SQLite 的表级外键限制 DROP COLUMN。
    with connect(path) as legacy:
        legacy.executescript("""
            CREATE TABLE tickets_legacy (
              id INTEGER NOT NULL PRIMARY KEY,
              order_number VARCHAR NOT NULL REFERENCES orders(number),
              status VARCHAR NOT NULL
            );
            INSERT INTO tickets_legacy SELECT id, order_number, status FROM tickets;
            DROP TABLE tickets;
            ALTER TABLE tickets_legacy RENAME TO tickets;
        """)

    for _ in range(2):
        with TestClient(create_app(path)) as client:
            _login(client, "support01")
            ticket = client.get(f"/api/support/tickets/{open_id}").json()
            assert ticket["assignee"] is None and ticket["priority"] == "普通"
            assert ticket["status"] == "核实中" and ticket["events"][0]["text"] == "历史进展"
            assert client.post(f"/api/support/tickets/{closed_id}/claim").status_code == 409
            with client.app.state.sessions() as db:
                assert db.connection().exec_driver_sql("PRAGMA foreign_key_check").all() == []

    with TestClient(create_app(path)) as client:
        _login(client, "buyer01")
        assert client.post(f"/api/buyer/tickets/{closed_id}/reopen", json={"text": "问题还在"}).is_success
        _login(client, "support01")
        route = f"/api/support/tickets/{closed_id}"
        assert client.post(route + "/claim").json()["status"] == "已关闭"
        assert client.post(route + "/reopen", json={"approve": True, "text": "继续核实"}).json()["status"] == "核实中"
