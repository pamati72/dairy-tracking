"""Animal sale/purchase transactions."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_write_access
from app.db.session import get_db
from app.models.animal import Animal, AnimalStatus
from app.models.animal_history import ChangeSource
from app.models.animal_history_listener import change_context
from app.models.transaction import AnimalTransaction, TransactionDirection
from app.models.user import User
from app.schemas.transaction import TransactionCreate, TransactionOut

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=list[TransactionOut])
def list_transactions(
    direction: TransactionDirection | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_write_access),
):
    stmt = select(AnimalTransaction).order_by(AnimalTransaction.transaction_date.desc())
    if direction:
        stmt = stmt.where(AnimalTransaction.direction == direction)
    return db.scalars(stmt).all()


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    animal = db.get(Animal, payload.animal_id)
    if not animal:
        raise HTTPException(status_code=404, detail="Animal not found")

    source = (
        ChangeSource.SALE if payload.direction == TransactionDirection.SALE
        else ChangeSource.PURCHASE
    )

    with change_context(source, user_id=user.id):
        # On sale, mark animal SOLD; on purchase, set acquired info if not already set
        if payload.direction == TransactionDirection.SALE:
            if animal.status in {AnimalStatus.DEAD, AnimalStatus.CULLED, AnimalStatus.SOLD}:
                raise HTTPException(
                    status_code=409,
                    detail=f"Animal is already {animal.status.value}",
                )
            animal.status = AnimalStatus.SOLD
        else:  # PURCHASE
            if animal.acquired_on is None:
                animal.acquired_on = payload.transaction_date
                animal.acquired_price = payload.price
                animal.acquired_from = payload.counterparty

        animal.updated_by_id = user.id

        txn = AnimalTransaction(
            animal_id=animal.id,
            direction=payload.direction,
            transaction_date=payload.transaction_date,
            counterparty=payload.counterparty,
            price=payload.price,
            notes=payload.notes,
            created_by_id=user.id,
        )
        db.add(txn)
        db.commit()
    db.refresh(txn)
    return txn
