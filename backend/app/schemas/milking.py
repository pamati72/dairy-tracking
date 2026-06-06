"""Milking schemas."""
from datetime import date, datetime
from pydantic import BaseModel, Field, ConfigDict

from app.models.milking import Shift


class MilkingCreate(BaseModel):
    animal_id: int | None = None  # null for bulk/whole-herd entry
    milking_date: date
    shift: Shift
    volume_liters: float = Field(ge=0)
    fat_pct: float | None = Field(default=None, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=500)


class MilkingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    animal_id: int | None
    milking_date: date
    shift: Shift
    volume_liters: float
    fat_pct: float | None
    notes: str | None
    created_at: datetime


class DailyMilkSummary(BaseModel):
    """Aggregated milk for a single day across shifts."""
    milking_date: date
    morning_liters: float
    midday_liters: float
    evening_liters: float
    total_liters: float
