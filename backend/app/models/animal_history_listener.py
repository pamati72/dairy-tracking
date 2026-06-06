"""SQLAlchemy event listener that snapshots an Animal's prior state on every update.

Uses a thread-local "change context" so the application layer can tell us *why*
this update is happening (manual / import / birth / death / sale) without
threading that argument through every function. If not set, defaults to MANUAL.

Implemented as a session-level before_flush listener (rather than per-mapper
before_update) so we can safely call session.add() to insert the history row.
"""
from __future__ import annotations
import json
import threading
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session, SessionTransaction

from app.db.session import SessionLocal
from app.models.animal import Animal
from app.models.animal_history import AnimalHistory, ChangeSource

# Fields that are part of the snapshot
SNAPSHOTTED_FIELDS = (
    "tag_number", "name", "sex", "breed", "date_of_birth", "status",
    "dam_id", "sire_id", "acquired_on", "acquired_price", "acquired_from", "notes",
)


# ----- Change-source thread-local context -----

class _ChangeContext(threading.local):
    source: ChangeSource = ChangeSource.MANUAL
    user_id: int | None = None


_ctx = _ChangeContext()


class change_context:
    """Context manager: set the change source for everything inside this block.

    Usage in endpoints:
        with change_context(ChangeSource.IMPORT, user_id=user.id):
            ... db.commit() ...
    """

    def __init__(self, source: ChangeSource, user_id: int | None = None):
        self.source = source
        self.user_id = user_id
        self._prev_source: ChangeSource | None = None
        self._prev_user_id: int | None = None

    def __enter__(self):
        self._prev_source = _ctx.source
        self._prev_user_id = _ctx.user_id
        _ctx.source = self.source
        _ctx.user_id = self.user_id
        return self

    def __exit__(self, exc_type, exc, tb):
        _ctx.source = self._prev_source or ChangeSource.MANUAL
        _ctx.user_id = self._prev_user_id


# ----- Helpers -----

def _next_version(session: Session, animal_id: int) -> int:
    """Compute the next history version number for an animal."""
    from sqlalchemy import func
    max_v = session.scalar(
        select(func.max(AnimalHistory.version)).where(AnimalHistory.animal_id == animal_id)
    )
    return (max_v or 0) + 1


def _previous_valid_to(session: Session, animal_id: int, version: int) -> datetime:
    """The new history row's valid_from is the previous row's valid_to."""
    prev = session.scalar(
        select(AnimalHistory)
        .where(AnimalHistory.animal_id == animal_id, AnimalHistory.version == version - 1)
    )
    return prev.valid_to if prev else datetime.now(timezone.utc)


def _build_history_row(session: Session, animal: Animal) -> AnimalHistory | None:
    """Build a history row capturing the animal's state BEFORE this update,
    or return None if no real fields changed."""
    state = inspect(animal)
    changed_fields: list[str] = []
    snapshot: dict[str, Any] = {}

    for field in SNAPSHOTTED_FIELDS:
        h = state.attrs[field].load_history()
        if h.has_changes() and h.deleted:
            snapshot[field] = h.deleted[0]
            changed_fields.append(field)
        else:
            snapshot[field] = getattr(animal, field)

    if not changed_fields:
        return None

    now = datetime.now(timezone.utc)
    version = _next_version(session, animal.id)

    return AnimalHistory(
        animal_id=animal.id,
        version=version,
        **snapshot,
        valid_from=(
            animal.created_at if version == 1
            else _previous_valid_to(session, animal.id, version)
        ),
        valid_to=now,
        change_source=_ctx.source,
        changed_by_id=_ctx.user_id or animal.updated_by_id,
        changed_fields=json.dumps(changed_fields),
    )


# ----- Listener: before_flush is safe for session.add() -----

def _on_before_flush(session: Session, flush_context, instances):  # noqa: ARG001
    """Inspect dirty Animal objects and add corresponding history rows."""
    new_history_rows: list[AnimalHistory] = []
    for obj in session.dirty:
        if not isinstance(obj, Animal):
            continue
        # Skip transient/detached
        if not session.is_modified(obj, include_collections=False):
            continue
        hist = _build_history_row(session, obj)
        if hist is not None:
            new_history_rows.append(hist)
    for h in new_history_rows:
        session.add(h)


def register_listeners() -> None:
    """Attach the event listeners. Called once on app startup."""
    # Attach to the SessionLocal factory; this covers all sessions made by the app.
    event.listen(SessionLocal, "before_flush", _on_before_flush)
