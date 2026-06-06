"""Death recording — marks animal and creates a death row."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_write_access
from app.db.session import get_db
from app.models.animal import Animal, AnimalStatus
from app.models.animal_history import ChangeSource
from app.models.animal_history_listener import change_context
from app.models.death import Death, DeathDisposition
from app.models.user import User
from app.schemas.death import DeathCreate, DeathOut

router = APIRouter(prefix="/deaths", tags=["deaths"])


@router.get("", response_model=list[DeathOut])
def list_deaths(
    db: Session = Depends(get_db),
    _: User = Depends(require_write_access),
):
    return db.scalars(select(Death).order_by(Death.death_date.desc())).all()


@router.post("", response_model=DeathOut, status_code=status.HTTP_201_CREATED)
def record_death(
    payload: DeathCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    animal = db.get(Animal, payload.animal_id)
    if not animal:
        raise HTTPException(status_code=404, detail="Animal not found")
    if animal.status in {AnimalStatus.DEAD, AnimalStatus.CULLED, AnimalStatus.SOLD}:
        raise HTTPException(
            status_code=409,
            detail=f"Animal is already {animal.status.value}",
        )

    death = Death(
        animal_id=animal.id,
        death_date=payload.death_date,
        disposition=payload.disposition,
        cause=payload.cause,
        notes=payload.notes,
        created_by_id=user.id,
    )
    with change_context(ChangeSource.DEATH, user_id=user.id):
        animal.status = (
            AnimalStatus.CULLED if payload.disposition == DeathDisposition.CULLED
            else AnimalStatus.DEAD
        )
        animal.updated_by_id = user.id
        db.add(death)
        db.commit()
    db.refresh(death)
    return death
