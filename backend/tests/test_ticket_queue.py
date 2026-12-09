from fastapi.testclient import TestClient

from app.main import create_app
from conftest import sign_in_as_admin
from demo.seed import DEMO_PASSWORD


def test_queue_uses_stable_paging_and_workbench_scope(tmp_path):
    """验证组合筛选、排序、页码修正和两种角色的工作台口径。"""
    app = create_app(tmp_path / "queue.db")
    with TestClient(app) as buyer, TestClient(app) as staff, TestClient(app) as admin:
        for client, username in ((buyer, "buyer01"), (staff, "support01")):
            assert client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD}).is_success
        sign_in_as_admin(admin)
        ids = []
        for title, kind in (("代理点 100% 待核对", "签收核实"), ("代理点普通工单", "签收核实"),
                            ("包装问题", "包裹破损"), ("异常交接", "物流异常")):
            response = buyer.post("/api/buyer/tickets", json={
                "order_number": "PE-1002", "title": title, "issue_type": kind, "text": "请核对材料。",
            })
            assert response.is_success
            ids.append(response.json()["id"])

        queue = "/api/support/ticket-queue"
        workbench = "/api/support/ticket-workbench"
        routes = [f"/api/support/tickets/{item}" for item in ids]
        assert buyer.get(queue).status_code == buyer.get(workbench).status_code == 403
        assert staff.post(routes[0] + "/claim").is_success
        assert staff.post(routes[0] + "/start").is_success
        assert staff.post(routes[0] + "/priority", json={"priority": "高"}).is_success
        assert staff.post(routes[0] + "/verification-notes", json={
            "source": "驿站", "findings": "值班人员正在复核", "follow_up": "核实登记",
        }).is_success
        assert staff.post(routes[0] + "/messages", json={"action": "reply", "text": "请补充现场信息"}).is_success
        assert buyer.post(f"/api/buyer/tickets/{ids[0]}/messages", json={"text": "我已到过驿站"}).is_success
        assert admin.post(routes[1] + "/claim").is_success
        assert admin.post(routes[1] + "/start").is_success
        assert admin.post(routes[1] + "/verification-notes", json={
            "source": "驿站", "findings": "内部反馈", "follow_up": "内部跟进内容",
        }).is_success
        assert admin.post(routes[1] + "/messages", json={"action": "complete", "text": "已核实"}).is_success
        assert buyer.post(f"/api/tickets/{ids[1]}/confirm-resolution").is_success

        for client, expected in ((staff, {"claim": 2, "active": 1, "follow_up": 1, "attention": 1, "resolved_today": 0}),
                                 (admin, {"claim": 2, "active": 3, "follow_up": 1, "attention": 1, "resolved_today": 1})):
            counts = client.get(workbench).json()["counts"]
            for name, total in expected.items():
                assert counts[name] == client.get(queue, params={"queue": name}).json()["total"] == total
        assert staff.get(queue, params={"queue": "mine"}).json()["items"][0]["id"] == ids[0]
        assert admin.get(queue, params={"queue": "resolved_today"}).json()["items"][0]["id"] == ids[1]

        response = staff.get(queue, params={"title": "100%", "tracking": "YD-5311", "order": "PE-1002",
                                            "source": "buyer", "issue_type": "签收核实", "priority": "高",
                                            "investigation": "none", "has_follow_up": True, "status": "核实中"})
        assert response.is_success, response.text
        row, = response.json()["items"]
        assert row["id"] == ids[0] and row["updated_at"] >= row["latest_reply_at"] >= row["created_at"]
        assert staff.get(queue, params={"q": "%"}).json()["total"] == 1
        assert staff.get(queue, params={"q": "#" + str(ids[0])}).json()["total"] == 1
        day = row["created_at"][:10]
        # 覆盖日期筛选的包含边界，避免测试依赖运行时所在时区。
        assert staff.get(queue, params={"created_from": day[:4] + "-01-01", "updated_to": "2099-12-31"}).json()["total"] == 4
        assert staff.get(queue, params={"created_from": "2099-06-01", "created_to": "2099-05-01"}).status_code == 422
        assert staff.get(queue, params={"page_size": 101}).status_code == 422
        assert staff.get(queue, params={"assignee": "42"}).status_code == 403
        assert staff.get(queue, params={"ticket_id": ids[1], "investigation": "none"}).json()["total"] == 0
        assert staff.get(queue, params={"ticket_id": ids[1]}).json()["items"][0]["investigation"] is None

        for page, expected in ((1, ids[2:][::-1]), (2, ids[:2][::-1]), (99, ids[:2][::-1])):
            result = staff.get(queue, params={"page": page, "page_size": 2, "sort": "created_desc"}).json()
            assert result["total"] == 4 and result["page"] == min(page, 2)
            assert [item["id"] for item in result["items"]] == expected
        assert staff.get(queue, params={"sort": "priority"}).json()["items"][0]["id"] == ids[0]
        assert [item["id"] for item in staff.get("/api/support/tickets").json()] == ids[::-1]
