from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require, tenant_org_id
from app.core.db import get_db
from app.core.permissions import Role
from app.core.time import utcnow
from app.models import MonitorAlert, User, Vendor
from app.schemas.common import Page
from app.schemas.vendors import AlertOut, MessageOut
from app.services import audit, monitoring
from app.services.messaging import MessagingError, send_to_vendor

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


def _alert(db: Session, actor: User, alert_id: str) -> MonitorAlert:
    q = select(MonitorAlert).where(MonitorAlert.id == alert_id)
    if actor.role != Role.SUPER_ADMIN:
        q = q.where(MonitorAlert.org_id == actor.org_id)
    a = db.scalar(q)
    if not a:
        raise HTTPException(404, "Not found")
    return a


@router.post("/run")
def run_now(org_id: str | None = None, actor: User = Depends(require("monitoring:manage")),
            db: Session = Depends(get_db)):
    scope = tenant_org_id(actor, org_id)
    if scope:
        return [monitoring.run_for_org(db, scope)]
    return monitoring.run_all(db)  # super admin, no org given: every org


@router.get("/overview")
def overview(org_id: str | None = None, actor: User = Depends(require("monitoring:read")),
             db: Session = Depends(get_db)):
    scope = tenant_org_id(actor, org_id)
    vq = select(Vendor).where(Vendor.deleted_at.is_(None), Vendor.status == "active")
    aq = select(MonitorAlert.severity, func.count()).where(MonitorAlert.status.in_(("open", "acknowledged")))
    if scope:
        vq, aq = vq.where(Vendor.org_id == scope), aq.where(MonitorAlert.org_id == scope)
    vendors = db.scalars(vq).all()
    cards = [monitoring.scorecard(db, v) for v in vendors]
    by_status: dict[str, int] = {}
    for c in cards:
        by_status[c["status"]] = by_status.get(c["status"], 0) + 1
    names = {v.id: v.name for v in vendors}
    worst = sorted((c for c in cards if c["score"] is not None), key=lambda c: c["score"])[:5]
    return {
        "active_vendors": len(vendors),
        "health": by_status,
        "open_alerts": dict(db.execute(aq.group_by(MonitorAlert.severity)).all()),
        "lowest_scoring": [{"vendor_id": c["vendor_id"], "name": names[c["vendor_id"]], "score": c["score"],
                            "status": c["status"]} for c in worst],
    }


@router.get("/alerts", response_model=Page)
def list_alerts(status: str | None = Query("open", pattern="^(open|acknowledged|resolved|all)$"),
                vendor_id: str | None = None, severity: str | None = None, org_id: str | None = None,
                limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                actor: User = Depends(require("monitoring:read")), db: Session = Depends(get_db)):
    stmt = select(MonitorAlert)
    scope = tenant_org_id(actor, org_id)
    if scope:
        stmt = stmt.where(MonitorAlert.org_id == scope)
    if status and status != "all":
        stmt = stmt.where(MonitorAlert.status == status)
    if vendor_id:
        stmt = stmt.where(MonitorAlert.vendor_id == vendor_id)
    if severity:
        stmt = stmt.where(MonitorAlert.severity == severity)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(MonitorAlert.created_at.desc()).limit(limit).offset(offset)).all()
    return Page(items=[AlertOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge(alert_id: str, request: Request, actor: User = Depends(require("monitoring:manage")),
                db: Session = Depends(get_db)):
    a = _alert(db, actor, alert_id)
    if a.status != "open":
        raise HTTPException(409, f"Alert is {a.status}")
    a.status, a.acknowledged_by = "acknowledged", actor.id
    audit.record(db, org_id=a.org_id, actor_id=actor.id, action="monitor.alert_acknowledged",
                 entity_type="alert", entity_id=a.id, ip=client_ip(request))
    db.commit()
    return a


@router.post("/alerts/{alert_id}/resolve", response_model=AlertOut)
def resolve(alert_id: str, request: Request, actor: User = Depends(require("monitoring:manage")),
            db: Session = Depends(get_db)):
    a = _alert(db, actor, alert_id)
    if a.status == "resolved":
        raise HTTPException(409, "Alert already resolved")
    a.status, a.resolved_at, a.resolved_by = "resolved", utcnow(), actor.id
    audit.record(db, org_id=a.org_id, actor_id=actor.id, action="monitor.alert_resolved",
                 entity_type="alert", entity_id=a.id, ip=client_ip(request))
    db.commit()
    return a


REMINDERS = {
    "doc_expired": ("Action needed: expired document",
                    "Our records show a compliance document on file for you has expired. "
                    "Please upload or send a current copy as soon as possible."),
    "doc_expiring": ("Reminder: document expiring soon",
                     "A compliance document on file for you is expiring soon. "
                     "Please send us the renewed copy before it lapses."),
    "no_response": ("Reminder: awaiting your reply",
                    "We are still waiting for your reply to our earlier message. Please respond when you can."),
}


@router.post("/alerts/{alert_id}/remind-vendor", response_model=MessageOut, status_code=201)
def remind_vendor(alert_id: str, request: Request, actor: User = Depends(require("monitoring:manage", "communication:send")),
                  db: Session = Depends(get_db)):
    """Send a fixed-template reminder (no free text, no financial/legal wording) tied to this alert."""
    a = _alert(db, actor, alert_id)
    if a.kind not in REMINDERS or a.status == "resolved":
        raise HTTPException(409, "No reminder available for this alert")
    v = db.get(Vendor, a.vendor_id)
    subject, body = REMINDERS[a.kind]
    try:
        msg = send_to_vendor(db, vendor=v, channel=v.preferred_channel, subject=subject, body=body,
                             sender_id=actor.id, requires_reply=True, ip=client_ip(request))
    except MessagingError as e:
        raise HTTPException(e.status, e.detail)
    audit.record(db, org_id=a.org_id, actor_id=actor.id, action="monitor.reminder_sent",
                 entity_type="alert", entity_id=a.id, details={"message_id": msg.id}, ip=client_ip(request))
    db.commit()
    return msg
