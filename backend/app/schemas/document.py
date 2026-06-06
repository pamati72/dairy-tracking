"""Document pipeline schemas."""
from datetime import datetime, date
from pydantic import BaseModel, Field, ConfigDict

from app.models.document import DocumentStatus, MatchType, ApprovalAction
from app.models.document_type import DocumentTypeKind


# --- Line items ---

class DocumentLineItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_name: str
    quantity: float | None
    unit: str | None
    unit_price: float | None
    total: float | None


# --- Document ---

class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_type_id: int
    document_type_code: str  # joined in the endpoint for convenience
    document_type_kind: DocumentTypeKind
    vendor_id: int | None
    vendor_name: str | None  # joined
    document_date: date | None
    reference_number: str | None
    total_amount: float | None
    storage_key: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    engine_name: str
    overall_confidence: float
    extracted_fields: dict
    warnings: list[str]
    status: DocumentStatus
    uploaded_by_id: int | None
    uploaded_at: datetime
    line_items: list[DocumentLineItemOut] = []


class DocumentListItem(BaseModel):
    """Lighter shape for list views; omits the heavy fields."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_type_code: str
    document_type_kind: DocumentTypeKind
    vendor_id: int | None
    vendor_name: str | None
    document_date: date | None
    reference_number: str | None
    total_amount: float | None
    original_filename: str
    overall_confidence: float
    status: DocumentStatus
    uploaded_at: datetime


# --- Match ---

class MatchCreate(BaseModel):
    delivery_receipt_id: int
    invoice_id: int
    notes: str | None = Field(default=None, max_length=1000)


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    delivery_receipt_id: int
    invoice_id: int
    match_type: MatchType
    confidence: float
    matched_by_id: int | None
    matched_at: datetime
    notes: str | None


class MatchedPairOut(BaseModel):
    """A match plus both documents, for the Pending Approval and Payment Due
    work baskets."""
    match: MatchOut
    delivery_receipt: DocumentListItem
    invoice: DocumentListItem


# --- Approval ---

class ApprovalCreate(BaseModel):
    action: ApprovalAction
    notes: str | None = Field(default=None, max_length=1000)


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_match_id: int
    action: ApprovalAction
    approved_by_id: int | None
    approved_at: datetime
    notes: str | None


# --- Payment ---

class MarkPaidIn(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)


# --- Event log ---

class EventLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    entity_type: str
    entity_id: int
    actor_user_id: int | None
    actor_email: str | None  # joined
    payload: dict
    occurred_at: datetime
