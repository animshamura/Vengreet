"""Vendor-facing portal. Every query is pinned to the vendor linked to the logged-in portal user."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require
from app.core.db import get_db
from app.core.time import utcnow
from app.models import Message, Task, TaskOffer, User, Vendor
from app.models.task import ASSIGNED_STATUSES
from app.schemas.tasks import OfferRespond, ProgressIn
from app.services import dispatch
from app.core.time import aware
from app.schemas.common import Page
from app.schemas.vendors import MessageOut, PortalSend, VendorOut
from app.services.messaging import record_inbound
from app.core.ratelimit import portal_limiter

router = APIRouter(prefix="/portal", tags=["vendor-portal"])


def my_vendor(user: User = Depends(require("portal:use")), db: Session = Depends(get_db)) -> Vendor:
    v = db.scalar(select(Vendor).where(Vendor.portal_user_id == user.id, Vendor.deleted_at.is_(None),
                                       Vendor.org_id == user.org_id))
    if not v:
        raise HTTPException(404, "No vendor linked to this login")
    return v


@router.get("/me", response_model=VendorOut)
def me(v: Vendor = Depends(my_vendor)):
    o = VendorOut.model_validate(v)
    o.has_portal_login = True
    return o


@router.get("/messages", response_model=Page)
def my_messages(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                v: Vendor = Depends(my_vendor), db: Session = Depends(get_db)):
    # Vendors only see what was sent on the portal channel or by them; email/SMS copies stay internal-facing
    stmt = select(Message).where(Message.vendor_id == v.id, Message.channel == "portal")
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Message.created_at.desc()).limit(limit).offset(offset)).all()
    return Page(items=[MessageOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("/messages", response_model=MessageOut, status_code=201)
def send(body: PortalSend, request: Request, user: User = Depends(require("portal:use")),
         v: Vendor = Depends(my_vendor), db: Session = Depends(get_db)):
    portal_limiter.check(f"portal:{v.id}")
    msg, _ = record_inbound(db, vendor=v, channel="portal", body=body.body, subject=body.subject, sender_id=user.id)
    db.commit()
    return msg


@router.post("/messages/{message_id}/read", response_model=MessageOut)
def read(message_id: str, v: Vendor = Depends(my_vendor), db: Session = Depends(get_db)):
    m = db.scalar(select(Message).where(Message.id == message_id, Message.vendor_id == v.id,
                                        Message.channel == "portal", Message.direction == "outbound"))
    if not m:
        raise HTTPException(404, "Not found")
    if m.read_at is None:
        m.read_at = utcnow()
        db.commit()
    return m


def _guard(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except dispatch.DispatchError as e:
        raise HTTPException(e.status, e.detail)


def _vendor_view(t: Task) -> dict:
    """What a vendor may see of a task. The budget is internal and never shown."""
    return {"id": t.id, "ref": dispatch.ref(t), "title": t.title, "description": t.description, "due_at": t.due_at,
            "priority": t.priority, "status": t.status, "progress_percent": t.progress_percent,
            "agreed_price_cents": t.agreed_price_cents}


@router.get("/offers")
def my_offers(v: Vendor = Depends(my_vendor), db: Session = Depends(get_db)):
    now = utcnow()
    offers = db.scalars(select(TaskOffer).where(TaskOffer.vendor_id == v.id, TaskOffer.status == "sent",
                                                TaskOffer.expires_at > now).order_by(TaskOffer.sent_at.desc())).all()
    return [{"offer_id": o.id, "expires_at": o.expires_at, "task": _vendor_view(db.get(Task, o.task_id))} for o in offers]


@router.post("/offers/{offer_id}/respond")
def respond_offer(offer_id: str, body: OfferRespond, v: Vendor = Depends(my_vendor), db: Session = Depends(get_db),
                  user: User = Depends(require("portal:use"))):
    portal_limiter.check(f"portal:{v.id}")
    o = db.scalar(select(TaskOffer).where(TaskOffer.id == offer_id, TaskOffer.vendor_id == v.id))
    if not o:
        raise HTTPException(404, "Not found")
    task = db.get(Task, o.task_id)
    if body.accept:
        result = _guard(dispatch.accept_offer, db, task, o, body.price_cents, "portal", "vendor", user.id)
    else:
        _guard(dispatch.decline_offer, db, task, o, "portal", "declined", "vendor", user.id)
        result = "declined"
    db.commit()
    return {"result": result}


@router.get("/tasks")
def my_tasks(v: Vendor = Depends(my_vendor), db: Session = Depends(get_db)):
    rows = db.scalars(select(Task).where(Task.assigned_vendor_id == v.id,
                                         Task.status.in_(ASSIGNED_STATUSES)).order_by(Task.due_at)).all()
    return [_vendor_view(t) for t in rows]


@router.post("/tasks/{task_id}/progress")
def task_progress(task_id: str, body: ProgressIn, v: Vendor = Depends(my_vendor), db: Session = Depends(get_db),
                  user: User = Depends(require("portal:use"))):
    portal_limiter.check(f"portal:{v.id}")
    t = db.scalar(select(Task).where(Task.id == task_id, Task.assigned_vendor_id == v.id))
    if not t:
        raise HTTPException(404, "Not found")
    _guard(dispatch.vendor_progress, db, t, percent=body.percent, done=body.done, note=body.note, via="portal",
           blocked=body.blocked, actor_id=user.id)
    db.commit()
    return _vendor_view(t)
