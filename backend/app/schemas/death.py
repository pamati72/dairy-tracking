"""Death schemas."""
from datetime import date, datetime
from pydantic import BaseModel, Field, ConfigDict

from app.models.death import DeathDisposition


class DeathCreate(BaseModel):
    animal_id: int
    death_date: date
    disposition: DeathDisposition = DeathDisposition.NATURAL
    cause: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=1000)


class DeathOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    animal_id: int
    death_date: date
    disposition: DeathDisposition
    cause: str | None
    notes: str | None
    created_at: datetime
