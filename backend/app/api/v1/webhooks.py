"""Inbound email/SMS delivered by a provider (SendGrid inbound parse, Twilio, ...) via a thin relay.

Authenticated with a shared secret. The provider payload is mapped to InboundWebhook by the relay.
"""
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.ratelimit import webhook_limiter
from app.core.time import utcnow
from app.models import Call, Organization, TaskOffer, Vendor, Task
from app.schemas.tasks import CallResult
from app.schemas.vendors import InboundWebhook
from app.services import dispatch
from app.services.messaging import normalize_phone, record_inbound

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/inbound-message", status_code=202)
def inbound_message(body: InboundWebhook, x_webhook_secret: str = Header(default=""),
                    db: Session = Depends(get_db)):
    if not settings.inbound_webhook_secret:
        raise HTTPException(503, "Inbound webhook is not configured")
    if not hmac.compare_digest(x_webhook_secret.encode(), settings.inbound_webhook_secret.encode()):
        raise HTTPException(401, "Invalid webhook secret")
    webhook_limiter.check("inbound")
    org = db.scalar(select(Organization).where(Organization.slug == body.org_slug, Organization.is_active.is_(True)))
    if not org:
        raise HTTPException(404, "Unknown organization")
    stmt = select(Vendor).where(Vendor.org_id == org.id, Vendor.deleted_at.is_(None))
    if body.channel == "email":
        stmt = stmt.where(Vendor.email == body.sender.strip().lower())
    else:
        stmt = stmt.where(Vendor.phone == normalize_phone(body.sender))
    vendor = db.scalars(stmt.limit(2)).all()
    if len(vendor) != 1:  # unknown sender, or ambiguous: don't guess which vendor it belongs to
        return {"matched": False}
    msg, created = record_inbound(db, vendor=vendor[0], channel=body.channel, body=body.body,
                                  subject=body.subject, external_id=body.external_id)
    db.commit()
    return {"matched": True, "message_id": msg.id, "duplicate": not created}


def _check_secret(x_webhook_secret: str):
    if not settings.inbound_webhook_secret:
        raise HTTPException(503, "Inbound webhook is not configured")
    if not hmac.compare_digest(x_webhook_secret.encode(), settings.inbound_webhook_secret.encode()):
        raise HTTPException(401, "Invalid webhook secret")


@router.post("/call-result", status_code=202)
def call_result(body: CallResult, x_webhook_secret: str = Header(default=""), db: Session = Depends(get_db)):
    """Voice provider reports how a call ended. Only the vendor's own lines are read as the vendor's answer."""
    _check_secret(x_webhook_secret)
    webhook_limiter.check("inbound")
    org = db.scalar(select(Organization).where(Organization.slug == body.org_slug))
    call = db.scalar(select(Call).where(Call.id == body.call_id, Call.org_id == org.id)) if org else None
    if not call:
        raise HTTPException(404, "Unknown call")
    if call.status != "placed":
        return {"duplicate": True}
    vendor = db.get(Vendor, call.vendor_id)
    call.transcript = [l.model_dump() for l in body.transcript]
    call.completed_at = utcnow()
    call.status = {"answered": "completed"}.get(body.outcome, body.outcome)
    if body.outcome == "answered":
        said = " ".join(l.text for l in body.transcript if l.speaker == "vendor").strip()
        if said:
            record_inbound(db, vendor=vendor, channel="voice", body=said, external_id=call.id)
    elif call.purpose == "offer" and call.task_id:
        task = db.get(Task, call.task_id)
        offer = db.scalar(select(TaskOffer).where(TaskOffer.task_id == task.id, TaskOffer.vendor_id == vendor.id,
                                                  TaskOffer.status == "sent"))
        if offer:  # nobody picked up: move on to the next vendor instead of waiting out the offer
            dispatch.decline_offer(db, task, offer, "voice", reason="no_contact", actor_type="system")
    db.commit()
    return {"status": call.status}
