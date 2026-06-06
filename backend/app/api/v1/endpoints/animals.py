"""Animal CRUD endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_write_access
from app.db.session import get_db
from app.models.animal import Animal, AnimalStatus
from app.models.animal_history import AnimalHistory, ChangeSource
from app.models.animal_history_listener import change_context
from app.models.user import User
from app.schemas.animal import AnimalCreate, AnimalOut, AnimalUpdate

router = APIRouter(prefix="/animals", tags=["animals"])


@router.get("", response_model=list[AnimalOut])
def list_animals(
    status_filter: AnimalStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, description="match tag_number or name"),
    limit: int = Query(default=100, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = select(Animal).order_by(Animal.tag_number)
    if status_filter:
        stmt = stmt.where(Animal.status == status_filter)
    if search:
        like = f"%{search}%"
        stmt = stmt.where((Animal.tag_number.ilike(like)) | (Animal.name.ilike(like)))
    stmt = stmt.offset(offset).limit(limit)
    return db.scalars(stmt).all()


@router.get("/count", response_model=dict)
def count_by_status(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rows = db.execute(
        select(Animal.status, func.count(Animal.id)).group_by(Animal.status)
    ).all()
    return {row[0].value: row[1] for row in rows}


@router.get("/{animal_id}", response_model=AnimalOut)
def get_animal(
    animal_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    animal = db.get(Animal, animal_id)
    if not animal:
        raise HTTPException(status_code=404, detail="Animal not found")
    return animal


@router.post("", response_model=AnimalOut, status_code=status.HTTP_201_CREATED)
def create_animal(
    payload: AnimalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    animal = Animal(
        **payload.model_dump(),
        created_by_id=user.id,
        updated_by_id=user.id,
    )
    db.add(animal)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Could not create animal: {e.orig}")
    db.refresh(animal)
    return animal


@router.patch("/{animal_id}", response_model=AnimalOut)
def update_animal(
    animal_id: int,
    payload: AnimalUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    animal = db.get(Animal, animal_id)
    if not animal:
        raise HTTPException(status_code=404, detail="Animal not found")
    with change_context(ChangeSource.MANUAL, user_id=user.id):
        for k, v in payload.model_dump(exclude_unset=True).items():
            setattr(animal, k, v)
        animal.updated_by_id = user.id
        db.commit()
    db.refresh(animal)
    return animal


@router.get("/{animal_id}/history")
def get_animal_history(
    animal_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Return the full version history for an animal, plus its current state."""
    animal = db.get(Animal, animal_id)
    if not animal:
        raise HTTPException(status_code=404, detail="Animal not found")
    history = db.scalars(
        select(AnimalHistory)
        .where(AnimalHistory.animal_id == animal_id)
        .order_by(AnimalHistory.version.desc())
    ).all()

    import json as _json
    return {
        "animal_id": animal_id,
        "current": {
            "tag_number": animal.tag_number,
            "name": animal.name,
            "sex": animal.sex.value,
            "breed": animal.breed,
            "date_of_birth": animal.date_of_birth.isoformat() if animal.date_of_birth else None,
            "status": animal.status.value,
            "dam_id": animal.dam_id,
            "sire_id": animal.sire_id,
            "acquired_on": animal.acquired_on.isoformat() if animal.acquired_on else None,
            "acquired_price": float(animal.acquired_price) if animal.acquired_price else None,
            "acquired_from": animal.acquired_from,
            "notes": animal.notes,
            "updated_at": animal.updated_at.isoformat(),
            "updated_by_id": animal.updated_by_id,
        },
        "versions": [
            {
                "version": h.version,
                "tag_number": h.tag_number,
                "name": h.name,
                "sex": h.sex.value,
                "breed": h.breed,
                "date_of_birth": h.date_of_birth.isoformat() if h.date_of_birth else None,
                "status": h.status.value,
                "dam_id": h.dam_id,
                "sire_id": h.sire_id,
                "acquired_on": h.acquired_on.isoformat() if h.acquired_on else None,
                "acquired_price": float(h.acquired_price) if h.acquired_price else None,
                "acquired_from": h.acquired_from,
                "notes": h.notes,
                "valid_from": h.valid_from.isoformat(),
                "valid_to": h.valid_to.isoformat(),
                "change_source": h.change_source.value,
                "changed_by_id": h.changed_by_id,
                "changed_fields": _json.loads(h.changed_fields) if h.changed_fields else [],
            }
            for h in history
        ],
    }
