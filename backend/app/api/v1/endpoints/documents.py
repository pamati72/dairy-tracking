"""Documents pipeline endpoints.

Upload a document (PDF/image) → OCR → optionally auto-match with its
counterpart → land in the appropriate work basket. The reviewer then
approves or rejects, and finally marks paid.
"""
import io
import uuid
from datetime import date
from typing import Iterable

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, UploadFile, status, Query,
)
from fastapi.responses import StreamingResponse, RedirectResponse
from sqlalchemy import select, and_
from sqlalchemy.orm import Session, selectinload

from app.api.v1.deps import get_current_user, require_roles, require_write_access
from app.core.config import settings
from app.db.session import get_db
from app.models.document import (
    Document, DocumentLineItem, DocumentMatch, Approval,
    DocumentStatus, MatchType, ApprovalAction,
)
from app.models.document_type import DocumentTypeDef, DocumentTypeKind
from app.models.user import User, UserRole
from app.models.vendor import Vendor, normalize_vendor_name
from app.schemas.document import (
    DocumentOut, DocumentListItem, MatchCreate, MatchOut, MatchedPairOut,
    ApprovalCreate, ApprovalOut, MarkPaidIn,
)
from app.services.events import record_event
from app.services.matching import create_manual_match, try_auto_match
from app.services.notifications import notify_payment_due
from app.services.ocr.generic_engine import (
    GenericExtraction, extract_generic, normalize_item_name,
)
from app.services.storage import get_storage

router = APIRouter(prefix="/documents", tags=["documents"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _serialize_list_item(doc: Document, doc_type: DocumentTypeDef,
                        vendor: Vendor | None) -> DocumentListItem:
    return DocumentListItem(
        id=doc.id,
        document_type_code=doc_type.code,
        document_type_kind=doc_type.kind,
        vendor_id=doc.vendor_id,
        vendor_name=vendor.name if vendor else None,
        document_date=doc.document_date,
        reference_number=doc.reference_number,
        total_amount=float(doc.total_amount) if doc.total_amount is not None else None,
        original_filename=doc.original_filename,
        overall_confidence=doc.overall_confidence,
        status=doc.status,
        uploaded_at=doc.uploaded_at,
    )


def _serialize_full(doc: Document, doc_type: DocumentTypeDef,
                    vendor: Vendor | None) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        document_type_id=doc.document_type_id,
        document_type_code=doc_type.code,
        document_type_kind=doc_type.kind,
        vendor_id=doc.vendor_id,
        vendor_name=vendor.name if vendor else None,
        document_date=doc.document_date,
        reference_number=doc.reference_number,
        total_amount=float(doc.total_amount) if doc.total_amount is not None else None,
        storage_key=doc.storage_key,
        original_filename=doc.original_filename,
        content_type=doc.content_type,
        file_size_bytes=doc.file_size_bytes,
        engine_name=doc.engine_name,
        overall_confidence=doc.overall_confidence,
        extracted_fields=doc.extracted_fields,
        warnings=doc.warnings,
        status=doc.status,
        uploaded_by_id=doc.uploaded_by_id,
        uploaded_at=doc.uploaded_at,
        line_items=[
            {
                "id": li.id,
                "item_name": li.item_name,
                "quantity": float(li.quantity) if li.quantity is not None else None,
                "unit": li.unit,
                "unit_price": float(li.unit_price) if li.unit_price is not None else None,
                "total": float(li.total) if li.total is not None else None,
            }
            for li in doc.line_items
        ],  # type: ignore[arg-type]
    )


def _resolve_or_create_vendor(db: Session, vendor_name: str | None) -> Vendor | None:
    if not vendor_name:
        return None
    name = vendor_name.strip()
    if not name:
        return None
    normalized = normalize_vendor_name(name)
    existing = db.scalar(select(Vendor).where(Vendor.name_normalized == normalized))
    if existing:
        return existing
    v = Vendor(name=name, name_normalized=normalized, is_active=True)
    db.add(v)
    db.flush()
    return v


def _storage_key(filename: str) -> str:
    """Deterministic per-upload key under the configured prefix."""
    safe = (filename or "upload").rsplit("/", 1)[-1]
    return f"{settings.DOCUMENT_S3_KEY_PREFIX}{uuid.uuid4().hex}/{safe}"


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    document_type_id: int = Form(...),
    file: UploadFile = File(...),
    # Optional overrides — user can pre-fill these when OCR is unreliable
    vendor_id: int | None = Form(default=None),
    document_date: date | None = Form(default=None),
    reference_number: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    """Upload a file under a catalogue document type. Runs OCR, persists the
    file to S3 (or local fallback), creates the Document and line items,
    then attempts auto-match if applicable.
    """
    dt = db.get(DocumentTypeDef, document_type_id)
    if not dt:
        raise HTTPException(status_code=404, detail="Document type not found")
    if not dt.is_active:
        raise HTTPException(status_code=400, detail="Document type is inactive")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(content) > settings.OCR_MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large; max {settings.OCR_MAX_FILE_BYTES // (1024*1024)} MB",
        )

    # Ensure relationship is loaded for the generic extractor's synonym walk
    db.refresh(dt, ["fields"])

    extraction: GenericExtraction = extract_generic(content, file.content_type or "", dt)

    # Resolve vendor: explicit param wins; else use extracted name to find/create
    if vendor_id:
        vendor = db.get(Vendor, vendor_id)
        if not vendor:
            raise HTTPException(status_code=400, detail=f"Vendor {vendor_id} not found")
    else:
        vendor = _resolve_or_create_vendor(db, extraction.vendor_name)

    # Persist file
    storage = get_storage()
    key = _storage_key(file.filename or "upload")
    storage.put(key, content, file.content_type or "application/octet-stream")

    # Pick the effective values (overrides > extraction)
    eff_date = document_date or extraction.document_date
    eff_ref = (reference_number or extraction.reference_number or None)
    eff_total = extraction.total_amount

    doc = Document(
        document_type_id=dt.id,
        vendor_id=vendor.id if vendor else None,
        document_date=eff_date,
        reference_number=eff_ref,
        total_amount=eff_total,
        storage_key=key,
        original_filename=file.filename or "upload",
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(content),
        engine_name=extraction.engine_name,
        overall_confidence=extraction.overall_confidence,
        extracted_fields=extraction.extracted_fields,
        raw_text=extraction.raw_text,
        warnings=extraction.warnings,
        status=DocumentStatus.EXTRACTED,
        uploaded_by_id=user.id,
    )
    db.add(doc)
    db.flush()

    for li in extraction.line_items:
        db.add(DocumentLineItem(
            document_id=doc.id,
            item_name=li.item_name,
            item_name_normalized=normalize_item_name(li.item_name),
            quantity=li.quantity,
            unit=li.unit,
            unit_price=li.unit_price,
            total=li.total,
        ))
    db.flush()

    record_event(
        db,
        event_type="document_uploaded",
        entity_type="document",
        entity_id=doc.id,
        actor_user_id=user.id,
        payload={
            "document_type_code": dt.code,
            "vendor_id": doc.vendor_id,
            "engine": extraction.engine_name,
            "confidence": extraction.overall_confidence,
        },
    )

    # Try auto-match for delivery_receipt and invoice kinds
    try_auto_match(db, doc, dt)

    db.commit()
    db.refresh(doc)
    return _serialize_full(doc, dt, vendor)


# ---------------------------------------------------------------------------
# List / detail / file download
# ---------------------------------------------------------------------------

@router.get("", response_model=list[DocumentListItem])
def list_documents(
    status_filter: DocumentStatus | None = Query(default=None, alias="status"),
    vendor_id: int | None = None,
    document_type_id: int | None = None,
    kind: DocumentTypeKind | None = None,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = (
        select(Document, DocumentTypeDef, Vendor)
        .join(DocumentTypeDef, Document.document_type_id == DocumentTypeDef.id)
        .outerjoin(Vendor, Document.vendor_id == Vendor.id)
        .order_by(Document.uploaded_at.desc())
        .limit(limit)
    )
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
    if vendor_id:
        stmt = stmt.where(Document.vendor_id == vendor_id)
    if document_type_id:
        stmt = stmt.where(Document.document_type_id == document_type_id)
    if kind:
        stmt = stmt.where(DocumentTypeDef.kind == kind)

    rows = db.execute(stmt).all()
    return [_serialize_list_item(d, dt, v) for d, dt, v in rows]


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(
    doc_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    doc = db.get(Document, doc_id, options=[selectinload(Document.line_items)])
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    dt = db.get(DocumentTypeDef, doc.document_type_id)
    vendor = db.get(Vendor, doc.vendor_id) if doc.vendor_id else None
    return _serialize_full(doc, dt, vendor)


@router.get("/{doc_id}/file")
def download_document_file(
    doc_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    storage = get_storage()
    # Prefer presigned URL when the backend supports it (S3)
    url = storage.presigned_url(doc.storage_key, expires_in=300)
    if url:
        return RedirectResponse(url=url, status_code=302)
    content = storage.get(doc.storage_key)
    return StreamingResponse(
        io.BytesIO(content),
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.original_filename}"',
        },
    )


# ---------------------------------------------------------------------------
# Work baskets
# ---------------------------------------------------------------------------

@router.get("/baskets/to-be-matched", response_model=list[DocumentListItem])
def basket_to_be_matched(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Documents in EXTRACTED state, restricted to receipt/invoice kinds.
    Documents of kind=other never enter this basket (no AP matching)."""
    stmt = (
        select(Document, DocumentTypeDef, Vendor)
        .join(DocumentTypeDef, Document.document_type_id == DocumentTypeDef.id)
        .outerjoin(Vendor, Document.vendor_id == Vendor.id)
        .where(
            Document.status == DocumentStatus.EXTRACTED,
            DocumentTypeDef.kind.in_([
                DocumentTypeKind.DELIVERY_RECEIPT, DocumentTypeKind.INVOICE,
            ]),
        )
        .order_by(Document.uploaded_at.desc())
    )
    rows = db.execute(stmt).all()
    return [_serialize_list_item(d, dt, v) for d, dt, v in rows]


def _list_pairs(db: Session, statuses: Iterable[DocumentStatus]) -> list[MatchedPairOut]:
    statuses = list(statuses)
    # We list active matches: receipt status in `statuses` (invoice has same status by design).
    stmt = (
        select(DocumentMatch)
        .join(Document, Document.id == DocumentMatch.delivery_receipt_id)
        .where(Document.status.in_(statuses))
        .order_by(DocumentMatch.matched_at.desc())
    )
    matches = db.scalars(stmt).all()
    out: list[MatchedPairOut] = []
    for m in matches:
        receipt = db.get(Document, m.delivery_receipt_id)
        invoice = db.get(Document, m.invoice_id)
        if not receipt or not invoice:
            continue
        # Skip rejected pairs (both docs reverted to EXTRACTED) — defensive.
        if receipt.status not in statuses or invoice.status not in statuses:
            continue
        receipt_dt = db.get(DocumentTypeDef, receipt.document_type_id)
        invoice_dt = db.get(DocumentTypeDef, invoice.document_type_id)
        receipt_v = db.get(Vendor, receipt.vendor_id) if receipt.vendor_id else None
        invoice_v = db.get(Vendor, invoice.vendor_id) if invoice.vendor_id else None
        out.append(MatchedPairOut(
            match=MatchOut.model_validate(m),
            delivery_receipt=_serialize_list_item(receipt, receipt_dt, receipt_v),
            invoice=_serialize_list_item(invoice, invoice_dt, invoice_v),
        ))
    return out


@router.get("/baskets/pending-approval", response_model=list[MatchedPairOut])
def basket_pending_approval(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return _list_pairs(db, [DocumentStatus.MATCHED])


@router.get("/baskets/payment-due", response_model=list[MatchedPairOut])
def basket_payment_due(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return _list_pairs(db, [DocumentStatus.APPROVED])


# ---------------------------------------------------------------------------
# Match / approve / reject / pay
# ---------------------------------------------------------------------------

@router.post("/match", response_model=MatchOut, status_code=status.HTTP_201_CREATED)
def manual_match(
    payload: MatchCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    try:
        match = create_manual_match(
            db,
            delivery_receipt_id=payload.delivery_receipt_id,
            invoice_id=payload.invoice_id,
            user_id=user.id,
            notes=payload.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.commit()
    db.refresh(match)
    return MatchOut.model_validate(match)


def _require_approver(user: User) -> User:
    if user.role not in {UserRole.OWNER, UserRole.MANAGER, UserRole.ACCOUNTANT}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner, manager, or accountant can approve/reject matches",
        )
    return user


@router.post("/matches/{match_id}/decide",
             response_model=ApprovalOut,
             status_code=status.HTTP_201_CREATED)
def decide_match(
    match_id: int,
    payload: ApprovalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_approver(user)
    match = db.get(DocumentMatch, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    receipt = db.get(Document, match.delivery_receipt_id)
    invoice = db.get(Document, match.invoice_id)
    if not receipt or not invoice:
        raise HTTPException(status_code=500, detail="Match references missing documents")

    if receipt.status != DocumentStatus.MATCHED or invoice.status != DocumentStatus.MATCHED:
        raise HTTPException(
            status_code=400,
            detail=f"Match is not pending approval "
                   f"(receipt={receipt.status.value}, invoice={invoice.status.value})",
        )

    approval = Approval(
        document_match_id=match.id,
        action=payload.action,
        approved_by_id=user.id,
        notes=payload.notes,
    )
    db.add(approval)

    if payload.action == ApprovalAction.APPROVED:
        receipt.status = DocumentStatus.APPROVED
        invoice.status = DocumentStatus.APPROVED
        record_event(
            db,
            event_type="match_approved",
            entity_type="document_match",
            entity_id=match.id,
            actor_user_id=user.id,
            payload={
                "delivery_receipt_id": receipt.id,
                "invoice_id": invoice.id,
                "notes": payload.notes,
            },
        )
        # Fire payment-due notification (non-fatal on failure)
        vendor = db.get(Vendor, invoice.vendor_id) if invoice.vendor_id else None
        recipients = list(settings.NOTIFICATION_DEFAULT_RECIPIENTS)
        if recipients:
            notify_payment_due(
                to=recipients,
                vendor_name=vendor.name if vendor else "(unknown vendor)",
                total_amount=float(invoice.total_amount) if invoice.total_amount else None,
                reference_number=invoice.reference_number,
                document_match_id=match.id,
            )
    else:  # REJECTED
        # Both documents go back to EXTRACTED — they can be re-matched.
        receipt.status = DocumentStatus.EXTRACTED
        invoice.status = DocumentStatus.EXTRACTED
        record_event(
            db,
            event_type="match_rejected",
            entity_type="document_match",
            entity_id=match.id,
            actor_user_id=user.id,
            payload={
                "delivery_receipt_id": receipt.id,
                "invoice_id": invoice.id,
                "notes": payload.notes,
            },
        )

    db.commit()
    db.refresh(approval)
    return ApprovalOut.model_validate(approval)


@router.post("/matches/{match_id}/mark-paid",
             response_model=MatchOut)
def mark_paid(
    match_id: int,
    payload: MarkPaidIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_approver(user)
    match = db.get(DocumentMatch, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    receipt = db.get(Document, match.delivery_receipt_id)
    invoice = db.get(Document, match.invoice_id)
    if not receipt or not invoice:
        raise HTTPException(status_code=500, detail="Match references missing documents")
    if receipt.status != DocumentStatus.APPROVED or invoice.status != DocumentStatus.APPROVED:
        raise HTTPException(
            status_code=400,
            detail=f"Match is not in payment-due state "
                   f"(receipt={receipt.status.value}, invoice={invoice.status.value})",
        )

    receipt.status = DocumentStatus.PAID
    invoice.status = DocumentStatus.PAID
    record_event(
        db,
        event_type="payment_recorded",
        entity_type="document_match",
        entity_id=match.id,
        actor_user_id=user.id,
        payload={
            "delivery_receipt_id": receipt.id,
            "invoice_id": invoice.id,
            "notes": payload.notes,
            "amount": float(invoice.total_amount) if invoice.total_amount else None,
        },
    )
    db.commit()
    db.refresh(match)
    return MatchOut.model_validate(match)


# ---------------------------------------------------------------------------
# Field overrides (lightweight — primarily for fixing extraction misses)
# ---------------------------------------------------------------------------

@router.patch("/{doc_id}/fields", response_model=DocumentOut)
def update_document_fields(
    doc_id: int,
    vendor_id: int | None = Form(default=None),
    document_date: date | None = Form(default=None),
    reference_number: str | None = Form(default=None),
    total_amount: float | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    """Override header fields on a document. Only allowed while the document
    is in EXTRACTED state (i.e. not yet matched/approved/paid)."""
    doc = db.get(Document, doc_id, options=[selectinload(Document.line_items)])
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.status != DocumentStatus.EXTRACTED:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot edit fields once status is {doc.status.value}; "
                   f"reject the current match first if needed",
        )
    changes: dict = {}
    if vendor_id is not None:
        v = db.get(Vendor, vendor_id)
        if not v:
            raise HTTPException(status_code=400, detail=f"Vendor {vendor_id} not found")
        doc.vendor_id = vendor_id
        changes["vendor_id"] = vendor_id
    if document_date is not None:
        doc.document_date = document_date
        changes["document_date"] = document_date.isoformat()
    if reference_number is not None:
        doc.reference_number = reference_number
        changes["reference_number"] = reference_number
    if total_amount is not None:
        doc.total_amount = total_amount
        changes["total_amount"] = total_amount
    if changes:
        record_event(
            db,
            event_type="document_fields_edited",
            entity_type="document",
            entity_id=doc.id,
            actor_user_id=user.id,
            payload=changes,
        )
    db.commit()
    db.refresh(doc)
    dt = db.get(DocumentTypeDef, doc.document_type_id)
    vendor = db.get(Vendor, doc.vendor_id) if doc.vendor_id else None
    return _serialize_full(doc, dt, vendor)
