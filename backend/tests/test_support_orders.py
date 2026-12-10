from fastapi.testclient import TestClient

from app.logistics.models import TrackingEvent
from app.main import create_app
from app.orders.models import Order
from conftest import sign_in_as_admin
from demo.seed import DEMO_PASSWORD


def test_support_orders_share_filters_and_detail_with_masked_fields(tmp_path):
    """验证订单后台的权限、分页、脱敏、物流口径和关联工单。"""
    app = create_app(tmp_path / "support-orders.db")
    with (TestClient(app) as anonymous, TestClient(app) as buyer, TestClient(app) as staff,
          TestClient(app) as admin):
        for client, username in ((buyer, "buyer01"), (staff, "support01")):
            assert client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD}).is_success
        sign_in_as_admin(admin)
        endpoint = "/api/support/orders"
        assert anonymous.get(endpoint).status_code == 401
        assert buyer.get(endpoint).status_code == 403
        assert buyer.get(endpoint + "/PE-1002").status_code == 403
        assert staff.get(endpoint + "/UNKNOWN").status_code == 404
        assert staff.post(endpoint, json={}).status_code == 405

        with app.state.sessions() as db, db.begin():
            original = db.get_one(Order, "PE-1002")
            db.add(Order(number="PE-2000", buyer_id=original.buyer_id, product="暂无运单的订单", specification="",
                         quantity=1, total_cents=100, ordered_on="2026-12-01", status="待发货",
                         carrier="", tracking_number=""))
            db.add(TrackingEvent(order_number="PE-1002", sequence=999, occurred_at="2026-12-10T08:00:00+00:00",
                                 status="运输异常", location="内部地点", source="内部数据源", description="内部说明"))
        ticket = buyer.post("/api/buyer/tickets", json={
            "order_number": "PE-1002", "title": "核实入库", "issue_type": "签收核实", "text": "请查交接情况。",
        }).json()
        query = {
            "q": "yd-5311", "buyer": "林**", "status": "运输异常", "has_exception": True, "has_ticket": True,
            "ordered_from": "2026-11-29", "ordered_to": "2026-11-29",
        }
        response = staff.get(endpoint, params=query)
        assert response.is_success
        assert response.json() == admin.get(endpoint, params=query).json()
        row, = response.json()["items"]
        assert row["number"] == "PE-1002" and row["buyer_label"] == "林**"
        assert row["status"] == "运输异常" and row["has_exception"]
        assert row["ticket_count"] == 1 and row["package_count"] == 1
        assert staff.get(endpoint, params={**query, "has_ticket": False}).json()["total"] == 0
        assert staff.get(endpoint, params={**query, "buyer": "林禾"}).json()["total"] == 0
        assert staff.get(endpoint, params={"q": "%"}).json()["total"] == 0
        assert staff.get(endpoint, params={"ordered_from": "2026-12-01", "ordered_to": "2026-11-29"}).status_code == 422

        detail = staff.get(endpoint + "/PE-1002").json()
        assert {key: detail[key] for key in row} == row
        package, = detail["packages"]
        assert package["last_scan_at"] == "2026-12-10T08:00:00+00:00" and package["status"] == row["status"]
        assert detail["tickets"] == [{"id": ticket["id"], "title": "核实入库", "status": "待核实"}]
        assert "buyer_id" not in detail and "username" not in detail
        assert "内部地点" not in str(detail)
        unshipped = staff.get(endpoint + "/PE-2000").json()
        assert unshipped["package_count"] == 0 and unshipped["packages"] == []

        first = staff.get(endpoint, params={"page_size": 1}).json()
        second = staff.get(endpoint, params={"page_size": 1, "page": 2}).json()
        assert first["total"] == second["total"] and first["total"] >= 2
        assert first["items"][0]["number"] == "PE-2000"
        assert first["items"][0]["number"] != second["items"][0]["number"]
        assert staff.get(endpoint, params={"page_size": 1, "page": 999}).json()["page"] == first["total"]
