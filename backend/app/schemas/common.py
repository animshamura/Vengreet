from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.permissions import Role
from app.core.security import MIN_PASSWORD_LENGTH


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: str
    org_id: str | None
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class MeOut(UserOut):
    permissions: list[str] = []


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH)
    role: Role
    org_id: str | None = None  # honored for super admins only


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    role: Role | None = None
    is_active: bool | None = None


class OrgCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,98}$")
    admin_email: EmailStr
    admin_full_name: str
    admin_password: str = Field(min_length=MIN_PASSWORD_LENGTH)


class OrgOut(ORM):
    id: str
    name: str
    slug: str
    is_active: bool
    settings: dict
    created_at: datetime


class AuditOut(ORM):
    seq: int
    org_id: str | None
    actor_id: str | None
    actor_type: str
    action: str
    entity_type: str | None
    entity_id: str | None
    details: dict
    ip: str | None
    created_at: datetime
    hash: str


class Page(BaseModel):
    items: list
    total: int
    limit: int
    offset: int
