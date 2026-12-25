from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require, tenant_org_id
from app.core.db import get_db
from app.core.permissions import Role
from app.models import Organization, Property, User
from app.schemas.common import Page
from app.schemas.properties import PropertyCreate, PropertyOut, PropertyUpdate
from app.services import audit

router = APIRouter(prefix="/properties", tags=["properties"])


def get_property(db: Session, actor: User, property_id: str) -> Property:
    q = select(Property).where(Property.id == property_id)
    if actor.role != Role.SUPER_ADMIN:
        q = q.where(Property.org_id == actor.org_id)
    prop = db.scalar(q)
    if not prop:
        raise HTTPException(404, "Not found")
    return prop


@router.post("", response_model=PropertyOut, status_code=201)
def create_property(body: PropertyCreate, request: Request,
                    actor: User = Depends(require("workorder:manage")),
                    db: Session = Depends(get_db)):
    org_id = tenant_org_id(actor, body.org_id)
    if not org_id or not db.get(Organization, org_id):
        raise HTTPException(422, "Valid org_id required")
    prop = Property(org_id=org_id, **body.model_dump(exclude={"org_id"}))
    db.add(prop)
    db.flush()
    audit.record(db, org_id=org_id, actor_id=actor.id, action="property.created",
                 entity_type="property", entity_id=prop.id, ip=client_ip(request))
    db.commit()
    return prop


@router.get("", response_model=Page)
def list_properties(q: str | None = None, occupancy_status: str | None = None,
                    org_id: str | None = None, limit: int = Query(50, ge=1, le=200),
                    offset: int = Query(0, ge=0), actor: User = Depends(require("workorder:read")),
                    db: Session = Depends(get_db)):
    stmt = select(Property)
    scope = tenant_org_id(actor, org_id)
    if scope:
        stmt = stmt.where(Property.org_id == scope)
    if occupancy_status:
        stmt = stmt.where(Property.occupancy_status == occupancy_status)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Property.address).like(like),
                              func.lower(Property.city).like(like),
                              func.lower(Property.postal_code).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Property.address).limit(limit).offset(offset)).all()
    return Page(items=[PropertyOut.model_validate(r) for r in rows], total=total,
                limit=limit, offset=offset)


@router.get("/{property_id}", response_model=PropertyOut)
def read_property(property_id: str, actor: User = Depends(require("workorder:read")),
                  db: Session = Depends(get_db)):
    return get_property(db, actor, property_id)


@router.patch("/{property_id}", response_model=PropertyOut)
def update_property(property_id: str, body: PropertyUpdate, request: Request,
                    actor: User = Depends(require("workorder:manage")),
                    db: Session = Depends(get_db)):
    prop = get_property(db, actor, property_id)
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(prop, key, value)
    audit.record(db, org_id=prop.org_id, actor_id=actor.id, action="property.updated",
                 entity_type="property", entity_id=prop.id,
                 details={"fields": sorted(changes)}, ip=client_ip(request))
    db.commit()
    return prop
