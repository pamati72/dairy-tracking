"""Animal Pydantic schemas."""
from datetime import date, datetime
from pydantic import BaseModel, Field, ConfigDict

from app.models.animal import AnimalSex, AnimalStatus


class AnimalBase(BaseModel):
    tag_number: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=120)
    sex: AnimalSex
    breed: str | None = Field(default=None, max_length=80)
    date_of_birth: date | None = None
    status: AnimalStatus = AnimalStatus.ACTIVE
    dam_id: int | None = None
    sire_id: int | None = None
    notes: str | None = Field(default=None, max_length=2000)


class AnimalCreate(AnimalBase):
    # For animals brought in (not born here)
    acquired_on: date | None = None
    acquired_price: float | None = Field(default=None, ge=0)
    acquired_from: str | None = Field(default=None, max_length=255)


class AnimalUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    breed: str | None = Field(default=None, max_length=80)
    date_of_birth: date | None = None
    status: AnimalStatus | None = None
    dam_id: int | None = None
    sire_id: int | None = None
    notes: str | None = Field(default=None, max_length=2000)


class AnimalOut(AnimalBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    acquired_on: date | None
    acquired_price: float | None
    acquired_from: str | None
    created_at: datetime
    updated_at: datetime
