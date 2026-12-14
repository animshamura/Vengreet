from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.models.base import Base, new_id

CHANNELS = ("email", "sms", "portal")


class Message(Base):
    """One message in a vendor's thread. Inbound content is untrusted data: stored and shown, never executed."""
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("org_id", "channel", "external_id", name="uq_message_external"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), index=True, nullable=False)
    direction: Mapped[str] = mapped_column(String(10), nullable=False)  # outbound | inbound
    channel: Mapped[str] = mapped_column(String(10), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)  # sent | failed | received
    provider: Mapped[str | None] = mapped_column(String(30))  # which adapter handled it (e.g. smtp, console, portal)
    error: Mapped[str | None] = mapped_column(String(300))
    external_id: Mapped[str | None] = mapped_column(String(200))
    sender_user_id: Mapped[str | None] = mapped_column(String(36))
    requires_reply: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reply_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
