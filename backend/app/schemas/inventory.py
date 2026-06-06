"""Inventory item and movement schemas."""
from datetime import date, datetime
from pydantic import BaseModel, Field, ConfigDict

from app.models.inventory import InventoryCategory, MovementDirection


# --- Items ---

class InventoryItemBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: InventoryCategory
    unit: str = Field(min_length=1, max_length=32)
    reorder_threshold: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=1000)


class InventoryItemCreate(InventoryItemBase):
    pass


class InventoryItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: InventoryCategory | None = None
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    reorder_threshold: float | None = Field(default=None, ge=0)
    is_active: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)


class InventoryItemOut(InventoryItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class InventoryItemWithStock(InventoryItemOut):
    """Item with current calculated stock level."""
    current_stock: float


# --- Movements ---

class MovementCreate(BaseModel):
    item_id: int
    direction: MovementDirection
    quantity: float = Field(gt=0)
    unit_cost: float | None = Field(default=None, ge=0)
    movement_date: date
    source_or_destination: str | None = Field(default=None, max_length=255)
    reference: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=1000)


class MovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    direction: MovementDirection
    quantity: float
    unit_cost: float | None
    movement_date: date
    source_or_destination: str | None
    reference: str | None
    notes: str | None
    created_at: datetime
