"""Inventory items and movements."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, case
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_write_access
from app.db.session import get_db
from app.models.inventory import (
    InventoryItem, InventoryMovement, InventoryCategory, MovementDirection,
)
from app.models.user import User
from app.schemas.inventory import (
    InventoryItemCreate, InventoryItemOut, InventoryItemUpdate, InventoryItemWithStock,
    MovementCreate, MovementOut,
)

router = APIRouter(prefix="/inventory", tags=["inventory"])


# ---------- Items ----------

@router.get("/items", response_model=list[InventoryItemWithStock])
def list_items(
    category: InventoryCategory | None = None,
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    # Compute current stock per item: sum(IN qty) - sum(OUT qty)
    signed_qty = case(
        (InventoryMovement.direction == MovementDirection.IN, InventoryMovement.quantity),
        else_=-InventoryMovement.quantity,
    )
    stock_subq = (
        select(
            InventoryMovement.item_id.label("item_id"),
            func.coalesce(func.sum(signed_qty), 0).label("stock"),
        )
        .group_by(InventoryMovement.item_id)
        .subquery()
    )
    stmt = (
        select(InventoryItem, func.coalesce(stock_subq.c.stock, 0))
        .outerjoin(stock_subq, stock_subq.c.item_id == InventoryItem.id)
        .order_by(InventoryItem.name)
    )
    if category:
        stmt = stmt.where(InventoryItem.category == category)
    if not include_inactive:
        stmt = stmt.where(InventoryItem.is_active.is_(True))

    rows = db.execute(stmt).all()
    out: list[InventoryItemWithStock] = []
    for item, stock in rows:
        data = InventoryItemOut.model_validate(item).model_dump()
        out.append(InventoryItemWithStock(**data, current_stock=float(stock)))
    return out


@router.post("/items", response_model=InventoryItemOut, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: InventoryItemCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_write_access),
):
    item = InventoryItem(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/items/{item_id}", response_model=InventoryItemOut)
def update_item(
    item_id: int,
    payload: InventoryItemUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_write_access),
):
    item = db.get(InventoryItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return item


# ---------- Movements ----------

@router.get("/movements", response_model=list[MovementOut])
def list_movements(
    item_id: int | None = None,
    direction: MovementDirection | None = None,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = select(InventoryMovement).order_by(InventoryMovement.movement_date.desc())
    if item_id:
        stmt = stmt.where(InventoryMovement.item_id == item_id)
    if direction:
        stmt = stmt.where(InventoryMovement.direction == direction)
    return db.scalars(stmt.limit(limit)).all()


@router.post("/movements", response_model=MovementOut, status_code=status.HTTP_201_CREATED)
def create_movement(
    payload: MovementCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    if db.get(InventoryItem, payload.item_id) is None:
        raise HTTPException(status_code=400, detail="Item not found")
    movement = InventoryMovement(**payload.model_dump(), created_by_id=user.id)
    db.add(movement)
    db.commit()
    db.refresh(movement)
    return movement
