import pytest
from sqlalchemy import text

from app.models import AuditLog


def test_chain_verifies_and_records_actions(client, login, world):
    h = login.headers("admin_a@example.com")
    client.post("/api/v1/users", headers=h, json={"email": "q@example.com", "full_name": "Q",
                "password": "another-long-password", "role": "qc_inspector"})
    actions = [l["action"] for l in client.get("/api/v1/audit-logs", headers=h).json()["items"]]
    assert "user.created" in actions and "auth.login" in actions
    assert client.get("/api/v1/audit-logs/verify", headers=h).json()["valid"] is True


def test_tampering_is_detected(client, login, world, Session):
    h = login.headers("admin_a@example.com")
    with Session() as db:
        db.execute(text("UPDATE audit_logs SET action='auth.nothing_happened' WHERE action='auth.login'"))
        db.commit()
    res = client.get("/api/v1/audit-logs/verify", headers=h).json()
    assert res["valid"] is False and res["first_invalid_seq"] is not None


def test_orm_blocks_update_and_delete(client, login, world, Session):
    login("admin_a@example.com")
    with Session() as db:
        row = db.query(AuditLog).first()
        row.action = "x"
        with pytest.raises(RuntimeError):
            db.flush()
        db.rollback()
        row = db.query(AuditLog).first()
        db.delete(row)
        with pytest.raises(RuntimeError):
            db.flush()
