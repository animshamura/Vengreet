from app.core.config import settings
from tests.conftest import PW


def test_login_me_and_permissions(client, login, world):
    h = login.headers("vm_a@example.com")
    me = client.get("/api/v1/auth/me", headers=h).json()
    assert me["role"] == "vendor_manager" and "vendor:manage" in me["permissions"]
    assert "user:manage" not in me["permissions"]


def test_bad_password_and_unknown_user_same_response(client, world):
    r1 = client.post("/api/v1/auth/login", json={"email": "vm_a@example.com", "password": "x" * 14})
    r2 = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "x" * 14})
    assert r1.status_code == r2.status_code == 401 and r1.json() == r2.json()


def test_lockout_after_repeated_failures(client, world):
    for _ in range(settings.max_failed_logins):
        client.post("/api/v1/auth/login", json={"email": "vm_a@example.com", "password": "wrong-wrong-wrong"})
    r = client.post("/api/v1/auth/login", json={"email": "vm_a@example.com", "password": PW})
    assert r.status_code == 423


def test_inactive_user_cannot_login(client, make_user, make_org):
    make_user("off@example.com", "company_admin", make_org("zeta"), active=False)
    r = client.post("/api/v1/auth/login", json={"email": "off@example.com", "password": PW})
    assert r.status_code == 401


def test_refresh_rotation_and_reuse_detection(client, login, world):
    t1 = login("vm_a@example.com")
    t2 = client.post("/api/v1/auth/refresh", json={"refresh_token": t1["refresh_token"]}).json()
    assert t2["refresh_token"] != t1["refresh_token"]
    # replaying the old token => rejected AND whole family revoked
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t1["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t2["refresh_token"]}).status_code == 401


def test_logout_revokes_refresh(client, login, world):
    t = login("vm_a@example.com")
    assert client.post("/api/v1/auth/logout", json={"refresh_token": t["refresh_token"]}).status_code == 204
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401


def test_refresh_token_not_accepted_as_access(client, login, world):
    t = login("vm_a@example.com")
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t['refresh_token']}"})
    assert r.status_code == 401
