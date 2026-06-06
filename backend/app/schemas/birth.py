"""Birth schemas. Creating a birth also creates the calf record."""
from datetime import date, datetime
from pydantic import BaseModel, Field, ConfigDict

from app.models.animal import AnimalSex


class BirthCreate(BaseModel):
    """Record a birth. Backend will create the calf animal record automatically."""
    dam_id: int
    sire_id: int | None = None
    birth_date: date
    alive_at_birth: bool = True
    calf_tag_number: str = Field(min_length=1, max_length=64)
    calf_name: str | None = Field(default=None, max_length=120)
    calf_sex: AnimalSex
    calf_breed: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=1000)


class BirthOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    calf_id: int
    dam_id: int
    sire_id: int | None
    birth_date: date
    alive_at_birth: bool
    notes: str | None
    created_at: datetime
