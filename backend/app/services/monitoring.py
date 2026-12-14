"""Vendor monitoring: explainable scorecards + deduplicated alerts.

Everything here is deterministic. The score is a weighted average of the components that have data,
so a vendor with no history is "insufficient_data" rather than silently scored.
"""
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.time import aware, utcnow
from app.models import Message, MonitorAlert, Organization, Vendor, VendorDocument, VendorEvent
from app.services import audit
from app.services.messaging import reply_stats

WEIGHTS = {"responsiveness": 0.25, "on_time": 0.35, "quality": 0.25, "compliance": 0.15}
COMPLAINT_PENALTY, COMPLAINT_PENALTY_CAP = 5, 20


def _rate(good: int, bad: int, min_n: int = 1):
    n = good + bad
    return round(100 * good / n, 1) if n and n >= min_n else None


def scorecard(db: Session, vendor: Vendor, today: date | None = None) -> dict:
    now = utcnow()
    today = today or now.date()
    since = now - timedelta(days=settings.health_window_days)

    counts = dict(db.execute(select(VendorEvent.kind, func.count()).where(
        VendorEvent.vendor_id == vendor.id, VendorEvent.occurred_at >= since).group_by(VendorEvent.kind)).all())
    replies = reply_stats(db, vendor.id, since)
    docs = db.scalars(select(VendorDocument).where(VendorDocument.vendor_id == vendor.id)).all()
    dated = [d for d in docs if d.expires_on]
    expired = [d for d in dated if d.expires_on < today]
    warn_by = today + timedelta(days=settings.doc_expiry_warning_days)
    expiring = [d for d in dated if today <= d.expires_on <= warn_by]

    components = {
        "responsiveness": _rate(replies["answered"], replies["due"] - replies["answered"], settings.health_min_samples),
        "on_time": _rate(counts.get("job_on_time", 0), counts.get("job_late", 0), settings.health_min_samples),
        "quality": _rate(counts.get("quality_pass", 0), counts.get("quality_fail", 0), settings.health_min_samples),
        "compliance": _rate(len(dated) - len(expired), len(expired)),
    }
    present = {k: v for k, v in components.items() if v is not None}
    complaints = counts.get("complaint", 0)
    if present:
        w = sum(WEIGHTS[k] for k in present)
        score = sum(WEIGHTS[k] * v for k, v in present.items()) / w
        score = max(0.0, score - min(COMPLAINT_PENALTY * complaints, COMPLAINT_PENALTY_CAP))
        score = round(score, 1)
        status = ("healthy" if score >= settings.health_healthy_min
                  else "watch" if score >= settings.health_watch_min else "at_risk")
    else:
        score, status = None, "insufficient_data"

    reasons = []
    if components["responsiveness"] is not None:
        reasons.append(f"Replied to {replies['answered']} of {replies['due']} messages that needed a reply "
                       f"(median {replies['median_reply_hours']}h)" if replies["median_reply_hours"] is not None
                       else f"Replied to {replies['answered']} of {replies['due']} messages that needed a reply")
    if components["on_time"] is not None:
        reasons.append(f"{counts.get('job_on_time', 0)} on-time vs {counts.get('job_late', 0)} late jobs")
    if components["quality"] is not None:
        reasons.append(f"{counts.get('quality_pass', 0)} quality passes vs {counts.get('quality_fail', 0)} fails")
    if expired:
        reasons.append(f"{len(expired)} expired document(s): {', '.join(d.doc_type for d in expired)}")
    if complaints:
        reasons.append(f"{complaints} complaint(s) in the last {settings.health_window_days} days")
    return {
        "vendor_id": vendor.id, "score": score, "status": status, "components_used": len(present), "window_days": settings.health_window_days,
        "components": components, "weights": WEIGHTS, "complaints": complaints,
        "response": replies, "documents": {"total": len(docs), "expired": len(expired), "expiring_soon": len(expiring)},
        "reasons": reasons,
    }


# ---- alert engine ---------------------------------------------------------------------------
def _sync(db: Session, org_id: str, kind: str, wanted: dict[str, tuple[str, str, str]], created: list) -> int:
    """wanted: dedupe_key -> (vendor_id, severity, message[, task_id]). Creates missing alerts, auto-resolves cleared ones."""
    live = db.scalars(select(MonitorAlert).where(
        MonitorAlert.org_id == org_id, MonitorAlert.kind == kind,
        MonitorAlert.status.in_(("open", "acknowledged")))).all()
    live_keys = {a.dedupe_key: a for a in live}
    for key, (vendor_id, severity, message, *rest) in wanted.items():
        if key in live_keys:
            continue
        alert = MonitorAlert(org_id=org_id, vendor_id=vendor_id, task_id=rest[0] if rest else None, kind=kind,
                             severity=severity, message=message[:500], dedupe_key=key)
        db.add(alert)
        db.flush()
        created.append(alert)
        audit.record(db, org_id=org_id, actor_type="system", action="monitor.alert_created",
                     entity_type="alert", entity_id=alert.id,
                     details={"vendor_id": vendor_id, "kind": kind, "severity": severity})
    resolved = 0
    for key, a in live_keys.items():
        if key not in wanted:
            a.status, a.resolved_at, a.resolved_by = "resolved", utcnow(), None
            resolved += 1
            audit.record(db, org_id=org_id, actor_type="system", action="monitor.alert_auto_resolved",
                         entity_type="alert", entity_id=a.id, details={"kind": kind})
    return resolved


def run_for_org(db: Session, org_id: str) -> dict:
    now, today = utcnow(), utcnow().date()
    vendors = db.scalars(select(Vendor).where(
        Vendor.org_id == org_id, Vendor.deleted_at.is_(None), Vendor.status == "active")).all()
    by_id = {v.id: v for v in vendors}
    created, resolved = [], 0

    # documents
    expired_w, expiring_w = {}, {}
    warn_by = today + timedelta(days=settings.doc_expiry_warning_days)
    for d in db.scalars(select(VendorDocument).where(VendorDocument.org_id == org_id,
                                                      VendorDocument.expires_on.is_not(None))):
        if d.vendor_id not in by_id:
            continue
        v = by_id[d.vendor_id]
        if d.expires_on < today:
            expired_w[f"doc:{d.id}"] = (v.id, "critical", f"{v.name}: {d.doc_type} expired on {d.expires_on}")
        elif d.expires_on <= warn_by:
            expiring_w[f"doc:{d.id}"] = (v.id, "warning", f"{v.name}: {d.doc_type} expires on {d.expires_on}")
    resolved += _sync(db, org_id, "doc_expired", expired_w, created)
    resolved += _sync(db, org_id, "doc_expiring", expiring_w, created)

    # unanswered messages
    overdue = {}
    for m in db.scalars(select(Message).where(
            Message.org_id == org_id, Message.direction == "outbound", Message.requires_reply.is_(True),
            Message.reply_by <= now)):
        v = by_id.get(m.vendor_id)
        if not v:
            continue
        replied = db.scalar(select(func.count()).select_from(Message).where(
            Message.vendor_id == m.vendor_id, Message.direction == "inbound", Message.created_at > m.created_at))
        if not replied:
            hrs = int((now - aware(m.reply_by)).total_seconds() // 3600)
            overdue[f"msg:{m.id}"] = (v.id, "warning",
                                      f"{v.name} has not replied to \"{(m.subject or m.body)[:60]}\" ({hrs}h overdue)")
    resolved += _sync(db, org_id, "no_response", overdue, created)

    # health + inactivity
    low, inactive = {}, {}
    cutoff = now - timedelta(days=settings.inactive_vendor_days)
    for v in vendors:
        sc = scorecard(db, v, today)
        # >=2 components: a lone expired document or unanswered message already has its own, more specific alert
        if sc["status"] == "at_risk" and sc["components_used"] >= 2:
            low[f"health:{v.id}"] = (v.id, "critical",
                                     f"{v.name} health score {sc['score']} is below {settings.health_watch_min}: "
                                     + "; ".join(sc["reasons"]))
        last_event = db.scalar(select(func.max(VendorEvent.occurred_at)).where(VendorEvent.vendor_id == v.id))
        last_msg = db.scalar(select(func.max(Message.created_at)).where(Message.vendor_id == v.id))
        last = max([t for t in (aware(last_event), aware(last_msg), aware(v.created_at)) if t])
        if last < cutoff:
            inactive[f"inactive:{v.id}"] = (v.id, "info",
                                            f"{v.name} has had no activity for {settings.inactive_vendor_days}+ days")
    resolved += _sync(db, org_id, "low_health", low, created)
    resolved += _sync(db, org_id, "inactive", inactive, created)

    # tasks: agent actions first (so alerts reflect the state after the agent acted), then alerts
    from app.services import task_monitor  # late import: task_monitor -> dispatch -> monitoring
    actions = task_monitor.act(db, org_id)
    db.flush()
    for kind, wanted in task_monitor.wanted_alerts(db, org_id).items():
        resolved += _sync(db, org_id, kind, wanted, created)

    db.commit()
    return {"org_id": org_id, "vendors_checked": len(vendors), "alerts_created": len(created),
            "alerts_auto_resolved": resolved, "task_actions": actions}


def run_all(db: Session) -> list[dict]:
    return [run_for_org(db, oid) for oid in db.scalars(select(Organization.id).where(Organization.is_active.is_(True)))]
