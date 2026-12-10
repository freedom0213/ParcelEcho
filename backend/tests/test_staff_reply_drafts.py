from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient

from app.main import create_app
from conftest import sign_in_as_admin
from demo.seed import DEMO_PASSWORD


def test_reply_draft_scopes_evidence_conflicts_and_publish(tmp_path):
    """草稿在账号与工单之间隔离，旧证据不能发布，同账号多页面也不会互相覆盖。"""
    app = create_app(tmp_path / "private-replies.db")
    with TestClient(app) as buyer, TestClient(app) as staff, TestClient(app) as admin:
        for client, username in ((buyer, "buyer01"), (staff, "support01")):
            assert client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD}).is_success
        sign_in_as_admin(admin)
        ticket_ids = []
        for order in ("PE-1002", "PE-1005"):
            response = buyer.post("/api/buyer/tickets", json={
                "order_number": order, "title": "核实包裹", "issue_type": "签收核实", "text": "请核实包裹进展。",
            })
            assert response.is_success
            ticket_ids.append(response.json()["id"])
        path, other = (f"/api/support/tickets/{key}" for key in ticket_ids)
        assert staff.get(path + "/reply-draft").status_code == 409
        for route in (path, other):
            assert staff.post(route + "/claim").is_success
            assert staff.post(route + "/start").is_success
        public = f"/api/buyer/tickets/{ticket_ids[0]}"
        endpoint = path + "/reply-draft"
        initial_version = staff.get(path).json()["evidence_version"]
        text = "  草稿保留我编辑的内容。\n  "
        payload = {
            "text": text, "reply_action": "progress", "evidence_version": initial_version,
            "expected_username": "support01", "expected_revision": None, "editor_id": "a" * 32, "edit_sequence": 1,
        }
        saved = staff.put(endpoint, json=payload)
        assert saved.is_success and saved.headers["cache-control"] == "no-store"
        saved = saved.json()
        assert saved["text"] == text
        assert staff.get(endpoint).json() == saved
        assert staff.get(other + "/reply-draft").json() is None
        assert admin.get(endpoint).json() is None
        assert buyer.get(endpoint).status_code == 403
        assert "草稿保留" not in buyer.get(public).text
        assert "草稿保留" not in admin.get(path).text
        switched = admin.put(endpoint, json=payload)
        assert switched.status_code == 409 and switched.json()["detail"]["code"] == "reply_draft_account_changed"
        assert admin.get(endpoint).json() is None
        assert admin.put(endpoint, json={**payload, "expected_username": "test-admin", "text": "管理员本人的草稿"}).is_success

        assert staff.put(endpoint, json={**payload, "editor_id": "b" * 32}).json()["detail"]["code"] == "reply_draft_conflict"
        newest = staff.put(endpoint, json={**payload, "edit_sequence": 3, "text": text + "保留这句。"}).json()
        retry = staff.put(endpoint, json={**payload, "edit_sequence": 2, "text": "旧请求不能覆盖"}).json()
        assert retry == newest and retry["text"].endswith("保留这句。")

        assert staff.post(path + "/verification-notes", json={"source": "驿站", "findings": "新的核实反馈"}).is_success
        current = staff.get(path).json()["evidence_version"]
        assert current != initial_version
        publish = {"action": "progress", "text": newest["text"], "draft_revision": newest["revision"]}
        rejected = staff.post(path + "/messages", json=publish)
        assert rejected.status_code == 409 and rejected.json()["detail"]["code"] == "ticket_evidence_changed"
        assert staff.get(endpoint).json() == newest

        reviewed = staff.put(endpoint, json={**payload, "text": newest["text"], "edit_sequence": 4,
                                              "evidence_version": current}).json()
        wrong = staff.post(path + "/messages", json={**publish, "draft_revision": reviewed["revision"], "action": "close"})
        assert wrong.status_code == 409 and wrong.json()["detail"]["code"] == "reply_draft_conflict"
        confirmed = {**publish, "draft_revision": reviewed["revision"], "request_id": reviewed["revision"]}
        receipt_url = path + "/publication-receipts/" + confirmed["request_id"]
        assert staff.get(receipt_url).status_code == 404
        barrier = Barrier(2)

        def submit_confirmed_reply():
            """同时提交同一个已确认的草稿，模拟重试撞上原请求。"""
            barrier.wait(timeout=10)
            return staff.post(path + "/messages", json=confirmed)

        with ThreadPoolExecutor(max_workers=2) as executor:
            attempts = [executor.submit(submit_confirmed_reply) for _ in range(2)]
            posted, retried = [attempt.result() for attempt in attempts]
        assert posted.is_success and retried.is_success
        receipt = posted.json()["publication_receipt"]
        assert retried.json()["publication_receipt"] == receipt
        assert receipt["status_after"] == "核实中" and receipt["action"] == "progress"
        assert receipt["text"] == newest["text"].strip()
        assert receipt["published_by"] == posted.json()["assignee"]
        assert staff.get(receipt_url).json()["publication_receipt"] == receipt
        assert admin.get(receipt_url).status_code == 404
        assert buyer.get(receipt_url).status_code == 403
        modified = staff.post(path + "/messages", json={**confirmed, "text": "不能用原标识发布另一段正文"})
        assert modified.status_code == 409 and modified.json()["detail"]["code"] == "publication_request_conflict"
        another = staff.post(other + "/messages", json=confirmed)
        assert another.status_code == 409 and another.json()["detail"]["code"] == "publication_request_conflict"
        cleared = staff.get(endpoint).json()
        assert cleared["text"] == "" and cleared["revision"] != reviewed["revision"]
        assert admin.get(endpoint).json()["text"] == "管理员本人的草稿"
        buyer_view = buyer.get(public).json()
        reply, = [event for event in buyer_view["events"] if event["kind"] == "reply"]
        assert reply["id"] == receipt["event_id"] and reply["occurred_at"] == receipt["published_at"]
        assert reply["text"] == newest["text"].strip()
        assert "published_by" not in reply and "reply_publications" not in buyer_view

        delayed = staff.put(endpoint, json={**payload, "edit_sequence": 5, "expected_revision": reviewed["revision"]})
        assert delayed.status_code == 409
        owner = staff.get(path).json()["assignee"]["id"]
        target = next(item["id"] for item in admin.get("/api/support/ticket-assignees").json()
                      if "管理员" in item["display_name"])
        assert staff.put(endpoint, json={**payload, "edit_sequence": 6, "expected_revision": cleared["revision"]}).is_success
        assert admin.post(path + "/assignment", json={
            "assignee_id": target, "previous_assignee_id": owner, "reason": "交接",
        }).is_success
        assert staff.get(endpoint).status_code == 403
        assert staff.put(endpoint, json={**payload, "edit_sequence": 7}).status_code == 403
        assert staff.get(receipt_url).status_code == 403
        assert staff.get(path).json()["reply_publications"] == []
        assert admin.get(path).json()["reply_publications"] == [receipt]
        assert admin.get(endpoint).json()["text"] == "管理员本人的草稿"
