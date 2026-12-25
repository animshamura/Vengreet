import hashlib
import json
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import aware, utcnow
from app.models.audit import AuditLog

GENESIS = "0" * 64


def _digest(prev: str, row: dict) -> str:
    return hashlib.sha256((prev + json.dumps(row, sort_keys=True, default=str)).encode()).hexdigest()


def _row(log: AuditLog) -> dict:
    return {
        "org_id": log.org_id, "actor_id": log.actor_id, "actor_type": log.actor_type,
        "action": log.action, "entity_type": log.entity_type, "entity_id": log.entity_id,
        "details": log.details, "created_at": aware(log.created_at).astimezone(timezone.utc).isoformat(),
    }


def _chain(org_id):
    col = AuditLog.org_id
    return col.is_(None) if org_id is None else col == org_id


def record(db: Session, *, org_id, action, actor_id=None, actor_type="user",
           entity_type=None, entity_id=None, details=None, ip=None) -> AuditLog:
    """Add an audit event to the current transaction (caller commits)."""
    last = db.scalar(select(AuditLog).where(_chain(org_id)).order_by(AuditLog.seq.desc()).limit(1))
    log = AuditLog(
        org_id=org_id, actor_id=actor_id, actor_type=actor_type, action=action,
        entity_type=entity_type, entity_id=entity_id, details=details or {}, ip=ip,
        created_at=utcnow(), prev_hash=last.hash if last else GENESIS, hash="",
    )
    log.hash = _digest(log.prev_hash, _row(log))
    db.add(log)
    db.flush()
    return log


def verify_chain(db: Session, org_id) -> dict:
    prev, checked = GENESIS, 0
    for log in db.scalars(select(AuditLog).where(_chain(org_id)).order_by(AuditLog.seq)):
        checked += 1
        if log.prev_hash != prev or log.hash != _digest(prev, _row(log)):
            return {"valid": False, "checked": checked, "first_invalid_seq": log.seq}
        prev = log.hash
    return {"valid": True, "checked": checked, "first_invalid_seq": None}
