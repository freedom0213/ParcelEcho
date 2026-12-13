from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.main import create_app
from app.logistics import amap
from demo.seed import DEMO_PASSWORD
from demo.tracking import apply_demo


def sign_in(client, name):
    assert client.post("/api/auth/login", json={"username": name, "password": DEMO_PASSWORD}).is_success


def change(path, action):
    engine = create_engine(f"sqlite:///{path}")
    try:
        with Session(engine) as db, db.begin():
            return apply_demo(db, "PE-1001", action)
    finally:
        engine.dispose()


def test_upgrade_advance_reset_and_restart(tmp_path):
    """模拟第一阶段已有订单，新表自动补齐，重启不重复增加节点。"""
    path = tmp_path / "demo.db"
    url = "/api/orders/PE-1001/tracking"
    with TestClient(create_app(path)):
        pass
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE tracking_events"))
    engine.dispose()
    with TestClient(create_app(path)) as client:
        sign_in(client, "buyer01")
        initial = client.get(url).json()
        assert [(e["sequence"], e["location"]) for e in initial["events"]] == [
            (2, "上海青浦转运中心（模拟）"), (1, "上海浦东发货仓（模拟）")]
        other = client.get("/api/orders/PE-1002/tracking").json()
        assert initial["delivery"]["destination"] == other["delivery"]["destination"]
        assert initial["delivery"]["destination_is_approximate"]
        assert other["events"][0]["coordinates"] == other["delivery"]["destination_coordinates"]
        assert other["order"]["status"] == "待取件" and other["events"][0]["status"] == "驿站代收"
        assert other["delivery_mode"] == "station" and not other["remaining_nodes"]
        assert initial["remaining_nodes"][0]["location"] == "苏州转运中心（模拟）"
        moving = client.get("/api/orders/PE-1003/tracking").json()
        assert moving["events"][0]["location"] == "许昌转运中心（模拟）"
        assert moving["remaining_nodes"][0]["location"] == "漯河转运中心（模拟）"
        door = client.get("/api/orders/PE-1004/tracking").json()
        assert door["delivery_mode"] == "door" and door["order"]["status"] == "已签收"
        assert all(event["status"] != "驿站代收" for event in door["events"])
        delayed = client.get("/api/orders/PE-1005/tracking").json()
        assert delayed["order"]["status"] == "运输异常" and delayed["remaining_nodes"]
        change(path, "advance")
        advanced = client.get(url).json()
        latest = advanced["events"][0]
        assert latest["location"] == "罗山江淮配送点（模拟）"
        assert (latest["map_x"], latest["map_y"]) == (258, 101)
        assert latest["coordinates"] == [114.454, 32.207]
        assert [event["sequence"] for event in advanced["events"]] == [3, 23, 22, 21, 2, 1]
        assert advanced["events"][-2:] == initial["events"]
        assert client.get("/api/orders").json()[0]["status"] == latest["status"] == "派送中"
        assert client.get("/api/orders/PE-1002/tracking").json() == other
    with TestClient(create_app(path)) as client:
        sign_in(client, "buyer01")
        assert client.get(url).json() == advanced
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: change(path, "advance"), range(2)))
        assert "最终节点" in change(path, "advance")
        assert [e["sequence"] for e in client.get(url).json()["events"]] == [5, 4, 3, 23, 22, 21, 2, 1]
        change(path, "reset")
        assert client.get(url).json() == initial


def test_tracking_access(tmp_path):
    """物流接口执行与订单详情相同的身份和归属校验。"""
    url = "/api/orders/PE-1001/tracking"
    with TestClient(create_app(tmp_path / "access.db")) as client:
        assert client.get(url).status_code == 401
        sign_in(client, "buyer02")
        assert client.get(url).status_code == 404
        assert client.get(url).json() == client.get("/api/orders/UNKNOWN/tracking").json()
        sign_in(client, "support01")
        assert client.get(url).status_code == 403


def test_shipping_notifications_follow_scans_and_keep_read_state(tmp_path):
    path = tmp_path / "notifications.db"
    url = "/api/buyer/logistics-notifications"
    with TestClient(create_app(path)) as buyer, TestClient(create_app(path)) as other:
        assert buyer.get(url).status_code == 401
        sign_in(buyer, "buyer01")
        initial = buyer.get(url).json()
        assert {notice["status"] for notice in initial} == {"待取件", "已签收", "运输异常"}
        assert all(notice["unread"] for notice in initial)
        assert not any(notice["order_number"] == "PE-1001" for notice in initial)
        sign_in(other, "buyer02")
        assert {notice["order_number"] for notice in other.get(url).json()} == {"PE-2001"}
        assert other.post(url + "/read", json={"ids": [initial[0]["id"]]}).status_code == 404
        sign_in(other, "support01")
        assert other.get(url).status_code == 403
        assert other.post(url + "/read", json={"ids": [initial[0]["id"]]}).status_code == 403

        ids = [notice["id"] for notice in initial]
        assert buyer.post(url + "/read", json={"ids": [*ids, "f" * 64]}).status_code == 404
        assert all(notice["unread"] for notice in buyer.get(url).json())
        assert buyer.post(url + "/read", json={"ids": ids}).status_code == 204
        assert buyer.post(url + "/read", json={"ids": ids}).status_code == 204
        change(path, "advance")
        assert all(notice["id"] in ids for notice in buyer.get(url).json())
        change(path, "advance")

    with TestClient(create_app(path)) as buyer:
        sign_in(buyer, "buyer01")
        unread, = [notice for notice in buyer.get(url).json() if notice["unread"]]
        assert unread["order_number"] == "PE-1001" and unread["status"] == "待取件"
        change(path, "reset")
        assert buyer.get(url).json() == [{**notice, "unread": False} for notice in initial]


def test_map_configuration_and_proxy(tmp_path, monkeypatch):
    """浏览器只获得 Web Key，代理固定向高德转发并保留后端安全密钥。"""
    import httpx

    monkeypatch.setattr(amap, "LOCAL_CONFIG", tmp_path / ".env.amap")
    monkeypatch.setenv("AMAP_WEB_KEY", "test-public-key")
    monkeypatch.delenv("AMAP_SECURITY_CODE", raising=False)
    with TestClient(create_app(tmp_path / "map.db")) as client:
        assert client.get("/api/maps/config").status_code == 401
        sign_in(client, "buyer01")
        assert client.get("/api/maps/config").json() == {"key": None}
        amap.LOCAL_CONFIG.write_text('{"AMAP_SECURITY_CODE": "test-private-code"}', encoding="utf-8")
        assert client.get("/api/maps/config").json() == {"key": "test-public-key"}
        monkeypatch.setenv("AMAP_SECURITY_CODE", "test-private-code")
        assert client.get("/api/maps/config").json() == {"key": "test-public-key"}

        def upstream(url, *, params, timeout):
            assert url == "https://restapi.amap.com/v3/example"
            assert dict(params) == {"key": "test-public-key", "jscode": "test-private-code"}
            return httpx.Response(200, json={"status": "1"})

        monkeypatch.setattr(httpx, "get", upstream)
        response = client.get("/_AMapService/v3/example?jscode=overridden")
        assert response.json() == {"status": "1"}
        assert client.get("/_AMapService/v3/example?key=other").status_code == 403

        sign_in(client, "support01")
        assert client.get("/api/maps/config").json() == {"key": "test-public-key"}
        assert client.get("/_AMapService/v3/example").json() == {"status": "1"}
        assert client.get("/api/orders/PE-1001/tracking").status_code == 403
