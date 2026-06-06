"""Birth recording — creates calf animal record and birth event atomically."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import require_write_access
from app.db.session import get_db
from app.models.animal import Animal, AnimalStatus
from app.models.birth import Birth
from app.models.user import User
from app.schemas.birth import BirthCreate, BirthOut

router = APIRouter(prefix="/births", tags=["births"])


@router.get("", response_model=list[BirthOut])
def list_births(
    db: Session = Depends(get_db),
    _: User = Depends(require_write_access),
):
    return db.scalars(select(Birth).order_by(Birth.birth_date.desc())).all()


@router.post("", response_model=BirthOut, status_code=status.HTTP_201_CREATED)
def record_birth(
    payload: BirthCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    dam = db.get(Animal, payload.dam_id)
    if not dam:
        raise HTTPException(status_code=400, detail="Dam not found")

    if payload.sire_id is not None and db.get(Animal, payload.sire_id) is None:
        raise HTTPException(status_code=400, detail="Sire not found")

    # Create calf as a new animal
    calf = Animal(
        tag_number=payload.calf_tag_number,
        name=payload.calf_name,
        sex=payload.calf_sex,
        breed=payload.calf_breed or dam.breed,
        date_of_birth=payload.birth_date,
        status=AnimalStatus.ACTIVE if payload.alive_at_birth else AnimalStatus.DEAD,
        dam_id=dam.id,
        sire_id=payload.sire_id,
        created_by_id=user.id,
        updated_by_id=user.id,
    )
    db.add(calf)
    try:
        db.flush()  # we need calf.id before creating Birth
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Calf tag conflict: {e.orig}")

    birth = Birth(
        calf_id=calf.id,
        dam_id=dam.id,
        sire_id=payload.sire_id,
        birth_date=payload.birth_date,
        alive_at_birth=payload.alive_at_birth,
        notes=payload.notes,
        created_by_id=user.id,
    )
    db.add(birth)
    db.commit()
    db.refresh(birth)
    return birth
