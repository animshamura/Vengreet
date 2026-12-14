"""Task-level monitoring, run as part of every monitoring pass (see monitoring.run_for_org).

act():           side effects the agent may take on its own: expire stale offers (and approach the next vendor for
                 agent-managed tasks), send status check-ins on agent-managed tasks.
wanted_alerts(): what a human should know right now, as alert kinds -> {dedupe_key: (vendor_id, severity, msg, task_id)}.
Monitoring never reassigns or cancels a task by itself.
"""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import aware, utcnow
from app.models import Organization, Task, TaskOffer, Vendor
from app.models.task import ASSIGNED_STATUSES, TERMINAL_STATUSES
from app.services import dispatch


def act(db: Session, org_id: str) -> dict:
    now = utcnow()
    policy = dispatch.get_policy(db.get(Organization, org_id))
    expired = redispatched = checkins = 0

    for offer in db.scalars(select(TaskOffer).where(TaskOffer.org_id == org_id, TaskOffer.status == "sent",
                                                    TaskOffer.expires_at <= now)).all():
        offer.status, offer.responded_at = "expired", now
        task = db.get(Task, offer.task_id)
        vendor = db.get(Vendor, offer.vendor_id)
        expired += 1
        dispatch.log_event(db, task, "offer_expired", f"{vendor.name} did not answer in time", "system")
        if task.status == "offered":
            try:
                if dispatch._next_if_managed(db, task) is not None:
                    redispatched += 1
            except dispatch.DispatchError:
                pass

    stale_after = timedelta(hours=policy["stale_hours"])
    for task in db.scalars(select(Task).where(Task.org_id == org_id, Task.agent_managed.is_(True),
                                              Task.status.in_(("assigned", "in_progress")))).all():
        base = max(t for t in (aware(task.last_update_at), aware(task.assigned_at), aware(task.created_at)) if t)
        last_chk = aware(task.last_checkin_at)
        if (now - base >= stale_after and (last_chk is None or now - last_chk >= stale_after)
                and task.checkin_count < policy["max_checkins"]):
            try:
                dispatch.check_in(db, task)
                checkins += 1
            except dispatch.DispatchError:
                pass
    return {"offers_expired": expired, "redispatched": redispatched, "checkins_sent": checkins}


def wanted_alerts(db: Session, org_id: str) -> dict[str, dict]:
    now = utcnow()
    policy = dispatch.get_policy(db.get(Organization, org_id))
    out = {"task_overdue": {}, "task_due_soon": {}, "task_stale": {}, "task_needs_human": {}}
    soon = now + timedelta(hours=policy["due_soon_hours"])
    reply_window = timedelta(hours=policy["checkin_reply_hours"])
    for t in db.scalars(select(Task).where(Task.org_id == org_id, Task.status.notin_(TERMINAL_STATUSES))):
        key = f"task:{t.id}"
        due = aware(t.due_at)
        if due and due < now:
            hrs = int((now - due).total_seconds() // 3600)
            out["task_overdue"][key] = (t.assigned_vendor_id, "critical", f"Task \"{t.title}\" is {hrs}h overdue", t.id)
        elif due and due <= soon and t.status in ("open", "offered", "pending_approval"):
            out["task_due_soon"][key] = (None, "warning", f"Task \"{t.title}\" is due soon and still has no vendor", t.id)
        if t.status in ASSIGNED_STATUSES and t.last_checkin_at:
            chk, upd = aware(t.last_checkin_at), aware(t.last_update_at)
            if now - chk > reply_window and (upd is None or upd <= chk):
                out["task_stale"][key] = (t.assigned_vendor_id, "warning",
                                          f"Vendor has not answered {t.checkin_count} status check(s) on \"{t.title}\"", t.id)
        if t.attention_reason:
            out["task_needs_human"][key] = (t.assigned_vendor_id, "warning", f"\"{t.title}\": {t.attention_reason}", t.id)
    return out
