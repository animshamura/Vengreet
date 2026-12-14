from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Integer, String, event
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

_PK = BigInteger().with_variant(Integer, "sqlite")


class AuditLog(Base):
    """Append-only, hash-chained per organization (org_id NULL = platform chain)."""

    __tablename__ = "audit_logs"

    seq: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    org_id: Mapped[str | None] = mapped_column(String(36), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(36))
    actor_type: Mapped[str] = mapped_column(String(20), default="user", nullable=False)  # user|agent|system
    action: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(36))
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    hash: Mapped[str] = mapped_column(String(64), nullable=False)


@event.listens_for(AuditLog, "before_update")
def _no_update(*_):
    raise RuntimeError("audit_logs is immutable")


@event.listens_for(AuditLog, "before_delete")
def _no_delete(*_):
    raise RuntimeError("audit_logs is immutable")
