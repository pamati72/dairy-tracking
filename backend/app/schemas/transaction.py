"""Animal transaction (sale/purchase) schemas."""
from datetime import date, datetime
from pydantic import BaseModel, Field, ConfigDict

from app.models.transaction import TransactionDirection


class TransactionCreate(BaseModel):
    animal_id: int
    direction: TransactionDirection
    transaction_date: date
    counterparty: str = Field(min_length=1, max_length=255)
    price: float = Field(ge=0)
    notes: str | None = Field(default=None, max_length=1000)


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    animal_id: int
    direction: TransactionDirection
    transaction_date: date
    counterparty: str
    price: float
    notes: str | None
    created_at: datetime
