"""AI voice calls to vendors.

Provider integration is a stub: `ConsoleVoice` (dev, places nothing) and `UnconfiguredVoice` (production
until a real provider adapter is registered in `get_voice_adapter`). The rules around calling are real and tested:
policy switch, consent (voice opt-out), calling hours in the org's timezone, daily cap, and a mandatory AI
disclosure at the start of every script.
"""
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.time import utcnow
from app.models import Call, Vendor
from app.services import audit
from app.services.messaging import MessagingError

log = logging.getLogger("vengreet.voice")


class ConsoleVoice:
    name = "console"

    def place(self, vendor: Vendor, call: Call) -> str | None:
        log.info("[console voice] would call %s: %s", vendor.phone, call.script[:80])
        return None


class UnconfiguredVoice:
    name = "none"

    def place(self, vendor, call):
        raise RuntimeError("No voice provider configured")


def get_voice_adapter():
    # Register a real provider (Twilio, Vonage, ...) here. It must call POST /webhooks/call-result when done.
    return ConsoleVoice() if settings.environment != "production" else UnconfiguredVoice()


def disclosure(org_name: str) -> str:
    return (f"Hello, this is an automated AI assistant calling on behalf of {org_name}. "
            f"This call may be recorded. You can say 'stop calling' at any time. ")


def in_calling_hours(policy: dict, now: datetime | None = None) -> bool:
    try:
        tz = ZoneInfo(policy.get("timezone", "UTC"))
    except Exception:
        tz = ZoneInfo("UTC")
    local = (now or utcnow()).astimezone(tz)
    return policy["calling_hours_start"] <= local.hour < policy["calling_hours_end"] and local.weekday() < 6  # Mon-Sat


def can_call(db: Session, vendor: Vendor, policy: dict, now: datetime | None = None) -> str | None:
    """Returns None if allowed, otherwise the reason it is not."""
    if not policy["voice_enabled"]:
        return "voice calling is disabled in policy"
    if not vendor.phone:
        return "vendor has no phone number"
    if "voice" in (vendor.opted_out_channels or []):
        return "vendor opted out of calls"
    if not in_calling_hours(policy, now):
        return "outside calling hours"
    since = utcnow() - timedelta(hours=24)
    n = db.scalar(select(func.count()).select_from(Call).where(Call.vendor_id == vendor.id, Call.created_at >= since))
    if n >= settings.max_calls_per_vendor_per_day:
        return "daily call limit reached"
    return None


def place_call(db: Session, *, vendor: Vendor, org_name: str, task_id: str | None, purpose: str, script: str,
               policy: dict, actor_id: str | None = None, actor_type: str = "agent") -> Call:
    reason = can_call(db, vendor, policy)
    if reason:
        raise MessagingError(409, f"Cannot call vendor: {reason}")
    call = Call(org_id=vendor.org_id, vendor_id=vendor.id, task_id=task_id, purpose=purpose,
                script=disclosure(org_name) + script, status="placed")
    adapter = get_voice_adapter()
    call.provider = adapter.name
    try:
        db.add(call)
        db.flush()
        adapter.place(vendor, call)
    except Exception as e:
        call.status, call.error = "failed", (str(e) or "Call failed")[:300]
    audit.record(db, org_id=vendor.org_id, actor_id=actor_id, actor_type=actor_type, action=f"call.{call.status}",
                 entity_type="call", entity_id=call.id,
                 details={"vendor_id": vendor.id, "task_id": task_id, "purpose": purpose, "provider": call.provider})
    return call
