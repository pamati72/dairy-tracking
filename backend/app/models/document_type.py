"""Generic document type catalogue.

Coexists with the hardcoded `DocumentType` enum in app.services.ocr — that one
still drives the existing form-based OCR flows (animal, birth, milking, etc.).
This catalogue powers the *new* generic document pipeline: an admin defines a
document type and its expected fields, and uploaded files of that type are
extracted using those fields as a synonym/schema hint.

The `kind` column tells the AP workflow how to treat a document type:
  - delivery_receipt: lands in "to be matched" and is matched against invoices
  - invoice:          lands in "to be matched" and is matched against receipts
  - other:            extracted and stored, but not part of the AP matching flow
                      (e.g. lab reports, permits, contracts — useful audit
                      trail without forcing them through approval)
"""
from datetime import datetime
import enum

from sqlalchemy import String, DateTime, ForeignKey, Boolean, Integer, JSON, Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class DocumentTypeKind(str, enum.Enum):
    DELIVERY_RECEIPT = "delivery_receipt"
    INVOICE = "invoice"
    OTHER = "other"


class DocumentTypeDef(Base):
    """An admin-defined document type. `code` is the stable machine identifier
    used by API and OCR; `label` is for display."""
    __tablename__ = "document_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[DocumentTypeKind] = mapped_column(
        SqlEnum(DocumentTypeKind, name="document_type_kind",
                values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=DocumentTypeKind.OTHER,
    )
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.utcnow(),
        onupdate=lambda: datetime.utcnow(),
        nullable=False,
    )

    fields: Mapped[list["DocumentTypeField"]] = relationship(
        back_populates="document_type",
        cascade="all, delete-orphan",
        order_by="DocumentTypeField.display_order",
    )


class FieldDataType(str, enum.Enum):
    STRING = "string"
    NUMBER = "number"
    DATE = "date"
    BOOL = "bool"


class DocumentTypeField(Base):
    """One field that should be extracted from documents of a given type."""
    __tablename__ = "document_type_fields"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_type_id: Mapped[int] = mapped_column(
        ForeignKey("document_types.id", ondelete="CASCADE"), nullable=False, index=True
    )
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    data_type: Mapped[FieldDataType] = mapped_column(
        SqlEnum(FieldDataType, name="field_data_type",
                values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=FieldDataType.STRING,
    )
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # JSON array of alternate label strings the form might use.
    # Example: ["lot", "lot#", "batch number"] for field_name="lot_number".
    synonyms: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    document_type: Mapped["DocumentTypeDef"] = relationship(back_populates="fields")
