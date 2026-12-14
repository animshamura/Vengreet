from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, require
from app.core.db import get_db
from app.core.permissions import Role
from app.core.security import hash_password
from app.models import Organization, User
from app.schemas.common import OrgCreate, OrgOut
from app.services import audit

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrgOut, status_code=201)
def create_org(body: OrgCreate, request: Request, actor: User = Depends(require("org:manage")),
               db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.admin_email.lower())):
        raise HTTPException(409, "Admin email already in use")
    org = Organization(name=body.name, slug=body.slug)
    db.add(org)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Slug already in use")
    admin = User(org_id=org.id, email=body.admin_email.lower(), full_name=body.admin_full_name,
                 password_hash=hash_password(body.admin_password), role=Role.COMPANY_ADMIN)
    db.add(admin)
    db.flush()
    ip = client_ip(request)
    audit.record(db, org_id=org.id, actor_id=actor.id, action="org.created", entity_type="organization",
                 entity_id=org.id, details={"slug": org.slug}, ip=ip)
    audit.record(db, org_id=org.id, actor_id=actor.id, action="user.created", entity_type="user",
                 entity_id=admin.id, details={"role": admin.role}, ip=ip)
    db.commit()
    return org


@router.get("", response_model=list[OrgOut])
def list_orgs(user: User = Depends(require("org:read")), db: Session = Depends(get_db)):
    q = select(Organization).order_by(Organization.name)
    if user.role != Role.SUPER_ADMIN:
        q = q.where(Organization.id == user.org_id)
    return db.scalars(q).all()


@router.get("/{org_id}", response_model=OrgOut)
def get_org(org_id: str, user: User = Depends(require("org:read")), db: Session = Depends(get_db)):
    if user.role != Role.SUPER_ADMIN and user.org_id != org_id:
        raise HTTPException(404, "Not found")
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Not found")
    return org
