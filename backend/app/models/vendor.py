"""Vendors — counterparties on the AP side.

A small directory of suppliers. Used by the AP workflow:
  - Documents (delivery receipts, invoices) reference a vendor.
  - Auto-matching pairs receipts + invoices that share the same vendor.

Kept lightweight on purpose; this is not a full CRM.
"""
from datetime import datetime

from sqlalchemy import String, DateTime, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(primary_key=True)
    # `name` is what humans see and what OCR typically extracts. The
    # canonical (case-insensitive, trimmed) form is what the match algorithm
    # compares — kept denormalized in `name_normalized` so we can index it
    # and avoid LOWER() on every lookup.
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_normalized: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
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


def normalize_vendor_name(name: str) -> str:
    """Canonical form for vendor name comparison: lowercased, whitespace-collapsed."""
    return " ".join(name.lower().split())
