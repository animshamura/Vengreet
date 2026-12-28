from datetime import timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require, tenant_org_id
from app.core.db import get_db
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.core.security import hash_password
from app.core.time import utcnow
from app.models import Message, Organization, User, Vendor, VendorDocument, VendorEvent
from app.schemas.common import Page
from app.schemas.vendors import (DocumentCreate, DocumentOut, EventCreate, EventOut, MessageOut, PortalUserCreate,
                                 SendMessage, VendorCreate, VendorOut, VendorUpdate)
from app.services import audit, monitoring
from app.services.messaging import MessagingError, normalize_phone, send_to_vendor

router = APIRouter(prefix="/vendors", tags=["vendors"])


def get_vendor(db: Session, actor: User, vendor_id: str) -> Vendor:
    q = select(Vendor).where(Vendor.id == vendor_id, Vendor.deleted_at.is_(None))
    if actor.role != Role.SUPER_ADMIN:
        q = q.where(Vendor.org_id == actor.org_id)
    v = db.scalar(q)
    if not v:
        raise HTTPException(404, "Not found")  # same 404 for cross-tenant, as elsewhere
    return v


def out(v: Vendor) -> VendorOut:
    o = VendorOut.model_validate(v)
    o.has_portal_login = v.portal_user_id is not None
    return o


@router.post("", response_model=VendorOut, status_code=201)
def create_vendor(body: VendorCreate, request: Request, actor: User = Depends(require("vendor:manage")),
                  db: Session = Depends(get_db)):
    org_id = tenant_org_id(actor, body.org_id)
    if not org_id or not db.get(Organization, org_id):
        raise HTTPException(422, "Valid org_id required")
    if body.status in ("suspended", "terminated") and "vendor:suspend" not in ROLE_PERMISSIONS[actor.role]:
        raise HTTPException(403, "Permission denied")
    v = Vendor(org_id=org_id, name=body.name, category=body.category, contact_name=body.contact_name,
               email=body.email.lower() if body.email else None, phone=normalize_phone(body.phone),
               status=body.status, preferred_channel=body.preferred_channel, notes=body.notes)
    db.add(v)
    db.flush()
    audit.record(db, org_id=org_id, actor_id=actor.id, action="vendor.created", entity_type="vendor",
                 entity_id=v.id, ip=client_ip(request))
    db.commit()
    return out(v)


@router.get("", response_model=Page)
def list_vendors(org_id: str | None = None, status: str | None = None, q: str | None = None,
                 limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                 actor: User = Depends(require("vendor:read")), db: Session = Depends(get_db)):
    stmt = select(Vendor).where(Vendor.deleted_at.is_(None))
    scope = tenant_org_id(actor, org_id)
    if scope:
        stmt = stmt.where(Vendor.org_id == scope)
    if status:
        stmt = stmt.where(Vendor.status == status)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Vendor.name).like(like), func.lower(Vendor.email).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Vendor.name).limit(limit).offset(offset)).all()
    return Page(items=[out(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/{vendor_id}", response_model=VendorOut)
def read_vendor(vendor_id: str, actor: User = Depends(require("vendor:read")), db: Session = Depends(get_db)):
    return out(get_vendor(db, actor, vendor_id))


@router.patch("/{vendor_id}", response_model=VendorOut)
def update_vendor(vendor_id: str, body: VendorUpdate, request: Request,
                  actor: User = Depends(require("vendor:manage")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("status") in ("suspended", "terminated") and "vendor:suspend" not in ROLE_PERMISSIONS[actor.role]:
        raise HTTPException(403, "Permission denied")
    if "email" in changes and changes["email"]:
        changes["email"] = changes["email"].lower()
    if "phone" in changes:
        changes["phone"] = normalize_phone(changes["phone"])
    for k, val in changes.items():
        setattr(v, k, val)
    audit.record(db, org_id=v.org_id, actor_id=actor.id, action="vendor.updated", entity_type="vendor",
                 entity_id=v.id, details={"fields": sorted(changes)}, ip=client_ip(request))
    db.commit()
    return out(v)


@router.delete("/{vendor_id}", status_code=204)
def delete_vendor(vendor_id: str, request: Request, actor: User = Depends(require("vendor:manage", "vendor:suspend")),
                  db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    v.deleted_at = utcnow()
    audit.record(db, org_id=v.org_id, actor_id=actor.id, action="vendor.deleted", entity_type="vendor",
                 entity_id=v.id, ip=client_ip(request))
    db.commit()


# ---- portal login ---------------------------------------------------------------------------
@router.post("/{vendor_id}/portal-user", response_model=VendorOut, status_code=201)
def create_portal_user(vendor_id: str, body: PortalUserCreate, request: Request,
                       actor: User = Depends(require("vendor:manage")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    if v.portal_user_id:
        raise HTTPException(409, "Vendor already has a portal login")
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Email already in use")
    u = User(org_id=v.org_id, email=body.email.lower(), full_name=body.full_name,
             password_hash=hash_password(body.password), role=Role.VENDOR)
    db.add(u)
    db.flush()
    v.portal_user_id = u.id
    audit.record(db, org_id=v.org_id, actor_id=actor.id, action="vendor.portal_user_created",
                 entity_type="vendor", entity_id=v.id, details={"user_id": u.id}, ip=client_ip(request))
    db.commit()
    return out(v)


# ---- documents ------------------------------------------------------------------------------
@router.post("/{vendor_id}/documents", response_model=DocumentOut, status_code=201)
def add_document(vendor_id: str, body: DocumentCreate, request: Request,
                 actor: User = Depends(require("vendor:manage")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    d = VendorDocument(org_id=v.org_id, vendor_id=v.id, **body.model_dump())
    db.add(d)
    db.flush()
    audit.record(db, org_id=v.org_id, actor_id=actor.id, action="vendor.document_added", entity_type="vendor",
                 entity_id=v.id, details={"doc_id": d.id, "doc_type": d.doc_type}, ip=client_ip(request))
    db.commit()
    return d


@router.get("/{vendor_id}/documents", response_model=list[DocumentOut])
def list_documents(vendor_id: str, actor: User = Depends(require("vendor:read")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    return db.scalars(select(VendorDocument).where(VendorDocument.vendor_id == v.id)
                      .order_by(VendorDocument.expires_on)).all()


@router.delete("/{vendor_id}/documents/{doc_id}", status_code=204)
def delete_document(vendor_id: str, doc_id: str, request: Request,
                    actor: User = Depends(require("vendor:manage")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    d = db.scalar(select(VendorDocument).where(VendorDocument.id == doc_id, VendorDocument.vendor_id == v.id))
    if not d:
        raise HTTPException(404, "Not found")
    db.delete(d)
    audit.record(db, org_id=v.org_id, actor_id=actor.id, action="vendor.document_deleted", entity_type="vendor",
                 entity_id=v.id, details={"doc_id": doc_id}, ip=client_ip(request))
    db.commit()


MAX_FILE_BYTES = 5 * 1024 * 1024
FILE_SIGNATURES = {b"%PDF-": "application/pdf", b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}


def _document(db: Session, v: Vendor, doc_id: str) -> VendorDocument:
    d = db.scalar(select(VendorDocument).where(VendorDocument.id == doc_id, VendorDocument.vendor_id == v.id))
    if not d:
        raise HTTPException(404, "Not found")
    return d


@router.put("/{vendor_id}/documents/{doc_id}/file", response_model=DocumentOut)
def upload_document(vendor_id: str, doc_id: str, request: Request, file: UploadFile = File(...),
                    actor: User = Depends(require("vendor:manage")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    d = _document(db, v, doc_id)
    data = file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "File is larger than 5 MB")
    kind = next((t for sig, t in FILE_SIGNATURES.items() if data.startswith(sig)), None)
    if not kind:
        raise HTTPException(415, "Only PDF, PNG or JPEG files are accepted")
    name = "".join(c for c in (file.filename or "document") if c.isascii() and (c.isalnum() or c in "._- "))
    d.file_data, d.content_type, d.file_name = data, kind, name[-200:] or "document"
    audit.record(db, org_id=v.org_id, actor_id=actor.id, action="vendor.document_uploaded", entity_type="vendor",
                 entity_id=v.id, details={"doc_id": d.id, "bytes": len(data)}, ip=client_ip(request))
    db.commit()
    return d


@router.get("/{vendor_id}/documents/{doc_id}/file")
def download_document(vendor_id: str, doc_id: str, actor: User = Depends(require("compliance:read", "vendor:read")),
                      db: Session = Depends(get_db)):
    d = _document(db, get_vendor(db, actor, vendor_id), doc_id)
    if not d.file_data:
        raise HTTPException(404, "No file uploaded")
    return Response(d.file_data, media_type=d.content_type, headers={
        "Content-Disposition": f'attachment; filename="{d.file_name}"', "X-Content-Type-Options": "nosniff"})


# ---- performance events + scorecard ---------------------------------------------------------
@router.post("/{vendor_id}/events", response_model=EventOut, status_code=201)
def record_event(vendor_id: str, body: EventCreate, request: Request,
                 actor: User = Depends(require("monitoring:manage")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    when = body.occurred_at or utcnow()
    if when > utcnow() + timedelta(minutes=5):
        raise HTTPException(422, "occurred_at cannot be in the future")
    e = VendorEvent(org_id=v.org_id, vendor_id=v.id, kind=body.kind, note=body.note,
                    recorded_by=actor.id, occurred_at=when)
    db.add(e)
    db.flush()
    audit.record(db, org_id=v.org_id, actor_id=actor.id, action="vendor.event_recorded", entity_type="vendor",
                 entity_id=v.id, details={"event_id": e.id, "kind": e.kind}, ip=client_ip(request))
    db.commit()
    return e


@router.get("/{vendor_id}/events", response_model=list[EventOut])
def list_events(vendor_id: str, limit: int = Query(50, ge=1, le=200),
                actor: User = Depends(require("monitoring:read")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    return db.scalars(select(VendorEvent).where(VendorEvent.vendor_id == v.id)
                      .order_by(VendorEvent.occurred_at.desc()).limit(limit)).all()


@router.get("/{vendor_id}/scorecard")
def vendor_scorecard(vendor_id: str, actor: User = Depends(require("monitoring:read")),
                     db: Session = Depends(get_db)):
    return monitoring.scorecard(db, get_vendor(db, actor, vendor_id))


# ---- messaging ------------------------------------------------------------------------------
@router.post("/{vendor_id}/messages", response_model=MessageOut, status_code=201)
def send_message(vendor_id: str, body: SendMessage, request: Request,
                 actor: User = Depends(require("communication:send")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    try:
        msg = send_to_vendor(db, vendor=v, channel=body.channel or v.preferred_channel, subject=body.subject,
                             body=body.body, sender_id=actor.id, requires_reply=body.requires_reply,
                             reply_hours=body.reply_hours, ip=client_ip(request))
    except MessagingError as e:
        raise HTTPException(e.status, e.detail)
    db.commit()
    return msg


@router.get("/{vendor_id}/messages", response_model=Page)
def vendor_thread(vendor_id: str, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                  actor: User = Depends(require("communication:read")), db: Session = Depends(get_db)):
    v = get_vendor(db, actor, vendor_id)
    stmt = select(Message).where(Message.vendor_id == v.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Message.created_at.desc()).limit(limit).offset(offset)).all()
    return Page(items=[MessageOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)
