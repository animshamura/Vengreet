"""Vendor messaging: outbound via channel adapters, inbound via portal/webhook.

Rules enforced here (deterministic, not LLM-decided):
  * a vendor who opted out of a channel is never messaged on it
  * per-vendor daily outbound cap
  * inbound text is stored as data only; "STOP"-style replies set opt-out
"""
import logging
import re
import smtplib
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from twilio.rest import Client

from app.core.config import settings
from app.core.time import aware, utcnow
from app.models import Message, Vendor
from app.services import audit

log = logging.getLogger("vengreet.messaging")

STOP_WORDS = {"stop", "stopall", "unsubscribe", "cancel", "end", "quit"}


class MessagingError(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


class ChannelNotConfigured(Exception):
    pass


def normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"[^\d]", "", raw)
    return f"+{digits}" if digits else None


# ---- adapters -------------------------------------------------------------------------------
class PortalAdapter:
    name = "portal"

    def send(self, vendor: Vendor, msg: Message) -> str | None:
        return None  # the vendor reads it in the portal; nothing to push


class SmtpAdapter:
    name = "smtp"

    def send(self, vendor: Vendor, msg: Message) -> str | None:
        if not (settings.smtp_host and settings.smtp_from):
            raise ChannelNotConfigured("SMTP is not configured")
        em = EmailMessage()
        em["From"], em["To"], em["Subject"] = settings.smtp_from, vendor.email, msg.subject or "(no subject)"
        em.set_content(msg.body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            if settings.smtp_starttls:
                s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(em)
        return em["Message-ID"]


class TwilioSmsAdapter:
    name = "twilio"

    def send(self, vendor: Vendor, msg: Message) -> str:
        if not (settings.twilio_account_sid and settings.twilio_auth_token and
                settings.twilio_sms_from and settings.twilio_webhook_base_url):
            raise ChannelNotConfigured("Twilio SMS is not configured")
        callback = settings.twilio_webhook_base_url.rstrip("/") + "/api/v1/webhooks/twilio/message-status"
        result = get_twilio_client().messages.create(
            to=vendor.phone,
            from_=settings.twilio_sms_from,
            body=msg.body,
            status_callback=callback,
            status_callback_method="POST",
            status_callback_event=["sent", "failed", "delivered", "undelivered"],
        )
        return result.sid


class ConsoleAdapter:
    """Dev/test stand-in: logs instead of delivering. Never used in production."""
    name = "console"

    def send(self, vendor: Vendor, msg: Message) -> str | None:
        log.info("[console %s] to=%s subject=%r", msg.channel, vendor.email or vendor.phone, msg.subject)
        return None


class UnconfiguredAdapter:
    name = "none"

    def __init__(self, channel: str):
        self.channel = channel

    def send(self, vendor, msg):
        raise ChannelNotConfigured(f"No provider configured for {self.channel}")


def get_adapter(channel: str):
    if channel == "portal":
        return PortalAdapter()
    if channel == "email" and settings.smtp_host:
        return SmtpAdapter()
    if channel == "sms" and settings.twilio_account_sid and settings.twilio_auth_token:
        return TwilioSmsAdapter()
    if settings.environment != "production":
        return ConsoleAdapter()
    return UnconfiguredAdapter(channel)


def get_twilio_client() -> Client:
    return Client(settings.twilio_account_sid, settings.twilio_auth_token)


# ---- outbound -------------------------------------------------------------------------------
def send_to_vendor(db: Session, *, vendor: Vendor, channel: str, subject: str | None, body: str,
                   sender_id: str, requires_reply: bool = False, reply_hours: int | None = None,
                   ip: str | None = None, actor_type: str = "user") -> Message:
    if vendor.deleted_at is not None or vendor.status == "terminated":
        raise MessagingError(409, "Vendor is not contactable")
    if channel in (vendor.opted_out_channels or []):
        raise MessagingError(409, f"Vendor has opted out of {channel}")
    if channel == "email" and not vendor.email:
        raise MessagingError(422, "Vendor has no email address")
    if channel == "sms" and not vendor.phone:
        raise MessagingError(422, "Vendor has no phone number")
    if channel == "portal" and not vendor.portal_user_id:
        raise MessagingError(422, "Vendor has no portal login")

    since = utcnow() - timedelta(hours=24)
    sent_today = db.scalar(select(func.count()).select_from(Message).where(
        Message.vendor_id == vendor.id, Message.direction == "outbound", Message.created_at >= since))
    if sent_today >= settings.max_outbound_per_vendor_per_day:
        raise MessagingError(429, "Daily outbound message limit for this vendor reached")

    now = utcnow()
    msg = Message(org_id=vendor.org_id, vendor_id=vendor.id, direction="outbound", channel=channel,
                  subject=subject, body=body, status="sent", sender_user_id=sender_id,
                  requires_reply=requires_reply, created_at=now,
                  reply_by=now + timedelta(hours=reply_hours or settings.default_reply_hours) if requires_reply else None)
    adapter = get_adapter(channel)
    msg.provider = adapter.name
    try:
        msg.external_id = adapter.send(vendor, msg)
    except Exception as e:  # delivery failure is recorded, not hidden
        log.warning("send failed vendor=%s channel=%s: %s", vendor.id, channel, type(e).__name__)
        msg.status, msg.error = "failed", (str(e) if isinstance(e, ChannelNotConfigured) else "Delivery failed")[:300]
        msg.requires_reply, msg.reply_by = False, None  # no point chasing a reply to an undelivered message
    db.add(msg)
    db.flush()
    audit.record(db, org_id=vendor.org_id, actor_id=sender_id, actor_type=actor_type, action=f"message.{msg.status}",
                 entity_type="message", entity_id=msg.id, ip=ip,
                 details={"vendor_id": vendor.id, "channel": channel, "provider": msg.provider})
    return msg


# ---- inbound --------------------------------------------------------------------------------
def record_inbound(db: Session, *, vendor: Vendor, channel: str, body: str, subject: str | None = None,
                   external_id: str | None = None, sender_id: str | None = None) -> tuple[Message, bool]:
    """Returns (message, created). Duplicate external_ids (webhook retries) return the original."""
    if external_id:
        dup = db.scalar(select(Message).where(Message.org_id == vendor.org_id, Message.channel == channel,
                                              Message.external_id == external_id))
        if dup:
            return dup, False
    msg = Message(org_id=vendor.org_id, vendor_id=vendor.id, direction="inbound", channel=channel,
                  subject=subject, body=body, status="received", provider=channel,
                  external_id=external_id, sender_user_id=sender_id)
    db.add(msg)
    db.flush()
    action = "message.received"
    low = body.strip().lower()
    opt_out_ch = None
    if channel in ("sms", "email") and low in STOP_WORDS:
        opt_out_ch = channel
    elif channel == "voice" and re.search(r"(stop|don'?t|do not) call|remove (me|my number)|take me off", low):
        opt_out_ch = "voice"
    if opt_out_ch:
        if opt_out_ch not in (vendor.opted_out_channels or []):
            vendor.opted_out_channels = [*(vendor.opted_out_channels or []), opt_out_ch]
        action = "vendor.opted_out"
    audit.record(db, org_id=vendor.org_id, actor_id=sender_id, actor_type="user" if sender_id else "system",
                 action=action, entity_type="message", entity_id=msg.id,
                 details={"vendor_id": vendor.id, "channel": channel})
    from app.services import dispatch  # late import: dispatch depends on this module
    dispatch.process_inbound(db, vendor, body, channel)
    return msg, True


def reply_stats(db: Session, vendor_id: str, since) -> dict:
    """For outbound requires_reply messages since `since`: how many were answered and how fast."""
    outs = db.scalars(select(Message).where(
        Message.vendor_id == vendor_id, Message.direction == "outbound", Message.requires_reply.is_(True),
        Message.created_at >= since).order_by(Message.created_at)).all()
    ins = db.scalars(select(Message.created_at).where(
        Message.vendor_id == vendor_id, Message.direction == "inbound", Message.created_at >= since)
        .order_by(Message.created_at)).all()
    ins = [aware(t) for t in ins]
    now, due, answered, hours = utcnow(), 0, 0, []
    for m in outs:
        sent = aware(m.created_at)
        reply = next((t for t in ins if t > sent), None)
        if reply:
            due += 1
            answered += 1
            hours.append((reply - sent).total_seconds() / 3600)
        elif aware(m.reply_by) <= now:
            due += 1  # overdue and unanswered
    hours.sort()
    median = hours[len(hours) // 2] if hours else None
    return {"due": due, "answered": answered, "median_reply_hours": round(median, 1) if median is not None else None}
