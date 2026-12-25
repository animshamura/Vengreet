"""Provider webhooks for inbound messaging and voice outcomes.

The generic relay uses a shared secret. Twilio callbacks are authenticated with Twilio request signatures.
"""
import hmac
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Gather, VoiceResponse

from app.core.config import settings
from app.core.db import get_db
from app.core.ratelimit import webhook_limiter
from app.core.time import utcnow
from app.models import Call, Message, Organization, TaskOffer, Vendor, Task
from app.schemas.tasks import CallResult
from app.schemas.vendors import InboundWebhook
from app.services import dispatch
from app.services.messaging import normalize_phone, record_inbound

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _twilio_url(path: str, query: dict[str, str] | None = None) -> str:
    if not settings.twilio_webhook_base_url:
        raise HTTPException(503, "Twilio webhook base URL is not configured")
    url = settings.twilio_webhook_base_url.rstrip("/") + path
    return url + ("?" + urlencode(query) if query else "")


def _validate_twilio(request: Request, params: dict, path: str,
                     query: dict[str, str] | None = None) -> None:
    if not settings.twilio_auth_token:
        raise HTTPException(503, "Twilio authentication is not configured")
    signature = request.headers.get("X-Twilio-Signature", "")
    if not RequestValidator(settings.twilio_auth_token).validate(
            _twilio_url(path, query), params, signature):
        raise HTTPException(401, "Invalid Twilio signature")
    webhook_limiter.check("twilio")


def _twilio_response(status_code: int = 200) -> Response:
    return Response(content="<Response></Response>", media_type="application/xml",
                    status_code=status_code)


def _call(db: Session, call_id: str) -> Call:
    call = db.get(Call, call_id)
    if not call:
        raise HTTPException(404, "Unknown call")
    return call


def _apply_call_result(db: Session, call: Call, outcome: str,
                       transcript: list[dict] | None = None) -> bool:
    """Apply one provider result exactly once, preserving the existing human gates."""
    if call.status != "placed":
        return False
    call.transcript = transcript or []
    call.completed_at = utcnow()
    call.status = {"answered": "completed"}.get(outcome, outcome)
    vendor = db.get(Vendor, call.vendor_id)
    if outcome == "answered":
        said = " ".join(x["text"] for x in (transcript or []) if x["speaker"] == "vendor").strip()
        if said:
            record_inbound(db, vendor=vendor, channel="voice", body=said, external_id=call.id)
    elif call.purpose == "offer" and call.task_id:
        task = db.get(Task, call.task_id)
        offer = db.scalar(select(TaskOffer).where(TaskOffer.task_id == task.id,
                                                  TaskOffer.vendor_id == vendor.id,
                                                  TaskOffer.status == "sent"))
        if offer:
            dispatch.decline_offer(db, task, offer, "voice", reason="no_contact",
                                   actor_type="system")
    return True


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


@router.post("/twilio/inbound", status_code=202)
async def twilio_inbound(request: Request, org_slug: str | None = Query(None),
                         db: Session = Depends(get_db)):
    form = await request.form()
    params = dict(form)
    _validate_twilio(request, params, "/api/v1/webhooks/twilio/inbound",
                     {"org_slug": org_slug} if org_slug else None)
    sender, body, external_id = params.get("From"), params.get("Body"), params.get("MessageSid")
    if not sender or not body or not external_id:
        raise HTTPException(422, "Twilio SMS payload is incomplete")

    org = None
    if org_slug:
        org = db.scalar(select(Organization).where(Organization.slug == org_slug,
                                                   Organization.is_active.is_(True)))
        if not org:
            raise HTTPException(404, "Unknown organization")
    stmt = select(Vendor).where(Vendor.phone == normalize_phone(sender),
                                Vendor.deleted_at.is_(None))
    if org:
        stmt = stmt.where(Vendor.org_id == org.id)
    vendors = db.scalars(stmt.limit(2)).all()
    if len(vendors) == 1:
        record_inbound(db, vendor=vendors[0], channel="sms", body=body,
                       external_id=external_id)
        db.commit()
    return _twilio_response(202)


@router.post("/twilio/message-status", status_code=202)
async def twilio_message_status(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    params = dict(form)
    _validate_twilio(request, params, "/api/v1/webhooks/twilio/message-status")
    sid = params.get("MessageSid")
    msg = db.scalar(select(Message).where(Message.external_id == sid,
                                          Message.provider == "twilio")) if sid else None
    if not msg:
        raise HTTPException(404, "Unknown message")
    old_status = msg.status
    provider_status = params.get("MessageStatus", "")
    if provider_status in ("sent", "delivered"):
        msg.status = provider_status
    elif provider_status in ("failed", "undelivered"):
        msg.status = "failed"
        msg.error = (params.get("ErrorCode") or "Twilio delivery failed")[:300]
    else:
        msg.status = "sent"
    if msg.status != old_status:
        from app.services import audit
        audit.record(db, org_id=msg.org_id, actor_type="system",
                     action=f"message.{msg.status}", entity_type="message",
                     entity_id=msg.id,
                     details={"vendor_id": msg.vendor_id, "channel": "sms",
                              "provider": "twilio", "provider_status": provider_status})
    db.commit()
    return _twilio_response(202)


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
    _apply_call_result(db, call, body.outcome,
                       [line.model_dump() for line in body.transcript])
    db.commit()
    return {"status": call.status}


@router.post("/twilio/voice")
async def twilio_voice(request: Request, call_id: str = Query(...),
                       db: Session = Depends(get_db)):
    form = await request.form()
    params = dict(form)
    _validate_twilio(request, params, "/api/v1/webhooks/twilio/voice",
                     {"call_id": call_id})
    call = _call(db, call_id)
    if call.provider != "twilio" or params.get("CallSid") != call.provider_call_id:
        raise HTTPException(401, "Invalid Twilio call")
    response = VoiceResponse()
    action = _twilio_url("/api/v1/webhooks/twilio/voice-result", {"call_id": call_id})
    gather = Gather(input="speech", action=action, speech_timeout="auto", language="en-US")
    gather.say(call.script, voice="alice")
    response.append(gather)
    response.say("We did not receive a response. Goodbye.", voice="alice")
    return Response(content=str(response), media_type="application/xml")


@router.post("/twilio/voice-result", status_code=202)
async def twilio_voice_result(request: Request, call_id: str = Query(...),
                              db: Session = Depends(get_db)):
    form = await request.form()
    params = dict(form)
    _validate_twilio(request, params, "/api/v1/webhooks/twilio/voice-result",
                     {"call_id": call_id})
    call = _call(db, call_id)
    if call.provider != "twilio" or params.get("CallSid") != call.provider_call_id:
        raise HTTPException(401, "Invalid Twilio call")
    if call.status != "placed":
        return _twilio_response(202)
    speech = params.get("SpeechResult")
    if speech:
        _apply_call_result(db, call, "answered",
                           [{"speaker": "vendor", "text": speech}])
    else:
        _apply_call_result(db, call, "no_answer")
    db.commit()
    return _twilio_response(202)


@router.post("/twilio/call-status", status_code=202)
async def twilio_call_status(request: Request, call_id: str = Query(...),
                             db: Session = Depends(get_db)):
    form = await request.form()
    params = dict(form)
    _validate_twilio(request, params, "/api/v1/webhooks/twilio/call-status",
                     {"call_id": call_id})
    call = _call(db, call_id)
    if call.provider != "twilio" or params.get("CallSid") != call.provider_call_id:
        raise HTTPException(401, "Invalid Twilio call")
    call.provider_status = params.get("CallStatus")
    if call.status == "placed":
        if call.provider_status in ("no-answer", "busy"):
            _apply_call_result(db, call, "no_answer")
        elif call.provider_status in ("failed", "canceled"):
            _apply_call_result(db, call, "failed")
        elif call.provider_status == "completed":
            # Picked up but never spoke: Twilio skips the speech callback, so close the call here.
            _apply_call_result(db, call, "no_answer")
    db.commit()
    return _twilio_response(202)


@router.post("/twilio/machine-detection", status_code=202)
async def twilio_machine_detection(request: Request, call_id: str = Query(...),
                                   db: Session = Depends(get_db)):
    form = await request.form()
    params = dict(form)
    _validate_twilio(request, params, "/api/v1/webhooks/twilio/machine-detection",
                     {"call_id": call_id})
    call = _call(db, call_id)
    if call.provider != "twilio" or params.get("CallSid") != call.provider_call_id:
        raise HTTPException(401, "Invalid Twilio call")
    call.provider_status = params.get("AnsweredBy")
    if call.status == "placed" and params.get("AnsweredBy", "").startswith("machine"):
        _apply_call_result(db, call, "voicemail")
    db.commit()
    return _twilio_response(202)
