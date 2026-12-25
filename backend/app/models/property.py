from datetime import date

from sqlalchemy import Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, new_id


class Property(Base, TimestampMixin):
    __tablename__ = "properties"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False)
    property_type: Mapped[str] = mapped_column(String(50), default="single_family", nullable=False)
    occupancy_status: Mapped[str] = mapped_column(String(30), default="unknown", nullable=False)
    exterior_condition: Mapped[str | None] = mapped_column(String(30))
    lockbox_code: Mapped[str | None] = mapped_column(String(100))
    access_notes: Mapped[str | None] = mapped_column(Text)
    last_inspected_on: Mapped[date | None] = mapped_column(Date)
