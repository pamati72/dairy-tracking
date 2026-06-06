"""Milking endpoints, including a daily-shift rollup."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_write_access
from app.db.session import get_db
from app.models.animal import Animal
from app.models.milking import Milking, Shift
from app.models.user import User
from app.schemas.milking import DailyMilkSummary, MilkingCreate, MilkingOut

router = APIRouter(prefix="/milkings", tags=["milkings"])


@router.get("", response_model=list[MilkingOut])
def list_milkings(
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    animal_id: int | None = None,
    shift: Shift | None = None,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = select(Milking).order_by(Milking.milking_date.desc(), Milking.shift)
    if from_date:
        stmt = stmt.where(Milking.milking_date >= from_date)
    if to_date:
        stmt = stmt.where(Milking.milking_date <= to_date)
    if animal_id:
        stmt = stmt.where(Milking.animal_id == animal_id)
    if shift:
        stmt = stmt.where(Milking.shift == shift)
    return db.scalars(stmt.limit(limit)).all()


@router.post("", response_model=MilkingOut, status_code=status.HTTP_201_CREATED)
def create_milking(
    payload: MilkingCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    if payload.animal_id is not None and db.get(Animal, payload.animal_id) is None:
        raise HTTPException(status_code=400, detail="Animal not found")
    milking = Milking(**payload.model_dump(), created_by_id=user.id)
    db.add(milking)
    db.commit()
    db.refresh(milking)
    return milking


@router.get("/summary/daily", response_model=list[DailyMilkSummary])
def daily_summary(
    days: int = Query(default=14, ge=1, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Return per-day totals by shift for the last N days."""
    cutoff = date.today() - timedelta(days=days - 1)
    rows = db.execute(
        select(
            Milking.milking_date,
            Milking.shift,
            func.coalesce(func.sum(Milking.volume_liters), 0),
        )
        .where(Milking.milking_date >= cutoff)
        .group_by(Milking.milking_date, Milking.shift)
    ).all()

    # bucket by date
    by_date: dict[date, dict[Shift, float]] = {}
    for d, s, total in rows:
        by_date.setdefault(d, {})[s] = float(total)

    result: list[DailyMilkSummary] = []
    for offset in range(days):
        d = cutoff + timedelta(days=offset)
        bucket = by_date.get(d, {})
        m = bucket.get(Shift.MORNING, 0.0)
        mid = bucket.get(Shift.MIDDAY, 0.0)
        e = bucket.get(Shift.EVENING, 0.0)
        result.append(
            DailyMilkSummary(
                milking_date=d,
                morning_liters=m,
                midday_liters=mid,
                evening_liters=e,
                total_liters=m + mid + e,
            )
        )
    return result
