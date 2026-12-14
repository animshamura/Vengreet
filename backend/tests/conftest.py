import os

os.environ["BCRYPT_ROUNDS"] = "4"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import get_db
from app.core.permissions import Role
from app.core.ratelimit import login_limiter
from app.core.security import hash_password
from app.main import app
from app.models import Base, Organization, User

PW = "correct-horse-battery"


@pytest.fixture()
def Session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def client(Session):
    login_limiter.reset()

    def _db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(Session):
    def _make(email, role, org_id=None, active=True):
        with Session() as db:
            u = User(org_id=org_id, email=email, full_name=email.split("@")[0],
                     password_hash=hash_password(PW), role=role, is_active=active)
            db.add(u)
            db.commit()
            return u.id
    return _make


@pytest.fixture()
def make_org(Session):
    def _make(slug):
        with Session() as db:
            o = Organization(name=slug.title(), slug=slug)
            db.add(o)
            db.commit()
            return o.id
    return _make


@pytest.fixture()
def login(client):
    def _login(email, password=PW):
        r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return r.json()

    def _headers(email):
        return {"Authorization": f"Bearer {_login(email)['access_token']}"}
    _login.headers = _headers
    return _login


@pytest.fixture()
def world(make_org, make_user):
    """Two orgs, each with an admin + vendor manager + auditor; plus a super admin."""
    a, b = make_org("acme"), make_org("globex")
    ids = {"org_a": a, "org_b": b}
    ids["super"] = make_user("root@example.com", Role.SUPER_ADMIN)
    for tag, org in (("a", a), ("b", b)):
        ids[f"admin_{tag}"] = make_user(f"admin_{tag}@example.com", Role.COMPANY_ADMIN, org)
        ids[f"vm_{tag}"] = make_user(f"vm_{tag}@example.com", Role.VENDOR_MANAGER, org)
        ids[f"aud_{tag}"] = make_user(f"aud_{tag}@example.com", Role.AUDITOR, org)
    return ids
