"""The dispatch agent: finds vendors for a task, contacts them (message or voice call), handles their answers,
assigns within policy, and checks in on progress.

Design rules (all deterministic code; an LLM at most *labels* a reply, see intent.py):
  * Ranking, eligibility, budget/limit checks and assignment are plain rules.
  * Compliance is a HARD gate: a vendor with an expired document is never offered or assigned a task, by anyone.
  * Auto-assignment happens only if the org enabled it AND the task has a budget within the org's cap AND the
    vendor's quote fits the task budget. Everything else becomes `pending_approval` for a human.
  * Every decision is written to the task timeline with its reasons.
"""
import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import aware, utcnow
from app.models import (Message, Organization, Task, TaskEvent, TaskOffer, Vendor, VendorDocument, VendorEvent)
from app.models.task import ASSIGNED_STATUSES, TERMINAL_STATUSES
from app.services import audit, intent, monitoring, voice
from app.services.messaging import MessagingError, send_to_vendor

log = logging.getLogger("vengreet.dispatch")

DEFAULT_POLICY = {
    "auto_assign": False,              # master switch for committing assignments without a human
    "max_auto_budget_cents": 0,        # auto-assign only tasks whose budget is <= this
    "min_health_score": 60,
    "allow_unscored_vendors": True,
    "max_active_tasks_per_vendor": 3,
    "max_vendors_per_task": 3,         # how many vendors the agent may approach for one task
    "offer_hours": 4,
    "stale_hours": 24,                 # no vendor update for this long => check in
    "checkin_reply_hours": 6,
    "max_checkins": 3,
    "due_soon_hours": 24,
    "voice_enabled": False,
    "voice_for_urgent": True,
    "calling_hours_start": 9,
    "calling_hours_end": 18,
    "timezone": "UTC",
}


class DispatchError(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


def get_policy(org: Organization) -> dict:
    return {**DEFAULT_POLICY, **((org.settings or {}).get("dispatch_policy") or {})}


def ref(task: Task) -> str:
    return task.id[:8]


def log_event(db: Session, task: Task, kind: str, summary: str, actor_type="agent", actor_id=None, data=None) -> None:
    db.add(TaskEvent(org_id=task.org_id, task_id=task.id, kind=kind, actor_type=actor_type, actor_id=actor_id,
                     summary=summary[:500], data=data or {}))
    audit.record(db, org_id=task.org_id, actor_id=actor_id,
                 actor_type={"user": "user", "agent": "agent", "vendor": "user"}.get(actor_type, "system"),
                 action=f"task.{kind}", entity_type="task", entity_id=task.id, details=data or {})


def attention(task: Task, reason: str | None) -> None:
    task.attention_reason = reason[:300] if reason else None


# ---- eligibility + ranking ------------------------------------------------------------------
def expired_docs(db: Session, vendor_id: str, today: date | None = None) -> list[str]:
    today = today or utcnow().date()
    return [d.doc_type for d in db.scalars(select(VendorDocument).where(
        VendorDocument.vendor_id == vendor_id, VendorDocument.expires_on.is_not(None),
        VendorDocument.expires_on < today))]


def active_load(db: Session, vendor_id: str) -> int:
    return len(db.scalars(select(Task.id).where(Task.assigned_vendor_id == vendor_id,
                                                Task.status.in_(ASSIGNED_STATUSES))).all())


def choose_channel(vendor: Vendor, task: Task, policy: dict, db: Session, now=None) -> str | None:
    opted = set(vendor.opted_out_channels or [])
    has = {"portal": bool(vendor.portal_user_id), "email": bool(vendor.email), "sms": bool(vendor.phone)}
    order = [vendor.preferred_channel] + ["portal", "email", "sms"]
    text_channel = next((c for c in order if c != "voice" and has.get(c) and c not in opted), None)
    voice_ok = voice.can_call(db, vendor, policy, now) is None
    want_voice = (task.priority == "urgent" and policy["voice_for_urgent"]) or vendor.preferred_channel == "voice"
    if want_voice and voice_ok:
        return "voice"
    return text_channel or ("voice" if voice_ok else None)


def candidates(db: Session, task: Task, policy: dict) -> dict:
    ranked, excluded = [], []
    tried = set(db.scalars(select(TaskOffer.vendor_id).where(TaskOffer.task_id == task.id)))
    for v in db.scalars(select(Vendor).where(Vendor.org_id == task.org_id, Vendor.deleted_at.is_(None),
                                             Vendor.status == "active").order_by(Vendor.name)):
        def out(why):
            excluded.append({"vendor_id": v.id, "name": v.name, "reason": why})
        if v.id in tried:
            out("already approached for this task")
            continue
        if task.category and (v.category or "").strip().lower() != task.category.strip().lower():
            out("category mismatch")
            continue
        bad = expired_docs(db, v.id)
        if bad:
            out(f"compliance: expired {', '.join(bad)}")
            continue
        load = active_load(db, v.id)
        if load >= policy["max_active_tasks_per_vendor"]:
            out(f"at capacity ({load} active tasks)")
            continue
        sc = monitoring.scorecard(db, v)
        if sc["status"] == "at_risk" or (sc["score"] is not None and sc["score"] < policy["min_health_score"]):
            out(f"health score {sc['score']} below minimum")
            continue
        if sc["score"] is None and not policy["allow_unscored_vendors"]:
            out("no performance history")
            continue
        channel = choose_channel(v, task, policy, db)
        if not channel:
            out("no usable contact channel")
            continue
        base = sc["score"] if sc["score"] is not None else 70.0
        resp = sc["components"].get("responsiveness")
        score = round(base - 10 * load + (5 if resp is not None and resp >= 90 else 0), 1)
        why = [f"health {sc['score'] if sc['score'] is not None else 'unscored (default 70)'}",
               f"{load} active task(s)", f"contact via {channel}"]
        if task.category:
            why.insert(0, f"category match: {v.category}")
        ranked.append({"vendor_id": v.id, "name": v.name, "score": score, "channel": channel, "reasons": why})
    ranked.sort(key=lambda r: (-r["score"], r["name"]))
    return {"ranked": ranked, "excluded": excluded}


# ---- outreach -------------------------------------------------------------------------------
def _offer_text(task: Task, policy: dict) -> tuple[str, str]:
    due = f" Needed by {aware(task.due_at):%Y-%m-%d %H:%M} UTC." if task.due_at else ""
    desc = f" {task.description[:400]}" if task.description else ""
    subject = f"Job offer: {task.title[:120]} (Ref: {ref(task)})"
    body = (f"We have a job for you: {task.title}.{desc}{due}\n\n"
            f"Reply YES with your price to accept, or NO to decline. This offer is open for "
            f"{policy['offer_hours']} hours. Reference: {ref(task)}")
    return subject, body


def _contact(db, task, vendor, channel, policy, *, purpose, subject, body, requires_reply, reply_hours):
    """Send via message or voice. Returns (message_or_None, call_or_None). Raises MessagingError."""
    if channel == "voice":
        org = db.get(Organization, task.org_id)
        call = voice.place_call(db, vendor=vendor, org_name=org.name, task_id=task.id, purpose=purpose,
                                script=body, policy=policy)
        if call.status == "failed":
            raise MessagingError(502, call.error or "Call failed")
        return None, call
    msg = send_to_vendor(db, vendor=vendor, channel=channel, subject=subject, body=body, sender_id=None,
                         requires_reply=requires_reply, reply_hours=reply_hours, actor_type="agent")
    if msg.status == "failed":
        raise MessagingError(502, msg.error or "Delivery failed")
    return msg, None


def dispatch_next(db: Session, task: Task, *, actor_id: str | None = None, actor_type: str = "agent") -> dict:
    if task.status not in ("open", "offered"):
        raise DispatchError(409, f"Task is {task.status}; cannot dispatch")
    now = utcnow()
    live = db.scalar(select(TaskOffer).where(TaskOffer.task_id == task.id, TaskOffer.status == "sent",
                                             TaskOffer.expires_at > now))
    if live:
        raise DispatchError(409, "An offer is already waiting for a vendor's answer")
    org = db.get(Organization, task.org_id)
    policy = get_policy(org)

    while True:
        attempts = len(db.scalars(select(TaskOffer.id).where(TaskOffer.task_id == task.id)).all())
        if attempts >= policy["max_vendors_per_task"]:
            task.status = "open"
            attention(task, f"Agent contacted {attempts} vendor(s) without an assignment; needs a person")
            log_event(db, task, "dispatch_exhausted", task.attention_reason, actor_type, actor_id)
            return {"result": "exhausted", "task_status": task.status}
        cand = candidates(db, task, policy)
        if not cand["ranked"]:
            task.status = "open"
            attention(task, "No eligible vendor available")
            log_event(db, task, "no_eligible_vendor", "No eligible vendor", actor_type, actor_id,
                      {"excluded": cand["excluded"][:20]})
            return {"result": "no_eligible_vendor", "task_status": task.status, "excluded": cand["excluded"]}
        top = cand["ranked"][0]
        vendor = db.get(Vendor, top["vendor_id"])
        subject, body = _offer_text(task, policy)
        offer = TaskOffer(org_id=task.org_id, task_id=task.id, vendor_id=vendor.id, channel=top["channel"],
                          sent_at=now, expires_at=now + timedelta(hours=policy["offer_hours"]))
        db.add(offer)
        db.flush()
        try:
            _contact(db, task, vendor, top["channel"], policy, purpose="offer", subject=subject, body=body,
                     requires_reply=False, reply_hours=None)
        except MessagingError as e:
            offer.status = "failed"
            log_event(db, task, "outreach_failed", f"Could not reach {vendor.name} via {top['channel']}: {e.detail}",
                      actor_type, actor_id, {"vendor_id": vendor.id})
            continue  # try the next best vendor
        task.status = "offered"
        attention(task, None)
        log_event(db, task, "offer_sent", f"Offered to {vendor.name} via {top['channel']}", actor_type, actor_id,
                  {"vendor_id": vendor.id, "offer_id": offer.id, "score": top["score"], "reasons": top["reasons"],
                   "runners_up": [r["name"] for r in cand["ranked"][1:4]]})
        return {"result": "offered", "offer_id": offer.id, "vendor_id": vendor.id, "channel": top["channel"]}


# ---- vendor answers -------------------------------------------------------------------------
def _auto_ok(task: Task, offer: TaskOffer, policy: dict) -> tuple[bool, list[str]]:
    why = []
    if not policy["auto_assign"]:
        why.append("auto-assign is off for this organization")
    if task.budget_cents is None:
        why.append("task has no budget")
    elif task.budget_cents > policy["max_auto_budget_cents"]:
        why.append("task budget exceeds the auto-assign limit")
    if task.budget_cents is not None and offer.price_cents is not None and offer.price_cents > task.budget_cents:
        why.append(f"quote {offer.price_cents / 100:.2f} exceeds task budget {task.budget_cents / 100:.2f}")
    return (not why), why


def accept_offer(db: Session, task: Task, offer: TaskOffer, price_cents: int | None, via: str,
                 actor_type="vendor", actor_id=None) -> str:
    if offer.status != "sent":
        raise DispatchError(409, f"Offer is {offer.status}")
    if aware(offer.expires_at) <= utcnow():
        offer.status = "expired"
        raise DispatchError(409, "Offer has expired")
    if task.status != "offered":
        raise DispatchError(409, f"Task is {task.status}")
    vendor = db.get(Vendor, offer.vendor_id)
    offer.status, offer.price_cents, offer.responded_at, offer.response_via = "accepted", price_cents, utcnow(), via
    log_event(db, task, "offer_accepted", f"{vendor.name} accepted" + (f" at {price_cents / 100:.2f}" if price_cents else ""),
              actor_type, actor_id, {"offer_id": offer.id, "via": via, "price_cents": price_cents})
    policy = get_policy(db.get(Organization, task.org_id))
    ok, why = _auto_ok(task, offer, policy)
    if ok:
        try:
            assign(db, task, offer, actor_type="agent")
            return "assigned"
        except DispatchError as e:  # e.g. vendor became non-compliant between offer and acceptance
            why = [e.detail]
    task.status = "pending_approval"
    attention(task, "Needs approval: " + "; ".join(why))
    log_event(db, task, "awaiting_approval", task.attention_reason, "agent", None, {"reasons": why})
    return "pending_approval"


def decline_offer(db: Session, task: Task, offer: TaskOffer, via: str, reason="declined", actor_type="vendor",
                  actor_id=None) -> dict | None:
    if offer.status != "sent":
        raise DispatchError(409, f"Offer is {offer.status}")
    vendor = db.get(Vendor, offer.vendor_id)
    offer.status, offer.responded_at, offer.response_via = ("declined" if reason == "declined" else reason), utcnow(), via
    log_event(db, task, f"offer_{offer.status}", f"{vendor.name}: {offer.status}", actor_type, actor_id,
              {"offer_id": offer.id, "via": via})
    return _next_if_managed(db, task)


def _next_if_managed(db: Session, task: Task) -> dict | None:
    if task.agent_managed and task.status == "offered":
        task.status = "open"
        return dispatch_next(db, task)
    task.status = "open"
    attention(task, "Offer was not taken; choose another vendor")
    return None


def assign(db: Session, task: Task, offer: TaskOffer | None, *, vendor_id: str | None = None, actor_type="user",
           actor_id=None) -> None:
    """Commit an assignment. Enforces the compliance hard gate and capacity for every path (agent or human)."""
    vid = offer.vendor_id if offer else vendor_id
    vendor = db.get(Vendor, vid)
    if not vendor or vendor.org_id != task.org_id or vendor.deleted_at or vendor.status != "active":
        raise DispatchError(409, "Vendor is not active")
    bad = expired_docs(db, vendor.id)
    if bad:
        raise DispatchError(409, f"Compliance hard gate: expired {', '.join(bad)}")
    policy = get_policy(db.get(Organization, task.org_id))
    if active_load(db, vendor.id) >= policy["max_active_tasks_per_vendor"]:
        raise DispatchError(409, "Vendor is at capacity")
    now = utcnow()
    task.assigned_vendor_id, task.assigned_at, task.last_update_at = vendor.id, now, now
    task.status = "assigned"
    task.agreed_price_cents = offer.price_cents if offer else None
    attention(task, None)
    for o in db.scalars(select(TaskOffer).where(TaskOffer.task_id == task.id, TaskOffer.status == "sent")):
        if not offer or o.id != offer.id:
            o.status = "withdrawn"
    log_event(db, task, "assigned", f"Assigned to {vendor.name}", actor_type, actor_id,
              {"vendor_id": vendor.id, "price_cents": task.agreed_price_cents})
    _notify(db, task, vendor, f"Assignment confirmed (Ref: {ref(task)})",
            f"You are assigned to: {task.title}. Please reply with progress updates (e.g. 'started', '50%', "
            f"'done'). Reference: {ref(task)}", policy, requires_reply=False)


def _notify(db, task, vendor, subject, body, policy, requires_reply, reply_hours=None, purpose="checkin") -> bool:
    channel = choose_channel(vendor, task, policy, db)
    if not channel:
        return False
    try:
        _contact(db, task, vendor, channel, policy, purpose=purpose, subject=subject, body=body,
                 requires_reply=requires_reply, reply_hours=reply_hours)
        return True
    except MessagingError as e:
        log_event(db, task, "notify_failed", f"Could not notify {vendor.name}: {e.detail}", "system")
        return False


def approve_assignment(db: Session, task: Task, offer_id: str, user_id: str) -> None:
    if task.status != "pending_approval":
        raise DispatchError(409, f"Task is {task.status}, not pending approval")
    offer = db.get(TaskOffer, offer_id)
    if not offer or offer.task_id != task.id or offer.status != "accepted":
        raise DispatchError(404, "Accepted offer not found")
    assign(db, task, offer, actor_type="user", actor_id=user_id)


def vendor_progress(db: Session, task: Task, *, percent: int | None, done: bool, note: str | None, via: str,
                    blocked: bool = False, actor_id=None) -> None:
    if task.status not in ASSIGNED_STATUSES:
        raise DispatchError(409, f"Task is {task.status}")
    task.last_update_at = utcnow()
    task.checkin_count = 0  # vendor is responsive again; allow future check-ins
    if percent is not None:
        task.progress_percent = max(task.progress_percent, min(percent, 100))
    if done:
        task.status, task.progress_percent = "pending_review", 100
        attention(task, "Vendor reports the work is done; please review and complete")
        kind, text = "vendor_done", "Vendor reports completion"
    elif blocked:
        attention(task, "Vendor reports a delay or problem" + (f": {note[:150]}" if note else ""))
        kind, text = "vendor_blocked", "Vendor reports a delay or problem"
    else:
        task.status = "in_progress"
        if task.attention_reason and task.attention_reason.startswith("Vendor reports a delay"):
            attention(task, None)
        kind, text = "vendor_progress", f"Progress update ({task.progress_percent}%)"
    log_event(db, task, kind, text, "vendor", actor_id, {"via": via, "note": (note or "")[:300]})


def complete_task(db: Session, task: Task, user_id: str, note: str | None = None) -> None:
    if task.status not in ASSIGNED_STATUSES:
        raise DispatchError(409, f"Task is {task.status}")
    now = utcnow()
    task.status, task.completed_at, task.progress_percent = "completed", now, 100
    attention(task, None)
    on_time = task.due_at is None or now <= aware(task.due_at)
    db.add(VendorEvent(org_id=task.org_id, vendor_id=task.assigned_vendor_id,
                       kind="job_on_time" if on_time else "job_late", note=f"Task {ref(task)}: {task.title}"[:500],
                       recorded_by=user_id, occurred_at=now))  # feeds the vendor's health score
    log_event(db, task, "completed", "Completed " + ("on time" if on_time else "late"), "user", user_id,
              {"on_time": on_time, "note": (note or "")[:300]})


def cancel_task(db: Session, task: Task, user_id: str) -> None:
    if task.status in TERMINAL_STATUSES:
        raise DispatchError(409, f"Task is {task.status}")
    vendor = db.get(Vendor, task.assigned_vendor_id) if task.assigned_vendor_id else None
    for o in db.scalars(select(TaskOffer).where(TaskOffer.task_id == task.id, TaskOffer.status.in_(("sent", "accepted")))):
        o.status = "withdrawn"
    was_assigned = task.status in ASSIGNED_STATUSES
    task.status = "cancelled"
    attention(task, None)
    log_event(db, task, "cancelled", "Task cancelled", "user", user_id)
    if vendor and was_assigned:
        policy = get_policy(db.get(Organization, task.org_id))
        _notify(db, task, vendor, f"Task cancelled (Ref: {ref(task)})",
                f"The task \"{task.title}\" has been cancelled. No further work is needed.", policy, False)


def check_in(db: Session, task: Task, *, actor_type="agent", actor_id=None) -> bool:
    if task.status not in ASSIGNED_STATUSES or not task.assigned_vendor_id:
        raise DispatchError(409, "Task has no active assignment")
    vendor = db.get(Vendor, task.assigned_vendor_id)
    policy = get_policy(db.get(Organization, task.org_id))
    ok = _notify(db, task, vendor, f"Status check (Ref: {ref(task)})",
                 f"Quick status check on \"{task.title}\". Please reply with your progress "
                 f"(e.g. 'started', '50%', 'done', or tell us about any delay). Reference: {ref(task)}",
                 policy, requires_reply=True, reply_hours=policy["checkin_reply_hours"])
    now = utcnow()
    task.last_checkin_at = now
    task.checkin_count += 1
    log_event(db, task, "checkin_sent" if ok else "checkin_failed",
              f"Status check #{task.checkin_count} sent to {vendor.name}" if ok else "Could not reach vendor",
              actor_type, actor_id)
    return ok


# ---- inbound routing ------------------------------------------------------------------------
def process_inbound(db: Session, vendor: Vendor, text: str, channel: str) -> dict | None:
    """Route a vendor's reply to their pending offer or active task. Unclear => flag a human, change nothing."""
    now = utcnow()
    offers = db.scalars(select(TaskOffer).where(TaskOffer.vendor_id == vendor.id, TaskOffer.status == "sent",
                                                TaskOffer.expires_at > now).order_by(TaskOffer.sent_at.desc())).all()
    tasks = db.scalars(select(Task).where(Task.assigned_vendor_id == vendor.id,
                                          Task.status.in_(ASSIGNED_STATUSES))).all()
    if not offers and not tasks:
        return None
    parsed = intent.classify(text)
    kind, code = parsed["intent"], parsed["ref"]

    def pick(items, task_of):
        hit = [i for i in items if code and task_of(i).id.startswith(code)]
        return hit[0] if hit else (items[0] if len(items) == 1 else None)

    def flag(task, why):
        attention(task, why)
        log_event(db, task, "reply_needs_review", why, "vendor", None, {"text": text[:300], "intent": kind})

    if kind in ("accept", "decline") and offers:
        offer = pick(offers, lambda o: db.get(Task, o.task_id))
        if not offer:
            flag(db.get(Task, offers[0].task_id), "Vendor replied to one of several open offers without a reference")
            return {"action": "ambiguous"}
        task = db.get(Task, offer.task_id)
        try:
            if kind == "accept":
                return {"action": "accept", "result": accept_offer(db, task, offer, parsed["price_cents"], channel)}
            decline_offer(db, task, offer, channel)
            return {"action": "decline"}
        except DispatchError as e:
            flag(task, f"Vendor reply could not be applied: {e.detail}")
            return {"action": "error"}
    if kind in ("done", "progress", "blocked") and tasks:
        task = pick(tasks, lambda t: t)
        if not task:
            flag(tasks[0], "Vendor sent an update without a reference and has several active tasks")
            return {"action": "ambiguous"}
        vendor_progress(db, task, percent=parsed["percent"], done=kind == "done", note=text,
                        via=channel, blocked=kind == "blocked")
        return {"action": kind}
    target = db.get(Task, offers[0].task_id) if offers else tasks[0]
    flag(target, "Vendor reply was not understood; please read it")
    return {"action": "unclear"}
