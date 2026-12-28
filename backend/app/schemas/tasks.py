from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    property_id: str | None = None
    work_order_type: Literal["preservation", "maintenance"] = "maintenance"
    priority: Literal["normal", "urgent"] = "normal"
    due_at: datetime | None = None
    budget_cents: int | None = Field(default=None, ge=0, le=10**9)
    agent_managed: bool = False  # let the AI agent contact vendors, chase offers and check in
    org_id: str | None = None  # super admins only


class TaskUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=5000)
    priority: Literal["normal", "urgent"] | None = None
    property_id: str | None = None
    work_order_type: Literal["preservation", "maintenance"] | None = None
    due_at: datetime | None = None
    budget_cents: int | None = Field(default=None, ge=0, le=10**9)
    agent_managed: bool | None = None


class TaskOut(ORM):
    id: str
    title: str
    description: str | None
    category: str | None
    property_id: str | None
    work_order_type: str
    priority: str
    status: str
    due_at: datetime | None
    budget_cents: int | None
    agent_managed: bool
    assigned_vendor_id: str | None
    agreed_price_cents: int | None
    assigned_at: datetime | None
    last_update_at: datetime | None
    progress_percent: int
    checkin_count: int
    attention_reason: str | None
    completed_at: datetime | None
    created_at: datetime


class OfferOut(ORM):
    id: str
    vendor_id: str
    status: str
    channel: str
    price_cents: int | None
    sent_at: datetime
    expires_at: datetime
    responded_at: datetime | None
    response_via: str | None


class TaskEventOut(ORM):
    id: str
    kind: str
    actor_type: str
    summary: str
    data: dict
    created_at: datetime


class AssignIn(BaseModel):
    vendor_id: str


class ApproveIn(BaseModel):
    offer_id: str


class CompleteIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class PolicyIn(BaseModel):
    auto_assign: bool | None = None
    max_auto_budget_cents: int | None = Field(default=None, ge=0, le=10**9)
    min_health_score: int | None = Field(default=None, ge=0, le=100)
    allow_unscored_vendors: bool | None = None
    max_active_tasks_per_vendor: int | None = Field(default=None, ge=1, le=100)
    max_vendors_per_task: int | None = Field(default=None, ge=1, le=10)
    offer_hours: int | None = Field(default=None, ge=1, le=168)
    stale_hours: int | None = Field(default=None, ge=1, le=720)
    checkin_reply_hours: int | None = Field(default=None, ge=1, le=168)
    max_checkins: int | None = Field(default=None, ge=0, le=20)
    due_soon_hours: int | None = Field(default=None, ge=1, le=720)
    voice_enabled: bool | None = None
    voice_for_urgent: bool | None = None
    calling_hours_start: int | None = Field(default=None, ge=0, le=23)
    calling_hours_end: int | None = Field(default=None, ge=1, le=24)
    timezone: str | None = Field(default=None, max_length=64)


class OfferRespond(BaseModel):
    accept: bool
    price_cents: int | None = Field(default=None, ge=1, le=10**9)


class ProgressIn(BaseModel):
    percent: int | None = Field(default=None, ge=0, le=100)
    note: str | None = Field(default=None, max_length=2000)
    done: bool = False
    blocked: bool = False


class TranscriptLine(BaseModel):
    speaker: Literal["agent", "vendor"]
    text: str = Field(max_length=5000)


class CallResult(BaseModel):
    org_slug: str
    call_id: str
    outcome: Literal["answered", "no_answer", "voicemail", "failed"]
    transcript: list[TranscriptLine] = Field(default_factory=list, max_length=200)


class CallOut(ORM):
    id: str
    vendor_id: str
    task_id: str | None
    purpose: str
    script: str
    transcript: list
    status: str
    provider: str | None
    error: str | None
    created_at: datetime
    completed_at: datetime | None
