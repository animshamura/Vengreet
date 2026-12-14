from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require, tenant_org_id
from app.core.db import get_db
from app.core.permissions import Role
from app.core.security import hash_password
from app.core.time import utcnow
from app.models import Organization, User
from app.schemas.common import Page, UserCreate, UserOut, UserUpdate
from app.services import audit

router = APIRouter(prefix="/users", tags=["users"])


def _get_scoped(db: Session, actor: User, user_id: str) -> User:
    q = select(User).where(User.id == user_id, User.deleted_at.is_(None))
    org = tenant_org_id(actor)
    if actor.role != Role.SUPER_ADMIN:
        q = q.where(User.org_id == org)
    target = db.scalar(q)
    if not target:
        raise HTTPException(404, "Not found")  # 404, not 403: don't reveal cross-tenant existence
    return target


def _check_role_grant(actor: User, role: str) -> None:
    if role == Role.SUPER_ADMIN and actor.role != Role.SUPER_ADMIN:
        raise HTTPException(403, "Cannot grant super_admin")


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, request: Request, actor: User = Depends(require("user:manage")),
                db: Session = Depends(get_db)):
    _check_role_grant(actor, body.role)
    if body.role == Role.SUPER_ADMIN:
        org_id = None
    else:
        org_id = tenant_org_id(actor, body.org_id)
        if not org_id or not db.get(Organization, org_id):
            raise HTTPException(422, "Valid org_id required")
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Email already in use")
    user = User(org_id=org_id, email=body.email.lower(), full_name=body.full_name,
                password_hash=hash_password(body.password), role=body.role)
    db.add(user)
    db.flush()
    audit.record(db, org_id=org_id, actor_id=actor.id, action="user.created", entity_type="user",
                 entity_id=user.id, details={"role": user.role}, ip=client_ip(request))
    db.commit()
    return user


@router.get("", response_model=Page)
def list_users(org_id: str | None = None, role: str | None = None,
               limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
               actor: User = Depends(require("user:read")), db: Session = Depends(get_db)):
    q = select(User).where(User.deleted_at.is_(None))
    scope = tenant_org_id(actor, org_id)
    if scope:
        q = q.where(User.org_id == scope)
    if role:
        q = q.where(User.role == role)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(User.created_at).limit(limit).offset(offset)).all()
    return Page(items=[UserOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, request: Request,
                actor: User = Depends(require("user:manage")), db: Session = Depends(get_db)):
    target = _get_scoped(db, actor, user_id)
    changes = body.model_dump(exclude_unset=True)
    if "role" in changes:
        _check_role_grant(actor, changes["role"])
        if (changes["role"] == Role.SUPER_ADMIN) != (target.org_id is None):
            raise HTTPException(422, "Cannot convert between org users and super admins")
    if target.id == actor.id and (changes.get("is_active") is False or
                                  ("role" in changes and changes["role"] != actor.role)):
        raise HTTPException(409, "Cannot demote or deactivate yourself")
    for k, v in changes.items():
        setattr(target, k, v)
    audit.record(db, org_id=target.org_id, actor_id=actor.id, action="user.updated", entity_type="user",
                 entity_id=target.id, details=jsonable(changes), ip=client_ip(request))
    db.commit()
    return target


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: str, request: Request, actor: User = Depends(require("user:manage")),
                db: Session = Depends(get_db)):
    target = _get_scoped(db, actor, user_id)
    if target.id == actor.id:
        raise HTTPException(409, "Cannot delete yourself")
    target.deleted_at, target.is_active = utcnow(), False
    audit.record(db, org_id=target.org_id, actor_id=actor.id, action="user.deleted", entity_type="user",
                 entity_id=target.id, ip=client_ip(request))
    db.commit()


def jsonable(d: dict) -> dict:
    return {k: (v.value if hasattr(v, "value") else v) for k, v in d.items()}
