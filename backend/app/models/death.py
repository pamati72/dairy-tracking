"""Death and cull events."""
from datetime import datetime, date
import enum

from sqlalchemy import Date, DateTime, ForeignKey, String, Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class DeathDisposition(str, enum.Enum):
    NATURAL = "natural"
    CULLED = "culled"
    ACCIDENT = "accident"
    UNKNOWN = "unknown"


class Death(Base):
    __tablename__ = "deaths"

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id"), nullable=False, unique=True)
    death_date: Mapped[date] = mapped_column(Date, nullable=False)
    disposition: Mapped[DeathDisposition] = mapped_column(
        SqlEnum(DeathDisposition, name="death_disposition", values_callable=lambda x: [e.value for e in x]),
        default=DeathDisposition.NATURAL,
        nullable=False,
    )
    cause: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )
