from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class PropertyCreate(BaseModel):
    address: str = Field(min_length=1, max_length=300)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    postal_code: str = Field(min_length=1, max_length=20)
    property_type: Literal["single_family", "multi_family", "condo", "commercial", "land"] = "single_family"
    occupancy_status: Literal["occupied", "vacant", "unknown"] = "unknown"
    exterior_condition: Literal["good", "fair", "poor", "damaged"] | None = None
    lockbox_code: str | None = Field(default=None, max_length=100)
    access_notes: str | None = Field(default=None, max_length=4000)
    last_inspected_on: date | None = None
    org_id: str | None = None


class PropertyUpdate(BaseModel):
    address: str | None = Field(default=None, min_length=1, max_length=300)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    state: str | None = Field(default=None, min_length=1, max_length=100)
    postal_code: str | None = Field(default=None, min_length=1, max_length=20)
    property_type: Literal["single_family", "multi_family", "condo", "commercial", "land"] | None = None
    occupancy_status: Literal["occupied", "vacant", "unknown"] | None = None
    exterior_condition: Literal["good", "fair", "poor", "damaged"] | None = None
    lockbox_code: str | None = Field(default=None, max_length=100)
    access_notes: str | None = Field(default=None, max_length=4000)
    last_inspected_on: date | None = None


class PropertyOut(ORM):
    id: str
    org_id: str
    address: str
    city: str
    state: str
    postal_code: str
    property_type: str
    occupancy_status: str
    exterior_condition: str | None
    lockbox_code: str | None
    access_notes: str | None
    last_inspected_on: date | None
    created_at: datetime
