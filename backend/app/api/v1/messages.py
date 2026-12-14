from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require, tenant_org_id
from app.core.db import get_db
from app.core.permissions import Role
from app.core.time import utcnow
from app.models import Message, User
from app.schemas.common import Page
from app.schemas.vendors import MessageOut

router = APIRouter(prefix="/messages", tags=["messages"])


@router.get("", response_model=Page)
def inbox(direction: str | None = Query(None, pattern="^(inbound|outbound)$"), unread: bool = False,
          vendor_id: str | None = None, org_id: str | None = None,
          limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
          actor: User = Depends(require("communication:read")), db: Session = Depends(get_db)):
    stmt = select(Message)
    scope = tenant_org_id(actor, org_id)
    if scope:
        stmt = stmt.where(Message.org_id == scope)
    if direction:
        stmt = stmt.where(Message.direction == direction)
    if vendor_id:
        stmt = stmt.where(Message.vendor_id == vendor_id)
    if unread:
        stmt = stmt.where(Message.direction == "inbound", Message.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Message.created_at.desc()).limit(limit).offset(offset)).all()
    return Page(items=[MessageOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("/{message_id}/read", response_model=MessageOut)
def mark_read(message_id: str, actor: User = Depends(require("communication:read")), db: Session = Depends(get_db)):
    q = select(Message).where(Message.id == message_id, Message.direction == "inbound")
    if actor.role != Role.SUPER_ADMIN:
        q = q.where(Message.org_id == actor.org_id)
    m = db.scalar(q)
    if not m:
        raise HTTPException(404, "Not found")
    if m.read_at is None:
        m.read_at = utcnow()
        db.commit()
    return m
