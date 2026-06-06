"""Birth event — creates a new animal (the calf) and links to the dam."""
from datetime import datetime, date

from sqlalchemy import Date, DateTime, ForeignKey, String, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Birth(Base):
    __tablename__ = "births"

    id: Mapped[int] = mapped_column(primary_key=True)
    calf_id: Mapped[int] = mapped_column(ForeignKey("animals.id"), nullable=False, unique=True)
    dam_id: Mapped[int] = mapped_column(ForeignKey("animals.id"), nullable=False)
    sire_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"), nullable=True)
    birth_date: Mapped[date] = mapped_column(Date, nullable=False)
    alive_at_birth: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    # Audit
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )
