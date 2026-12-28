import fakeredis
import pytest
from fastapi import HTTPException

from app.core import ratelimit
from app.models import Task, Vendor


def test_invoice_flow_and_isolation(client, Session, world, login):
    a, b = login.headers("admin_a@example.com"), login.headers("admin_b@example.com")
    with Session() as db:
        v = Vendor(org_id=world["org_a"], name="V")
        db.add(v); db.flush()
        t = Task(org_id=world["org_a"], title="T", status="open", created_by=world["admin_a"])
        db.add(t); db.commit()
        vid, tid = v.id, t.id
    body = {"task_id": tid, "amount_cents": 5000}
    assert client.post("/api/v1/invoices", json=body, headers=a).status_code == 409
    with Session() as db:
        t = db.get(Task, tid); t.status, t.assigned_vendor_id = "completed", vid; db.commit()
    assert client.post("/api/v1/invoices", json=body, headers=b).status_code == 404
    inv = client.post("/api/v1/invoices", json=body, headers=a).json()
    assert client.post("/api/v1/invoices", json=body, headers=a).status_code == 409
    url = f"/api/v1/invoices/{inv['id']}"
    assert client.post(url + "/pay", json={"payment_reference": "x"}, headers=a).status_code == 409
    assert client.post(url + "/approve", headers=b).status_code == 404
    assert client.post(url + "/approve", headers=login.headers("vm_a@example.com")).status_code == 403
    assert client.post(url + "/approve", headers=a).json()["status"] == "approved"
    assert client.post(url + "/pay", json={"payment_reference": "BANK-1"}, headers=a).json()["status"] == "paid"


def test_document_upload(client, world, login):
    a, b = login.headers("admin_a@example.com"), login.headers("admin_b@example.com")
    v = client.post("/api/v1/vendors", json={"name": "V"}, headers=a).json()
    d = client.post(f"/api/v1/vendors/{v['id']}/documents", json={"doc_type": "insurance"}, headers=a).json()
    url = f"/api/v1/vendors/{v['id']}/documents/{d['id']}/file"
    assert client.put(url, files={"file": ("x.pdf", b"<html>")}, headers=a).status_code == 415
    assert client.put(url, files={"file": ("x.pdf", b"%PDF-" + b"0" * 5_300_000)}, headers=a).status_code == 413
    assert client.put(url, files={"file": ("x.pdf", b"%PDF-1.4 hi")}, headers=a).json()["file_name"] == "x.pdf"
    r = client.get(url, headers=a)
    assert r.content == b"%PDF-1.4 hi" and "attachment" in r.headers["content-disposition"]
    assert client.get(url, headers=b).status_code == 404


def test_redis_limit_is_shared(monkeypatch):
    monkeypatch.setattr(ratelimit, "_redis", fakeredis.FakeRedis())
    one, two = ratelimit.RateLimiter(2, name="t"), ratelimit.RateLimiter(2, name="t")  # two "processes"
    one.check("k"); two.check("k")
    with pytest.raises(HTTPException):
        one.check("k")
    assert ratelimit.claim_run("m", 60) and not ratelimit.claim_run("m", 60)
