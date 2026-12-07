import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from demo.seed import DEMO_PASSWORD


@pytest.fixture
def client(tmp_path):
    """每次测试使用独立数据库，避免改动本机演示账号。"""
    with TestClient(create_app(tmp_path / "test.db")) as http:
        yield http


def sign_in(client, username):
    response = client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD})
    assert response.status_code == 200
    return response.json()


def test_login_and_logout(client):
    assert client.get("/api/orders").status_code == 401
    assert client.post("/api/auth/login", json={"username": "buyer01", "password": "wrong"}).status_code == 401
    assert sign_in(client, "buyer01")["role"] == "buyer"
    assert client.get("/api/auth/me").json()["username"] == "buyer01"
    old = client.cookies.get("parcel_session")
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me", headers={"Cookie": f"parcel_session={old}"}).status_code == 401


@pytest.mark.parametrize(("username", "role", "other_role"), [
    ("buyer01", "buyer", "support"),
    ("support01", "support", "buyer"),
])
def test_login_entry_does_not_create_or_rotate_session_for_wrong_role(client, username, role, other_role):
    credentials = {"username": username, "password": DEMO_PASSWORD}
    url = "/api/auth/login"
    rejected = client.post(url, json={**credentials, "expected_role": other_role})
    assert rejected.status_code == 403
    assert "set-cookie" not in rejected.headers
    assert client.get("/api/auth/me").status_code == 401

    assert client.post(url, json={**credentials, "expected_role": role}).json()["role"] == role
    existing_session = client.cookies.get("parcel_session")
    assert client.post(url, json={**credentials, "expected_role": other_role}).status_code == 403
    assert client.cookies.get("parcel_session") == existing_session
    assert client.get("/api/auth/me").json()["role"] == role


def test_buyer_ownership(client):
    sign_in(client, "buyer01")
    assert {o["number"] for o in client.get("/api/orders").json()} == {
        "PE-1001", "PE-1002", "PE-1003", "PE-1004", "PE-1005",
    }
    assert client.get("/api/orders/PE-1001").json()["tracking_number"] == "YD-5308"
    assert client.get("/api/support/tickets").status_code == 403
    sign_in(client, "buyer02")
    assert [o["number"] for o in client.get("/api/orders").json()] == ["PE-2001"]
    foreign = client.get("/api/orders/PE-1001")
    missing = client.get("/api/orders/UNKNOWN")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()


def test_staff_role(client):
    assert sign_in(client, "support01")["role"] == "support"
    assert client.get("/api/support/tickets").json() == []
    assert client.get("/api/orders").status_code == 403


def test_restart_preserves_orders_and_session(tmp_path):
    """重复启动幂等加载种子，并能恢复之前的登录身份。"""
    path = tmp_path / "restart.db"
    with TestClient(create_app(path)) as first:
        sign_in(first, "buyer01")
        token = first.cookies.get("parcel_session")
        orders = first.get("/api/orders").json()
    with TestClient(create_app(path)) as second:
        assert second.get("/api/orders", headers={"Cookie": f"parcel_session={token}"}).json() == orders
