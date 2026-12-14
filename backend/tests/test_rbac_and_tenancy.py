from tests.conftest import PW

NEW = {"email": "new@example.com", "full_name": "New", "password": PW + "!", "role": "qc_inspector"}


def test_unauthenticated_is_401(client):
    assert client.get("/api/v1/users").status_code == 401


def test_vendor_manager_cannot_manage_users(client, login, world):
    h = login.headers("vm_a@example.com")
    assert client.post("/api/v1/users", json=NEW, headers=h).status_code == 403


def test_auditor_reads_audit_but_cannot_write(client, login, world):
    h = login.headers("aud_a@example.com")
    assert client.get("/api/v1/audit-logs", headers=h).status_code == 200
    assert client.post("/api/v1/users", json=NEW, headers=h).status_code == 403


def test_vendor_manager_cannot_read_audit(client, login, world):
    assert client.get("/api/v1/audit-logs", headers=login.headers("vm_a@example.com")).status_code == 403


def test_only_super_admin_creates_orgs(client, login, world):
    body = {"name": "Initech", "slug": "initech", "admin_email": "boss@initech.com",
            "admin_full_name": "Boss", "admin_password": PW}
    assert client.post("/api/v1/organizations", json=body, headers=login.headers("admin_a@example.com")).status_code == 403
    r = client.post("/api/v1/organizations", json=body, headers=login.headers("root@example.com"))
    assert r.status_code == 201
    assert client.post("/api/v1/auth/login", json={"email": "boss@initech.com", "password": PW}).status_code == 200


def test_company_admin_cannot_create_super_admin(client, login, world):
    h = login.headers("admin_a@example.com")
    assert client.post("/api/v1/users", json={**NEW, "role": "super_admin"}, headers=h).status_code == 403


def test_user_list_is_tenant_scoped(client, login, world):
    h = login.headers("admin_a@example.com")
    items = client.get("/api/v1/users", headers=h).json()["items"]
    assert items and all(u["org_id"] == world["org_a"] for u in items)
    # org_id query param must not widen scope for non-super-admins
    items = client.get(f"/api/v1/users?org_id={world['org_b']}", headers=h).json()["items"]
    assert all(u["org_id"] == world["org_a"] for u in items)


def test_cross_tenant_user_access_is_404(client, login, world):
    h = login.headers("admin_a@example.com")
    victim = world["vm_b"]
    assert client.patch(f"/api/v1/users/{victim}", json={"is_active": False}, headers=h).status_code == 404
    assert client.delete(f"/api/v1/users/{victim}", headers=h).status_code == 404


def test_cannot_create_user_in_other_org(client, login, world):
    h = login.headers("admin_a@example.com")
    r = client.post("/api/v1/users", json={**NEW, "org_id": world["org_b"]}, headers=h)
    assert r.status_code == 201 and r.json()["org_id"] == world["org_a"]


def test_cannot_read_other_org(client, login, world):
    h = login.headers("admin_a@example.com")
    assert client.get(f"/api/v1/organizations/{world['org_b']}", headers=h).status_code == 404
    assert [o["id"] for o in client.get("/api/v1/organizations", headers=h).json()] == [world["org_a"]]


def test_audit_logs_tenant_scoped(client, login, world):
    client.post("/api/v1/auth/login", json={"email": "admin_b@example.com", "password": PW})
    h = login.headers("admin_a@example.com")
    logs = client.get("/api/v1/audit-logs", headers=h).json()["items"]
    assert logs and all(l["org_id"] == world["org_a"] for l in logs)


def test_cannot_deactivate_self(client, login, world):
    h = login.headers("admin_a@example.com")
    assert client.patch(f"/api/v1/users/{world['admin_a']}", json={"is_active": False}, headers=h).status_code == 409


def test_pagination(client, login, world):
    h = login.headers("admin_a@example.com")
    page = client.get("/api/v1/users?limit=1&offset=1", headers=h).json()
    assert page["limit"] == 1 and len(page["items"]) == 1 and page["total"] == 3
