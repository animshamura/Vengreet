from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, LargeBinary, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.models.base import Base, TimestampMixin, new_id

VENDOR_STATUSES = ("prospect", "active", "suspended", "terminated")
EVENT_KINDS = ("job_on_time", "job_late", "quality_pass", "quality_fail", "complaint")


class Vendor(Base, TimestampMixin):
    __tablename__ = "vendors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(String(100))  # trade / service type
    contact_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    phone: Mapped[str | None] = mapped_column(String(40), index=True)  # normalized digits with leading +
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False, index=True)
    preferred_channel: Mapped[str] = mapped_column(String(10), default="email", nullable=False)
    # Channels the vendor has opted out of (e.g. replied STOP). Sending to them is refused.
    opted_out_channels: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    portal_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), unique=True)
    notes: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VendorDocument(Base, TimestampMixin):
    """Compliance document metadata (insurance, license...). Expiry drives monitoring alerts."""
    __tablename__ = "vendor_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), index=True, nullable=False)
    doc_type: Mapped[str] = mapped_column(String(60), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(200))
    expires_on: Mapped[date | None] = mapped_column(Date)
    file_name: Mapped[str | None] = mapped_column(String(200))
    content_type: Mapped[str | None] = mapped_column(String(100))
    # Stored in the database so every API process sees the same files; loaded only on download.
    file_data: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)


class VendorEvent(Base):
    """A recorded performance observation (later phases create these from work orders/inspections)."""
    __tablename__ = "vendor_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[str | None] = mapped_column(String(36))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
