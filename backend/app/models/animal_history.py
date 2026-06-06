"""Animal history — append-only snapshots of prior versions.

Whenever an Animal row is updated, the row's PREVIOUS state is snapshotted
here with a valid_from/valid_to timestamp range. The animals table always
holds the current version; this table holds every prior version.

Captures changes from any source: imports, manual edits, status updates from
births/deaths/sales.
"""
from __future__ import annotations
from datetime import datetime, date
import enum

from sqlalchemy import (
    String, Date, DateTime, ForeignKey, Enum as SqlEnum, Numeric, Integer
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.animal import AnimalSex, AnimalStatus


class ChangeSource(str, enum.Enum):
    """Why the change happened — helps with auditing."""
    MANUAL = "manual"          # API endpoint, user edit
    IMPORT = "import"          # bulk upload
    BIRTH = "birth"            # auto-status update from birth event
    DEATH = "death"            # auto-status update from death event
    SALE = "sale"              # auto-status update from sale
    PURCHASE = "purchase"      # auto-update from purchase
    SYSTEM = "system"          # other automated change


class AnimalHistory(Base):
    """One row per historical version of an animal."""
    __tablename__ = "animal_history"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Which animal this version belongs to (NOT a FK to animals to allow
    # history retention even if an animal row is ever deleted).
    animal_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    # Sequential version number per animal, 1-based
    version: Mapped[int] = mapped_column(Integer, nullable=False)

    # Snapshot of the animal as it was during [valid_from, valid_to)
    tag_number: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sex: Mapped[AnimalSex] = mapped_column(
        SqlEnum(AnimalSex, name="animal_sex", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    breed: Mapped[str | None] = mapped_column(String(80), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[AnimalStatus] = mapped_column(
        SqlEnum(AnimalStatus, name="animal_status", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    dam_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sire_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    acquired_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    acquired_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    acquired_from: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    # Validity window: when this version was effective
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    # Why and by whom (we don't know the source at the DB level — the listener
    # consults a thread-local "change source" set by the application layer).
    change_source: Mapped[ChangeSource] = mapped_column(
        SqlEnum(ChangeSource, name="change_source", values_callable=lambda x: [e.value for e in x]),
        default=ChangeSource.MANUAL,
        nullable=False,
    )
    changed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    # JSON list of field names that changed in this version (vs. the next one)
    # — purely a convenience for the UI, computed by the listener.
    changed_fields: Mapped[str | None] = mapped_column(String(1000), nullable=True)
