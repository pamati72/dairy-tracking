"""Documents pipeline: upload → extract → match → approve → pay.

This is separate from `scanned_documents`, which is the audit trail for
form-based OCR scans (a one-shot extraction the user uses to pre-fill a form).
Documents in this module are *first-class entities* that move through the AP
workflow.

Tables:
  - documents              the uploaded file + extraction
  - document_line_items    itemized rows (used for substring item matching)
  - document_matches       links a delivery receipt to an invoice
  - approvals              audit trail of approve/reject decisions
  - event_log              unified user-visible audit log
"""
from datetime import datetime, date
import enum

from sqlalchemy import (
    String, Integer, ForeignKey, DateTime, Date, JSON, Numeric, Float,
    Enum as SqlEnum, Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class DocumentStatus(str, enum.Enum):
    EXTRACTED = "extracted"      # OCR done, awaiting match
    MATCHED = "matched"          # paired with its counterpart
    APPROVED = "approved"        # reviewer signed off
    PAID = "paid"                # payment recorded
    REJECTED = "rejected"        # reviewer rejected the match


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Catalogue type (the admin-defined document type)
    document_type_id: Mapped[int] = mapped_column(
        ForeignKey("document_types.id"), nullable=False, index=True
    )

    # Vendor — null if OCR could not match a vendor; user can fix later
    vendor_id: Mapped[int | None] = mapped_column(
        ForeignKey("vendors.id"), nullable=True, index=True
    )

    # Extracted business metadata (denormalized from extracted_fields for
    # fast filtering / sorting — the source of truth is `extracted_fields`).
    document_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    reference_number: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    total_amount: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)

    # Storage
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    # OCR
    engine_name: Mapped[str] = mapped_column(String(50), nullable=False)
    overall_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    extracted_fields: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    raw_text: Mapped[str] = mapped_column(String, nullable=False, default="")
    warnings: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    # Workflow
    status: Mapped[DocumentStatus] = mapped_column(
        SqlEnum(DocumentStatus, name="document_status",
                values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=DocumentStatus.EXTRACTED,
        index=True,
    )

    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False, index=True
    )

    line_items: Mapped[list["DocumentLineItem"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentLineItem(Base):
    """One row of items billed/delivered. Drives substring item-matching."""
    __tablename__ = "document_line_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Denormalized lowercase form for case-insensitive substring matching.
    item_name_normalized: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    quantity: Mapped[float | None] = mapped_column(Numeric(14, 3), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unit_price: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    total: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)

    document: Mapped["Document"] = relationship(back_populates="line_items")


class MatchType(str, enum.Enum):
    AUTO = "auto"
    MANUAL = "manual"


class DocumentMatch(Base):
    """Links a delivery receipt to an invoice. The receipt and invoice are
    both `documents` rows; this table records the pairing."""
    __tablename__ = "document_matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    delivery_receipt_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"), nullable=False, index=True
    )
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"), nullable=False, index=True
    )
    match_type: Mapped[MatchType] = mapped_column(
        SqlEnum(MatchType, name="match_type",
                values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    matched_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    matched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    # A given receipt or invoice can only be in one active match at a time.
    # We don't enforce this with a unique index because rejected matches
    # remain in the history; the application logic blocks duplicate active
    # matches (see services/matching.py).
    __table_args__ = (
        Index("ix_doc_match_pair", "delivery_receipt_id", "invoice_id"),
    )


class ApprovalAction(str, enum.Enum):
    APPROVED = "approved"
    REJECTED = "rejected"


class Approval(Base):
    """Audit trail for approve/reject decisions on a matched pair."""
    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_match_id: Mapped[int] = mapped_column(
        ForeignKey("document_matches.id"), nullable=False, index=True
    )
    action: Mapped[ApprovalAction] = mapped_column(
        SqlEnum(ApprovalAction, name="approval_action",
                values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False, index=True
    )
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)


class EventLog(Base):
    """Append-only, user-visible event log. Every state change in the AP
    workflow appends a row here, with a JSON payload describing what changed.

    Surfaced on the Event Log page so users can review activity before making
    payments (per the v1 spec — Quickbooks integration is phase 2)."""
    __tablename__ = "event_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False, index=True
    )
