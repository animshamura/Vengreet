from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require, tenant_org_id
from app.core.db import get_db
from app.core.permissions import Role
from app.core.time import aware, utcnow
from app.models import Call, Organization, Property, Task, TaskEvent, TaskOffer, User, Vendor
from app.schemas.common import Page
from app.schemas.tasks import (ApproveIn, AssignIn, CallOut, CompleteIn, OfferOut, PolicyIn, TaskCreate, TaskEventOut,
                               TaskOut, TaskUpdate)
from app.services import audit, dispatch
from app.services.dispatch import DispatchError

router = APIRouter(prefix="/tasks", tags=["tasks"])
policy_router = APIRouter(prefix="/automation", tags=["automation"])
calls_router = APIRouter(prefix="/calls", tags=["calls"])


def get_task(db: Session, actor: User, task_id: str) -> Task:
    q = select(Task).where(Task.id == task_id)
    if actor.role != Role.SUPER_ADMIN:
        q = q.where(Task.org_id == actor.org_id)
    t = db.scalar(q)
    if not t:
        raise HTTPException(404, "Not found")
    return t


def guard(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except DispatchError as e:
        raise HTTPException(e.status, e.detail)


def monitor_block(t: Task, policy: dict) -> dict:
    now = utcnow()
    due = aware(t.due_at)
    last = max([x for x in (aware(t.last_update_at), aware(t.assigned_at)) if x], default=None)
    if t.status in ("completed", "cancelled"):
        health = t.status
    elif due and due < now:
        health = "overdue"
    elif t.attention_reason or (due and (due - now).total_seconds() < policy["due_soon_hours"] * 3600
                                and t.status in ("open", "offered", "pending_approval")):
        health = "at_risk"
    elif last and t.status in ("assigned", "in_progress") and (now - last).total_seconds() > policy["stale_hours"] * 3600:
        health = "at_risk"
    else:
        health = "on_track"
    return {"health": health,
            "due_in_hours": round((due - now).total_seconds() / 3600, 1) if due else None,
            "hours_since_update": round((now - last).total_seconds() / 3600, 1) if last else None,
            "checkins_sent": t.checkin_count, "needs_human": t.attention_reason}


@router.post("", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, request: Request, actor: User = Depends(require("workorder:manage")),
                db: Session = Depends(get_db)):
    org_id = tenant_org_id(actor, body.org_id)
    if not org_id or not db.get(Organization, org_id):
        raise HTTPException(422, "Valid org_id required")
    if body.property_id:
        prop = db.scalar(select(Property).where(Property.id == body.property_id, Property.org_id == org_id))
        if not prop:
            raise HTTPException(422, "Valid property_id required")
    t = Task(org_id=org_id, created_by=actor.id, **body.model_dump(exclude={"org_id"}))
    db.add(t)
    db.flush()
    dispatch.log_event(db, t, "created", f"Task created: {t.title}", "user", actor.id,
                       {"agent_managed": t.agent_managed})
    if t.agent_managed:
        dispatch.dispatch_next(db, t)  # the agent starts immediately
    db.commit()
    return t


@router.get("", response_model=Page)
def list_tasks(status: str | None = None, vendor_id: str | None = None, property_id: str | None = None,
               needs_attention: bool = False,
               org_id: str | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
               actor: User = Depends(require("workorder:read")), db: Session = Depends(get_db)):
    stmt = select(Task)
    scope = tenant_org_id(actor, org_id)
    if scope:
        stmt = stmt.where(Task.org_id == scope)
    if status:
        stmt = stmt.where(Task.status == status)
    if vendor_id:
        stmt = stmt.where(Task.assigned_vendor_id == vendor_id)
    if property_id:
        stmt = stmt.where(Task.property_id == property_id)
    if needs_attention:
        stmt = stmt.where(Task.attention_reason.is_not(None))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Task.created_at.desc()).limit(limit).offset(offset)).all()
    return Page(items=[TaskOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/{task_id}")
def task_detail(task_id: str, actor: User = Depends(require("workorder:read")), db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    policy = dispatch.get_policy(db.get(Organization, t.org_id))
    offers = db.scalars(select(TaskOffer).where(TaskOffer.task_id == t.id).order_by(TaskOffer.sent_at)).all()
    events = db.scalars(select(TaskEvent).where(TaskEvent.task_id == t.id).order_by(TaskEvent.created_at)).all()
    return {"task": TaskOut.model_validate(t), "monitor": monitor_block(t, policy),
            "offers": [OfferOut.model_validate(o) for o in offers],
            "timeline": [TaskEventOut.model_validate(e) for e in events]}


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: str, body: TaskUpdate, request: Request, actor: User = Depends(require("workorder:manage")),
                db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    if t.status in ("completed", "cancelled"):
        raise HTTPException(409, f"Task is {t.status}")
    changes = body.model_dump(exclude_unset=True)
    if "property_id" in changes and changes["property_id"]:
        prop = db.scalar(select(Property).where(Property.id == changes["property_id"],
                                                Property.org_id == t.org_id))
        if not prop:
            raise HTTPException(422, "Valid property_id required")
    for k, v in changes.items():
        setattr(t, k, v)
    dispatch.log_event(db, t, "updated", "Task updated: " + ", ".join(sorted(changes)), "user", actor.id,
                       {"fields": sorted(changes)})
    db.commit()
    return t


@router.get("/{task_id}/candidates")
def task_candidates(task_id: str, actor: User = Depends(require("assignment:manage")), db: Session = Depends(get_db)):
    """Dry run: who the agent would approach, in order, and who is excluded and why. Contacts nobody."""
    t = get_task(db, actor, task_id)
    return dispatch.candidates(db, t, dispatch.get_policy(db.get(Organization, t.org_id)))


@router.post("/{task_id}/dispatch")
def dispatch_task(task_id: str, actor: User = Depends(require("assignment:manage")), db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    res = guard(dispatch.dispatch_next, db, t, actor_id=actor.id, actor_type="user")
    db.commit()
    return res


@router.post("/{task_id}/assign", response_model=TaskOut)
def assign_task(task_id: str, body: AssignIn, actor: User = Depends(require("assignment:manage")),
                db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    if t.status not in ("open", "offered", "pending_approval"):
        raise HTTPException(409, f"Task is {t.status}")
    guard(dispatch.assign, db, t, None, vendor_id=body.vendor_id, actor_type="user", actor_id=actor.id)
    db.commit()
    return t


@router.post("/{task_id}/approve", response_model=TaskOut)
def approve(task_id: str, body: ApproveIn, actor: User = Depends(require("approval:decide", "assignment:manage")),
            db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    guard(dispatch.approve_assignment, db, t, body.offer_id, actor.id)
    db.commit()
    return t


@router.post("/{task_id}/checkin")
def checkin(task_id: str, actor: User = Depends(require("assignment:manage")), db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    ok = guard(dispatch.check_in, db, t, actor_type="user", actor_id=actor.id)
    db.commit()
    return {"sent": ok}


@router.post("/{task_id}/complete", response_model=TaskOut)
def complete(task_id: str, body: CompleteIn, actor: User = Depends(require("assignment:manage")),
             db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    guard(dispatch.complete_task, db, t, actor.id, body.note)
    db.commit()
    return t


@router.post("/{task_id}/cancel", response_model=TaskOut)
def cancel(task_id: str, actor: User = Depends(require("workorder:manage")), db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    guard(dispatch.cancel_task, db, t, actor.id)
    db.commit()
    return t


@router.post("/{task_id}/clear-attention", response_model=TaskOut)
def clear_attention(task_id: str, actor: User = Depends(require("assignment:manage")), db: Session = Depends(get_db)):
    t = get_task(db, actor, task_id)
    dispatch.attention(t, None)
    dispatch.log_event(db, t, "attention_cleared", "A person reviewed this task", "user", actor.id)
    db.commit()
    return t


# ---- org dispatch policy --------------------------------------------------------------------
@policy_router.get("/policy")
def get_policy(actor: User = Depends(require("org:read")), db: Session = Depends(get_db)):
    if not actor.org_id:
        raise HTTPException(422, "Super admins: act inside an organization")
    return dispatch.get_policy(db.get(Organization, actor.org_id))


@policy_router.put("/policy")
def put_policy(body: PolicyIn, request: Request, actor: User = Depends(require("automation:manage")),
               db: Session = Depends(get_db)):
    if not actor.org_id:
        raise HTTPException(422, "Super admins: act inside an organization")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if "timezone" in changes:
        try:
            ZoneInfo(changes["timezone"])
        except Exception:
            raise HTTPException(422, "Unknown timezone")
    org = db.get(Organization, actor.org_id)
    merged = {**dispatch.get_policy(org), **changes}
    if merged["calling_hours_start"] >= merged["calling_hours_end"]:
        raise HTTPException(422, "calling_hours_start must be before calling_hours_end")
    org.settings = {**(org.settings or {}), "dispatch_policy": merged}
    audit.record(db, org_id=org.id, actor_id=actor.id, action="automation.policy_updated", entity_type="organization",
                 entity_id=org.id, details=changes, ip=client_ip(request))
    db.commit()
    return merged


@calls_router.get("", response_model=Page)
def list_calls(task_id: str | None = None, vendor_id: str | None = None, org_id: str | None = None,
               limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
               actor: User = Depends(require("communication:read")), db: Session = Depends(get_db)):
    stmt = select(Call)
    scope = tenant_org_id(actor, org_id)
    if scope:
        stmt = stmt.where(Call.org_id == scope)
    if task_id:
        stmt = stmt.where(Call.task_id == task_id)
    if vendor_id:
        stmt = stmt.where(Call.vendor_id == vendor_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Call.created_at.desc()).limit(limit).offset(offset)).all()
    return Page(items=[CallOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)
