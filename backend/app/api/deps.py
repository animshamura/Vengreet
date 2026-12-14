import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.core.security import decode_token
from app.models import User

bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                     db: Session = Depends(get_db)) -> User:
    unauth = HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if not creds:
        raise unauth
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise unauth
    if payload.get("type") != "access":
        raise unauth
    user = db.get(User, payload["sub"])
    if not user or not user.is_active or user.deleted_at is not None:
        raise unauth
    return user


def require(*perms: str):
    def dep(user: User = Depends(get_current_user)) -> User:
        granted = ROLE_PERMISSIONS.get(user.role, set())
        if not all(p in granted for p in perms):
            raise HTTPException(403, "Permission denied")
        return user
    return dep


def tenant_org_id(user: User, requested: str | None = None) -> str | None:
    """Tenant scope for a request. Non-super-admins are ALWAYS pinned to their own org."""
    if user.role == Role.SUPER_ADMIN:
        return requested
    return user.org_id
