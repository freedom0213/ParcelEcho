from app.auth.models import Account
from app.auth.repository import find_account
from app.auth.service import hash_password
from demo.seed import DEMO_PASSWORD


def sign_in_as_admin(client):
    """为管理功能的回归用例准备独立的测试管理员。"""
    with client.app.state.sessions() as db:
        if find_account(db, "test-admin") is None:
            db.add(Account(username="test-admin", display_name="测试管理员", role="admin",
                           password_hash=hash_password(DEMO_PASSWORD)))
            db.commit()
    assert client.post("/api/auth/login", json={
        "username": "test-admin", "password": DEMO_PASSWORD, "expected_role": "support",
    }).is_success
