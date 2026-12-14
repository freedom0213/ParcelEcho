from fastapi.testclient import TestClient

from app.logistics.models import Parcel, ParcelEvidence, ParcelScan
from app.main import create_app
from demo.seed import DEMO_PASSWORD


def test_same_order_packages_keep_scans_proof_and_tickets_separate(tmp_path):
    """同订单的同序号扫描可有不同结果，并且工单只能关联订单内的指定包裹。"""
    app = create_app(tmp_path / "parcels.db")
    with TestClient(app) as buyer, TestClient(app) as staff:
        for client, username in ((buyer, "buyer01"), (staff, "support01")):
            assert client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD}).is_success
        choices = "/api/orders/PE-1002/parcels"
        original, = buyer.get(choices).json()
        with app.state.sessions() as db, db.begin():
            parcel = Parcel(order_number="PE-1002", tracking_number="YD-SECOND", carrier="测试快递", status="已签收")
            db.add(parcel)
            db.flush()
            new_id = parcel.id
            db.add(ParcelScan(parcel_id=new_id, sequence=4, occurred_at="2026-12-10T08:00:00+00:00", status="已签收",
                              location="第二包裹签收点", source="上门签收", description="第二包裹已投递"))
            db.add(ParcelEvidence(parcel_id=new_id, scan_sequence=4, kind="delivery_proof", evidence_id="SECOND-PROOF",
                                  location="第二包裹签收点", summary="第二包裹凭证"))

        assert {row["id"] for row in buyer.get(choices).json()} == {original["id"], new_id}
        assert buyer.get("/api/orders/PE-2001/parcels").status_code == 404
        assert buyer.get(f"/api/support/parcels/{new_id}").status_code == 403
        create = {"order_number": "PE-1002", "title": "核实包裹", "issue_type": "签收核实", "text": "请核实包裹。"}
        assert buyer.post("/api/buyer/tickets", json=create).json()["detail"]["code"] == "parcel_required"
        foreign_parcel, = buyer.get("/api/orders/PE-1001/parcels").json()
        assert buyer.post("/api/buyer/tickets", json={**create, "parcel_id": foreign_parcel["id"]}).status_code == 404

        helpers = []
        for parcel_id, waybill in ((original["id"], "YD-5311"), (new_id, "YD-SECOND")):
            ticket = buyer.post("/api/buyer/tickets", json={**create, "parcel_id": parcel_id}).json()
            assert ticket["tracking_number"] == waybill and ticket["parcel_id"] == parcel_id
            support_path = f"/api/support/tickets/{ticket['id']}"
            assert staff.post(support_path + "/claim").is_success
            helpers.append((ticket["id"], support_path, staff.get(support_path).json()["evidence_version"]))

        for index, (parcel_id, expected_status, proof) in enumerate((
            (original["id"], "待取件", "ST-5311-04"), (new_id, "已签收", "SECOND-PROOF"),
        )):
            record = staff.get(f"/api/support/parcels/{parcel_id}").json()
            assert record["status"] == expected_status and record["events"][0]["sequence"] == 4
            assert [item["id"] for item in record["evidence"]] == [proof]
            assert [item["id"] for item in record["tickets"]] == [helpers[index][0]]
            reviewed = staff.get(helpers[index][1] + "/evidence").json()
            assert [item["材料编号"] for item in reviewed["evidence"]] == [proof]

        orders = staff.get("/api/support/orders", params={"q": "YD-SECOND"}).json()["items"]
        assert len(orders) == 1 and orders[0]["package_count"] == 2
        assert orders[0]["status"] == "各包裹状态不同"
        scoped_queue = staff.get("/api/support/ticket-queue", params={"tracking": "YD-SECOND"}).json()
        assert [item["id"] for item in scoped_queue["items"]] == [helpers[1][0]]
        assert staff.get("/api/support/parcels", params={"q": "PE-1002", "has_ticket": True}).json()["total"] == 2
        assert buyer.get(f"/api/orders/PE-1001/tracking?parcel_id={new_id}").status_code == 404
        assert buyer.get(f"/api/orders/PE-1002/tracking?parcel_id={new_id}").json()["order"]["status"] == "已签收"

        with app.state.sessions() as db, db.begin():
            db.get_one(ParcelEvidence, (new_id, 4, "delivery_proof")).summary = "更新第二包裹的说明"
        assert staff.get(helpers[0][1]).json()["evidence_version"] == helpers[0][2]
        assert staff.get(helpers[1][1]).json()["evidence_version"] != helpers[1][2]
