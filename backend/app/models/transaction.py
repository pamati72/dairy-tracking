"""Animal sales and purchases."""
from datetime import datetime, date
import enum

from sqlalchemy import Date, DateTime, ForeignKey, String, Enum as SqlEnum, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class TransactionDirection(str, enum.Enum):
    PURCHASE = "purchase"  # we bought
    SALE = "sale"          # we sold


class AnimalTransaction(Base):
    __tablename__ = "animal_transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id"), nullable=False)
    direction: Mapped[TransactionDirection] = mapped_column(
        SqlEnum(TransactionDirection, name="txn_direction", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    counterparty: Mapped[str] = mapped_column(String(255), nullable=False)
    price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False
    )
