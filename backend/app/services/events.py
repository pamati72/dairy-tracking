"""Event log helper.

Single entry point so every state change in the AP workflow ends up in
`event_log`. The event log is surfaced to users on the Event Log page —
this is the audit trail they review before cutting checks (per the v1 spec).

Note: this doesn't commit. The caller is in a transaction; the event row
goes in or out with the rest of the changes. That's the right semantics —
if the parent operation fails, the event shouldn't be recorded either.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.document import EventLog


def record_event(
    db: Session,
    *,
    event_type: str,
    entity_type: str,
    entity_id: int,
    actor_user_id: int | None,
    payload: dict[str, Any] | None = None,
) -> EventLog:
    ev = EventLog(
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        payload=payload or {},
    )
    db.add(ev)
    return ev
