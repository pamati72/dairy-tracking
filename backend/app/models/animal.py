"""Animal master record — long-lived entity for each cow/calf."""
from __future__ import annotations
from datetime import datetime, date
import enum

from sqlalchemy import String, Date, DateTime, Enum as SqlEnum, ForeignKey, Numeric, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class AnimalSex(str, enum.Enum):
    FEMALE = "female"
    MALE = "male"


class AnimalStatus(str, enum.Enum):
    ACTIVE = "active"        # in the herd, generic
    LACTATING = "lactating"
    DRY = "dry"
    PREGNANT = "pregnant"
    SOLD = "sold"
    DEAD = "dead"
    CULLED = "culled"


class Animal(Base):
    __tablename__ = "animals"

    id: Mapped[int] = mapped_column(primary_key=True)
    tag_number: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sex: Mapped[AnimalSex] = mapped_column(SqlEnum(AnimalSex, name="animal_sex", values_callable=lambda x: [e.value for e in x]), nullable=False)
    breed: Mapped[str | None] = mapped_column(String(80), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[AnimalStatus] = mapped_column(
        SqlEnum(AnimalStatus, name="animal_status", values_callable=lambda x: [e.value for e in x]),
        default=AnimalStatus.ACTIVE,
        nullable=False,
    )

    # Lineage (nullable, both reference same table)
    dam_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"), nullable=True)
    sire_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"), nullable=True)

    # Purchase info (only set if animal was bought, not born here)
    acquired_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    acquired_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    acquired_from: Mapped[str | None] = mapped_column(String(255), nullable=True)

    notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    # Audit
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.utcnow(),
        onupdate=lambda: datetime.utcnow(),
        nullable=False,
    )

    # Self-referential relationships
    dam = relationship("Animal", remote_side="Animal.id", foreign_keys=[dam_id])
    sire = relationship("Animal", remote_side="Animal.id", foreign_keys=[sire_id])
