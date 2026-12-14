from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require, tenant_org_id
from app.core.db import get_db
from app.core.permissions import Role
from app.models import AuditLog, User
from app.schemas.common import AuditOut, Page
from app.services import audit

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=Page)
def list_logs(org_id: str | None = None, action: str | None = None,
              limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
              actor: User = Depends(require("audit:read")), db: Session = Depends(get_db)):
    q = select(AuditLog)
    scope = tenant_org_id(actor, org_id)
    if actor.role != Role.SUPER_ADMIN or scope:
        q = q.where(AuditLog.org_id == scope)
    if action:
        q = q.where(AuditLog.action == action)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(AuditLog.seq.desc()).limit(limit).offset(offset)).all()
    return Page(items=[AuditOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/verify")
def verify(org_id: str | None = None, actor: User = Depends(require("audit:read")),
           db: Session = Depends(get_db)):
    return audit.verify_chain(db, tenant_org_id(actor, org_id))
