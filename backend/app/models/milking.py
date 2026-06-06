"""Milk production records, per shift, per cow or bulk."""
from datetime import datetime, date
import enum

from sqlalchemy import Date, DateTime, ForeignKey, Enum as SqlEnum, Numeric, String, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Shift(str, enum.Enum):
    MORNING = "morning"
    MIDDAY = "midday"
    EVENING = "evening"


class Milking(Base):
    __tablename__ = "milkings"

    id: Mapped[int] = mapped_column(primary_key=True)
    # animal_id is nullable so we can record bulk (whole-herd) shifts without per-cow data
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"), nullable=True)
    milking_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    shift: Mapped[Shift] = mapped_column(SqlEnum(Shift, name="shift", values_callable=lambda x: [e.value for e in x]), nullable=False)
    volume_liters: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    fat_pct: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )

    __table_args__ = (
        Index("ix_milkings_date_shift", "milking_date", "shift"),
    )
