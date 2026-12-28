"""Invoices: submitted -> approved -> paid, or rejected. Records decisions made by people; moves no money."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require
from app.api.v1.tasks import get_task
from app.core.db import get_db
from app.core.permissions import Role
from app.core.time import utcnow
from app.models import Invoice, User
from app.schemas.common import ORM
from app.services import audit

router = APIRouter(prefix="/invoices", tags=["invoices"])


class InvoiceCreate(BaseModel):
    task_id: str
    amount_cents: int = Field(gt=0, le=10**9)
    reference: str | None = Field(default=None, max_length=100)


class PayIn(BaseModel):
    payment_reference: str = Field(min_length=1, max_length=100)


class InvoiceOut(ORM):
    id: str
    vendor_id: str
    task_id: str
    amount_cents: int
    agreed_price_cents: int | None
    reference: str | None
    status: str
    payment_reference: str | None


def _log(db, actor, request, inv, action):
    audit.record(db, org_id=inv.org_id, actor_id=actor.id, action=f"invoice.{action}", entity_type="invoice",
                 entity_id=inv.id, details={"amount_cents": inv.amount_cents}, ip=client_ip(request))


@router.get("", response_model=list[InvoiceOut])
def list_invoices(actor: User = Depends(require("invoice:read")), db: Session = Depends(get_db)):
    q = select(Invoice).order_by(Invoice.created_at.desc()).limit(200)
    if actor.role != Role.SUPER_ADMIN:
        q = q.where(Invoice.org_id == actor.org_id)
    return db.scalars(q).all()


@router.post("", response_model=InvoiceOut, status_code=201)
def create_invoice(body: InvoiceCreate, request: Request, actor: User = Depends(require("invoice:manage")),
                   db: Session = Depends(get_db)):
    t = get_task(db, actor, body.task_id)
    if t.status != "completed" or not t.assigned_vendor_id:
        raise HTTPException(409, "Only a completed work order with a vendor can be invoiced")
    inv = Invoice(org_id=t.org_id, vendor_id=t.assigned_vendor_id, task_id=t.id, amount_cents=body.amount_cents,
                  agreed_price_cents=t.agreed_price_cents, reference=body.reference)
    db.add(inv)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This work order already has an invoice")
    _log(db, actor, request, inv, "created")
    db.commit()
    return inv


def _move(db, actor, request, invoice_id: str, allowed: str, to: str, **values):
    q = select(Invoice).where(Invoice.id == invoice_id).with_for_update()
    if actor.role != Role.SUPER_ADMIN:
        q = q.where(Invoice.org_id == actor.org_id)
    inv = db.scalar(q)
    if not inv:
        raise HTTPException(404, "Not found")
    if inv.status != allowed:
        raise HTTPException(409, f"Invoice is {inv.status}")
    inv.status = to
    for k, v in values.items():
        setattr(inv, k, v)
    _log(db, actor, request, inv, to)
    db.commit()
    return inv


@router.post("/{invoice_id}/approve", response_model=InvoiceOut)
def approve(invoice_id: str, request: Request, actor: User = Depends(require("payment:approve")),
            db: Session = Depends(get_db)):
    return _move(db, actor, request, invoice_id, "submitted", "approved", approved_by=actor.id)


@router.post("/{invoice_id}/reject", response_model=InvoiceOut)
def reject(invoice_id: str, request: Request, actor: User = Depends(require("payment:approve")),
           db: Session = Depends(get_db)):
    return _move(db, actor, request, invoice_id, "submitted", "rejected")


@router.post("/{invoice_id}/pay", response_model=InvoiceOut)
def mark_paid(invoice_id: str, body: PayIn, request: Request, actor: User = Depends(require("payment:approve")),
              db: Session = Depends(get_db)):
    return _move(db, actor, request, invoice_id, "approved", "paid",
                 payment_reference=body.payment_reference, paid_at=utcnow())
