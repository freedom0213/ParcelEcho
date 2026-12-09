import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth.models import AccountAudit
from app.auth.repository import find_account
from app.auth.service import COOKIE_NAME, initialize_admin
from app.main import create_app
from conftest import sign_in_as_admin
from demo.seed import DEMO_PASSWORD
from test_knowledge import DOCUMENTS, SEARCH, publish, sign_in, upload


def test_first_admin_password_gate_and_session_rotation(tmp_path):
    """验证首位管理员的创建、首次改密、旧会话撤销及停用门禁。"""
    app = create_app(tmp_path / "roles.db")
    with TestClient(app) as client:
        with app.state.sessions() as db:
            with pytest.raises(HTTPException, match="不能提升"):
                initialize_admin(db, "support01", "原客服", "isolated-temp-password")
            db.rollback()
            assert initialize_admin(db, "new-admin", "首位管理员", "isolated-temp-password")
            assert not initialize_admin(db, "new-admin", "不能覆盖", "different-temp-password")
            assert find_account(db, "new-admin").display_name == "首位管理员"
        login = client.post("/api/auth/login", json={
            "username": "new-admin", "password": "isolated-temp-password", "expected_role": "support",
        })
        assert login.json()["must_change_password"]
        old_token = client.cookies.get(COOKIE_NAME)
        assert client.get("/api/auth/me").json()["must_change_password"]
        assert client.get("/api/support/tickets").json()["detail"]["code"] == "password_change_required"
        assert client.get("/api/support/prompts").status_code == 403
        response = client.post("/api/auth/password", json={
            "current_password": "isolated-temp-password", "new_password": "isolated-new-password",
        })
        assert response.is_success and not response.json()["must_change_password"]
        assert client.get("/api/support/tickets").is_success
        assert client.get("/api/support/prompts").is_success
        assert client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={old_token}"}).status_code == 401
        with app.state.sessions() as db:
            rows = list(db.scalars(select(AccountAudit).order_by(AccountAudit.id)))
            assert [row.action for row in rows] == ["admin_initialized", "password_changed"]
            account = find_account(db, "new-admin")
            account.enabled = False
            db.commit()
        assert client.get("/api/auth/me").status_code == 401


def test_ordinary_staff_reads_only_published_knowledge_and_business_data(tmp_path):
    """普通客服可以办工单，但不能访问全局追踪或知识管理功能。"""
    with TestClient(create_app(tmp_path / "staff.db")) as client:
        sign_in_as_admin(client)
        document_id = upload(client).json()["document"]["id"]
        document = f"{DOCUMENTS}/{document_id}"
        assert publish(client, document, 1, None).is_success
        assert upload(client, "当前未发布的草稿", path=document + "/versions").is_success
        sign_in(client, "support01")
        assert client.get("/api/support/tickets").is_success
        assert client.get("/api/support/assistant").status_code == 403
        assert client.get("/api/support/prompts").status_code == 403
        assert client.post(SEARCH, json={"query": "物流"}).status_code == 403
        assert upload(client).status_code == 403
        assert [row["version"] for row in client.get(document + "/versions").json()] == [1]
        assert client.get(document + "/versions/1/chunks").is_success
        assert client.get(document + "/versions/2/chunks").status_code == 404
        assert client.post("/api/auth/login", json={
            "username": "buyer01", "password": DEMO_PASSWORD, "expected_role": "support",
        }).status_code == 403
