"""Scanned document storage.

Every OCR scan is recorded here for audit/traceability. The file bytes are
stored base64 in the DB for simplicity (swap to S3 in AWS by changing the
storage column).

Polymorphic 'linked' fields let us associate a scan with whatever entity the
user eventually saves (animal, inventory_movement, etc.) — but the document
record itself is created the moment OCR runs, so we have an audit trail even
if the user abandons the form.
"""
from datetime import datetime

from sqlalchemy import String, DateTime, ForeignKey, Integer, JSON, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class ScannedDocument(Base):
    __tablename__ = "scanned_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_content_b64: Mapped[str] = mapped_column(String, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    # OCR results
    engine_name: Mapped[str] = mapped_column(String(50), nullable=False)
    overall_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    extraction_result: Mapped[dict] = mapped_column(JSON, nullable=False)

    # Polymorphic link to whatever entity used this scan (set when user saves the form)
    linked_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    linked_entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False, index=True
    )
