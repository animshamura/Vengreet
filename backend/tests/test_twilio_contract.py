"""Checks our Twilio arguments against the installed SDK's real signatures (no network)."""
from datetime import datetime, timedelta, timezone
from inspect import signature
from types import SimpleNamespace

from twilio.rest.api.v2010.account.call import CallList
from twilio.rest.api.v2010.account.message import MessageList

from app.core.config import settings
from app.services import audit, messaging, voice


def _strict(real):
    def create(**kwargs):
        signature(real).bind(None, **kwargs)  # TypeError on an argument the SDK doesn't accept
        return SimpleNamespace(sid="X1")
    return SimpleNamespace(create=create)


def _configure(monkeypatch):
    for name in ("twilio_account_sid", "twilio_auth_token", "twilio_sms_from", "twilio_voice_from"):
        monkeypatch.setattr(settings, name, "x")
    monkeypatch.setattr(settings, "twilio_webhook_base_url", "https://x.test")


def test_sms_arguments_match_sdk(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(messaging, "get_twilio_client",
                        lambda: SimpleNamespace(messages=_strict(MessageList.create)))
    assert messaging.TwilioSmsAdapter().send(SimpleNamespace(phone="+15550100001"), SimpleNamespace(body="hi")) == "X1"


def test_voice_arguments_match_sdk(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(voice, "get_twilio_client", lambda: SimpleNamespace(calls=_strict(CallList.create)))
    assert voice.TwilioVoice().place(SimpleNamespace(phone="+15550100001"), SimpleNamespace(id="c1")) == "X1"


def test_audit_hash_ignores_database_timezone():
    at = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    fields = dict(org_id="o", actor_id=None, actor_type="user", action="a", entity_type=None,
                  entity_id=None, details={})
    local = at.astimezone(timezone(timedelta(hours=6)))
    assert audit._row(SimpleNamespace(created_at=at, **fields)) == audit._row(SimpleNamespace(created_at=local, **fields))
