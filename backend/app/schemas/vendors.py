from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.core.security import MIN_PASSWORD_LENGTH
from app.schemas.common import ORM

Status = Literal["prospect", "active", "suspended", "terminated"]
Channel = Literal["email", "sms", "portal"]
VendorChannel = Literal["email", "sms", "portal", "voice"]
EventKind = Literal["job_on_time", "job_late", "quality_pass", "quality_fail", "complaint"]
NoNewlines = r"^[^\r\n]*$"


class VendorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    contact_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    status: Status = "active"
    preferred_channel: VendorChannel = "email"
    notes: str | None = Field(default=None, max_length=4000)
    org_id: str | None = None  # super admins only


class VendorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    contact_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    status: Status | None = None
    preferred_channel: VendorChannel | None = None
    notes: str | None = Field(default=None, max_length=4000)
    opted_out_channels: list[Literal["email", "sms", "voice"]] | None = None


class VendorOut(ORM):
    id: str
    org_id: str
    name: str
    category: str | None
    contact_name: str | None
    email: str | None
    phone: str | None
    status: str
    preferred_channel: str
    opted_out_channels: list
    has_portal_login: bool = False
    created_at: datetime


class PortalUserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH)


class DocumentCreate(BaseModel):
    doc_type: str = Field(min_length=1, max_length=60)
    reference: str | None = Field(default=None, max_length=200)
    expires_on: date | None = None


class DocumentOut(ORM):
    id: str
    vendor_id: str
    doc_type: str
    reference: str | None
    expires_on: date | None
    file_name: str | None = None


class EventCreate(BaseModel):
    kind: EventKind
    note: str | None = Field(default=None, max_length=2000)
    occurred_at: datetime | None = None


class EventOut(ORM):
    id: str
    vendor_id: str
    kind: str
    note: str | None
    occurred_at: datetime


class SendMessage(BaseModel):
    channel: Channel | None = None  # defaults to the vendor's preferred channel
    subject: str | None = Field(default=None, max_length=300, pattern=NoNewlines)
    body: str = Field(min_length=1, max_length=10000)
    requires_reply: bool = False
    reply_hours: int | None = Field(default=None, ge=1, le=24 * 30)


class PortalSend(BaseModel):
    subject: str | None = Field(default=None, max_length=300, pattern=NoNewlines)
    body: str = Field(min_length=1, max_length=10000)


class MessageOut(ORM):
    id: str
    vendor_id: str
    direction: str
    channel: str
    subject: str | None
    body: str
    status: str
    provider: str | None
    error: str | None
    requires_reply: bool
    reply_by: datetime | None
    read_at: datetime | None
    created_at: datetime


class InboundWebhook(BaseModel):
    org_slug: str
    channel: Literal["email", "sms"]
    sender: str = Field(min_length=3, max_length=320, description="Sender email address or phone number")
    subject: str | None = Field(default=None, max_length=300)
    body: str = Field(min_length=1, max_length=20000)
    external_id: str | None = Field(default=None, max_length=200)


class AlertOut(ORM):
    id: str
    vendor_id: str | None
    task_id: str | None
    kind: str
    severity: str
    message: str
    status: str
    created_at: datetime
    acknowledged_by: str | None
    resolved_at: datetime | None
