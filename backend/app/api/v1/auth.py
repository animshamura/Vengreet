from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user
from app.core.config import settings
from app.core.db import get_db
from app.core.permissions import ROLE_PERMISSIONS
from app.core.ratelimit import login_limiter
from app.core.security import create_access_token, hash_token, new_refresh_token, verify_password
from app.core.time import aware, utcnow
from app.models import RefreshToken, User
from app.models.base import new_id
from app.schemas.common import LoginIn, MeOut, RefreshIn, TokenPair
from app.services import audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue(db: Session, user: User, family_id: str | None = None) -> TokenPair:
    raw, digest = new_refresh_token()
    db.add(RefreshToken(
        user_id=user.id, family_id=family_id or new_id(), token_hash=digest,
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
    ))
    return TokenPair(access_token=create_access_token(user.id, user.org_id, user.role), refresh_token=raw)


def _revoke_family(db: Session, family_id: str) -> None:
    db.execute(update(RefreshToken)
               .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=utcnow()))


@router.post("/login", response_model=TokenPair)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip, email = client_ip(request), body.email.lower()
    login_limiter.check(f"{ip}:{email}")
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    now = utcnow()

    if user and user.locked_until and aware(user.locked_until) > now:
        audit.record(db, org_id=user.org_id, actor_id=user.id, action="auth.login_blocked_locked", ip=ip)
        db.commit()
        raise HTTPException(423, "Account temporarily locked")

    if not verify_password(body.password, user.password_hash if user else None) or not (user and user.is_active):
        if user:
            user.failed_logins += 1
            if user.failed_logins >= settings.max_failed_logins:
                user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
                user.failed_logins = 0
        audit.record(db, org_id=user.org_id if user else None, actor_id=user.id if user else None,
                     action="auth.login_failed", details={"email": email}, ip=ip)
        db.commit()
        raise HTTPException(401, "Invalid credentials")

    user.failed_logins, user.locked_until = 0, None
    tokens = _issue(db, user)
    audit.record(db, org_id=user.org_id, actor_id=user.id, action="auth.login", entity_type="user",
                 entity_id=user.id, ip=ip)
    db.commit()
    return tokens


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if not rt:
        raise HTTPException(401, "Invalid refresh token")
    user = db.get(User, rt.user_id)
    if rt.revoked_at is not None:
        # Reuse of a rotated token => assume theft, kill the whole family.
        _revoke_family(db, rt.family_id)
        audit.record(db, org_id=user.org_id if user else None, actor_id=rt.user_id,
                     action="auth.refresh_reuse_detected", ip=ip)
        db.commit()
        raise HTTPException(401, "Refresh token reuse detected")
    if aware(rt.expires_at) <= utcnow() or not user or not user.is_active or user.deleted_at:
        raise HTTPException(401, "Refresh token expired")
    rt.revoked_at = utcnow()
    tokens = _issue(db, user, family_id=rt.family_id)
    audit.record(db, org_id=user.org_id, actor_id=user.id, action="auth.refresh", ip=ip)
    db.commit()
    return tokens


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if rt:
        _revoke_family(db, rt.family_id)
        user = db.get(User, rt.user_id)
        audit.record(db, org_id=user.org_id if user else None, actor_id=rt.user_id,
                     action="auth.logout", ip=client_ip(request))
        db.commit()


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)):
    out = MeOut.model_validate(user)
    out.permissions = sorted(ROLE_PERMISSIONS.get(user.role, set()))
    return out
