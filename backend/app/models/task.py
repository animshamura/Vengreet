from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.models.base import Base, TimestampMixin, new_id

TASK_STATUSES = ("open", "offered", "pending_approval", "assigned", "in_progress", "pending_review",
                 "completed", "cancelled")
ASSIGNED_STATUSES = ("assigned", "in_progress", "pending_review")
TERMINAL_STATUSES = ("completed", "cancelled")


class Task(Base, TimestampMixin):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    property_id: Mapped[str | None] = mapped_column(ForeignKey("properties.id"), index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(100))
    work_order_type: Mapped[str] = mapped_column(String(20), default="maintenance", nullable=False)
    priority: Mapped[str] = mapped_column(String(10), default="normal", nullable=False)  # normal | urgent
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False, index=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    budget_cents: Mapped[int | None] = mapped_column(Integer)
    # True = the AI agent may contact vendors, chase offers and check in on this task by itself.
    agent_managed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    assigned_vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id"), index=True)
    agreed_price_cents: Mapped[int | None] = mapped_column(Integer)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_update_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    checkin_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_checkin_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Non-null = a human needs to look (ambiguous reply, no eligible vendor, approval needed, vendor blocked...)
    attention_reason: Mapped[str | None] = mapped_column(String(300))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))


class TaskOffer(Base):
    __tablename__ = "task_offers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), index=True, nullable=False)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), index=True, nullable=False)
    # sent | accepted | declined | expired | withdrawn | no_contact | failed
    status: Mapped[str] = mapped_column(String(12), default="sent", nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(10), nullable=False)
    price_cents: Mapped[int | None] = mapped_column(Integer)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_via: Mapped[str | None] = mapped_column(String(10))


class TaskEvent(Base):
    """Timeline of everything that happened to a task, including every agent decision and why."""
    __tablename__ = "task_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(10), nullable=False)  # user | agent | vendor | system
    actor_id: Mapped[str | None] = mapped_column(String(36))
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Call(Base):
    """An AI voice call to a vendor (offer outreach or status check-in)."""
    __tablename__ = "calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), index=True, nullable=False)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(10), nullable=False)  # offer | checkin
    status: Mapped[str] = mapped_column(String(12), nullable=False)  # placed | completed | no_answer | voicemail | failed
    script: Mapped[str] = mapped_column(Text, nullable=False)
    transcript: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(30))
    provider_call_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    provider_status: Mapped[str | None] = mapped_column(String(30))
    error: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
