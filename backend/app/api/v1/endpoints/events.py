"""Event log — user-visible audit trail for the AP workflow."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.db.session import get_db
from app.models.document import EventLog
from app.models.user import User
from app.schemas.document import EventLogOut

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=list[EventLogOut])
def list_events(
    event_type: str | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = (
        select(EventLog, User.email)
        .outerjoin(User, EventLog.actor_user_id == User.id)
        .order_by(EventLog.occurred_at.desc())
        .limit(limit)
    )
    if event_type:
        stmt = stmt.where(EventLog.event_type == event_type)
    if entity_type:
        stmt = stmt.where(EventLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(EventLog.entity_id == entity_id)
    rows = db.execute(stmt).all()
    return [
        EventLogOut(
            id=ev.id,
            event_type=ev.event_type,
            entity_type=ev.entity_type,
            entity_id=ev.entity_id,
            actor_user_id=ev.actor_user_id,
            actor_email=email,
            payload=ev.payload,
            occurred_at=ev.occurred_at,
        )
        for ev, email in rows
    ]
