"""AP matching: pair delivery receipts with invoices.

Per the agreed spec:
  - vendor must match (same vendor_id; we ignore documents without one)
  - invoice document_date must be >= delivery receipt document_date
    (invoices come after deliveries)
  - at least one line item must overlap by **substring** match (case-insensitive,
    whitespace-collapsed) — either side's name contains the other side's name

If exactly ONE counterpart matches, the documents are auto-linked and both
move to MATCHED. If zero or multiple, both stay EXTRACTED and the user
resolves the ambiguity in the "To Be Matched" work basket.

Manual matching is also exposed via POST /documents/match — the user picks
any two documents and the system records a manual match (no validation
beyond "both documents exist and are unmatched"). This is the escape hatch
when OCR misses something the user can see on the document.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import select, and_, or_
from sqlalchemy.orm import Session

from app.models.document import (
    Document, DocumentLineItem, DocumentMatch, DocumentStatus, MatchType,
)
from app.models.document_type import DocumentTypeDef, DocumentTypeKind
from app.services.events import record_event

logger = logging.getLogger(__name__)


@dataclass
class MatchAttempt:
    """Result of the auto-match attempt after upload."""
    matched: bool
    match_id: int | None = None
    counterpart_id: int | None = None
    candidates: int = 0
    reason: str = ""


def _items_overlap_substring(
    db: Session,
    receipt_id: int,
    invoice_id: int,
) -> bool:
    """Are there any line items between these two documents where one's
    normalized name is a substring of the other's? Implemented with two SQL
    queries (one set per side) and an in-memory check — substring matching
    isn't index-friendly on either side. The line-item counts per document
    are small (typically <50), so this is fine."""
    rec_names = db.scalars(
        select(DocumentLineItem.item_name_normalized).where(
            DocumentLineItem.document_id == receipt_id
        )
    ).all()
    inv_names = db.scalars(
        select(DocumentLineItem.item_name_normalized).where(
            DocumentLineItem.document_id == invoice_id
        )
    ).all()
    if not rec_names or not inv_names:
        return False
    for r in rec_names:
        if not r:
            continue
        for i in inv_names:
            if not i:
                continue
            if r in i or i in r:
                return True
    return False


def _is_already_matched(db: Session, document_id: int) -> bool:
    """Has this doc already been linked in an active match (not rejected)?"""
    # A match is "active" if no Approval row with action=rejected references it.
    # Simpler proxy: the document's status. If it's MATCHED/APPROVED/PAID, it's
    # in an active match. EXTRACTED/REJECTED → free to match.
    doc = db.get(Document, document_id)
    if not doc:
        return False
    return doc.status in (
        DocumentStatus.MATCHED, DocumentStatus.APPROVED, DocumentStatus.PAID
    )


def try_auto_match(
    db: Session,
    new_doc: Document,
    new_doc_type: DocumentTypeDef,
) -> MatchAttempt:
    """Attempt to auto-link `new_doc` to its counterpart.

    The kind of `new_doc_type` decides which side we're searching for:
      - DELIVERY_RECEIPT new doc → search invoices
      - INVOICE new doc          → search delivery receipts
      - OTHER                    → no AP matching, skip
    """
    if new_doc_type.kind == DocumentTypeKind.OTHER:
        return MatchAttempt(matched=False, reason="document type is not part of AP workflow")

    if new_doc.vendor_id is None:
        return MatchAttempt(matched=False, reason="no vendor on uploaded document")
    if new_doc.document_date is None:
        return MatchAttempt(matched=False, reason="no document date")

    # Find counterpart candidates
    counterpart_kind = (
        DocumentTypeKind.INVOICE
        if new_doc_type.kind == DocumentTypeKind.DELIVERY_RECEIPT
        else DocumentTypeKind.DELIVERY_RECEIPT
    )

    # Date constraint: invoice_date >= delivery_date
    if new_doc_type.kind == DocumentTypeKind.DELIVERY_RECEIPT:
        date_filter = Document.document_date >= new_doc.document_date
    else:  # we're the invoice; counterpart receipts must be on/before us
        date_filter = Document.document_date <= new_doc.document_date

    stmt = (
        select(Document.id)
        .join(DocumentTypeDef, Document.document_type_id == DocumentTypeDef.id)
        .where(
            DocumentTypeDef.kind == counterpart_kind,
            Document.vendor_id == new_doc.vendor_id,
            Document.document_date.is_not(None),
            date_filter,
            Document.status == DocumentStatus.EXTRACTED,
            Document.id != new_doc.id,
        )
    )
    candidate_ids = db.scalars(stmt).all()

    # Filter by substring item overlap
    matches: list[int] = []
    for cid in candidate_ids:
        if new_doc_type.kind == DocumentTypeKind.DELIVERY_RECEIPT:
            receipt_id, invoice_id = new_doc.id, cid
        else:
            receipt_id, invoice_id = cid, new_doc.id
        if _items_overlap_substring(db, receipt_id, invoice_id):
            matches.append(cid)

    if len(matches) != 1:
        return MatchAttempt(
            matched=False,
            candidates=len(matches),
            reason=(
                "no item overlap with any candidate" if not matches
                else f"{len(matches)} candidates — manual selection required"
            ),
        )

    counterpart_id = matches[0]
    if new_doc_type.kind == DocumentTypeKind.DELIVERY_RECEIPT:
        receipt_id, invoice_id = new_doc.id, counterpart_id
    else:
        receipt_id, invoice_id = counterpart_id, new_doc.id

    match = DocumentMatch(
        delivery_receipt_id=receipt_id,
        invoice_id=invoice_id,
        match_type=MatchType.AUTO,
        confidence=1.0,
        matched_by_id=None,
    )
    db.add(match)
    # Move both docs to MATCHED
    new_doc.status = DocumentStatus.MATCHED
    counterpart = db.get(Document, counterpart_id)
    if counterpart:
        counterpart.status = DocumentStatus.MATCHED
    db.flush()  # to get match.id

    record_event(
        db,
        event_type="document_matched_auto",
        entity_type="document_match",
        entity_id=match.id,
        actor_user_id=None,
        payload={
            "delivery_receipt_id": receipt_id,
            "invoice_id": invoice_id,
            "vendor_id": new_doc.vendor_id,
        },
    )

    return MatchAttempt(
        matched=True,
        match_id=match.id,
        counterpart_id=counterpart_id,
        candidates=1,
        reason="auto-matched on vendor + date + substring item overlap",
    )


def create_manual_match(
    db: Session,
    delivery_receipt_id: int,
    invoice_id: int,
    user_id: int,
    notes: str | None,
) -> DocumentMatch:
    """User-initiated match between two documents. Raises ValueError on
    invalid input — the endpoint converts to HTTP 400."""
    if delivery_receipt_id == invoice_id:
        raise ValueError("Cannot match a document to itself")

    receipt = db.get(Document, delivery_receipt_id)
    invoice = db.get(Document, invoice_id)
    if not receipt or not invoice:
        raise ValueError("One or both documents not found")

    receipt_type = db.get(DocumentTypeDef, receipt.document_type_id)
    invoice_type = db.get(DocumentTypeDef, invoice.document_type_id)
    if not receipt_type or not invoice_type:
        raise ValueError("Document type missing")

    if receipt_type.kind != DocumentTypeKind.DELIVERY_RECEIPT:
        raise ValueError(
            f"First argument must be a delivery_receipt document type, "
            f"got '{receipt_type.kind.value}'"
        )
    if invoice_type.kind != DocumentTypeKind.INVOICE:
        raise ValueError(
            f"Second argument must be an invoice document type, "
            f"got '{invoice_type.kind.value}'"
        )

    if _is_already_matched(db, delivery_receipt_id):
        raise ValueError("Delivery receipt is already in an active match")
    if _is_already_matched(db, invoice_id):
        raise ValueError("Invoice is already in an active match")

    match = DocumentMatch(
        delivery_receipt_id=delivery_receipt_id,
        invoice_id=invoice_id,
        match_type=MatchType.MANUAL,
        confidence=1.0,
        matched_by_id=user_id,
        notes=notes,
    )
    db.add(match)
    receipt.status = DocumentStatus.MATCHED
    invoice.status = DocumentStatus.MATCHED
    db.flush()

    record_event(
        db,
        event_type="document_matched_manual",
        entity_type="document_match",
        entity_id=match.id,
        actor_user_id=user_id,
        payload={
            "delivery_receipt_id": delivery_receipt_id,
            "invoice_id": invoice_id,
            "notes": notes,
        },
    )
    return match
