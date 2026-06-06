"""Inventory: a catalog of items and a movements log (in/out)."""
from datetime import datetime, date
import enum

from sqlalchemy import (
    String, Date, DateTime, ForeignKey, Enum as SqlEnum, Numeric, Boolean
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class InventoryCategory(str, enum.Enum):
    FEED = "feed"
    SUPPLIES = "supplies"
    MEDICINE = "medicine"
    CHEMICALS = "chemicals"
    OTHER = "other"


class MovementDirection(str, enum.Enum):
    IN = "in"     # delivery / purchase / received
    OUT = "out"   # consumed / sold / disposed


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    category: Mapped[InventoryCategory] = mapped_column(
        SqlEnum(InventoryCategory, name="inventory_category", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    unit: Mapped[str] = mapped_column(String(32), nullable=False)  # kg, L, bag, dose, etc.
    reorder_threshold: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.utcnow(),
        onupdate=lambda: datetime.utcnow(),
        nullable=False,
    )

    movements: Mapped[list["InventoryMovement"]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), nullable=False, index=True)
    direction: Mapped[MovementDirection] = mapped_column(
        SqlEnum(MovementDirection, name="movement_direction", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    quantity: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    unit_cost: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    movement_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    source_or_destination: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(255), nullable=True)  # PO #, receipt #, etc.
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )

    item: Mapped["InventoryItem"] = relationship(back_populates="movements")
