"""Background worker that processes pending ImportJob rows.

This is a simple in-process thread that polls the import_jobs table for
PENDING rows, marks them RUNNING, processes them, and marks the result.

It's designed to be replaced cleanly when moving to AWS — the same job table
becomes the queue, and an SQS+Lambda worker takes over while keeping the
exact same status semantics.
"""
import base64
import logging
import threading
import time
from datetime import datetime

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.import_job import ImportJob, ImportJobStatus, ImportJobType
from app.services.animal_import import (
    commit_animals, detect_extension, parse_and_validate, result_to_dict,
)

log = logging.getLogger(__name__)

_worker_thread: threading.Thread | None = None
_stop_event = threading.Event()
POLL_INTERVAL_SECONDS = 3.0


def _process_job(job_id: int) -> None:
    """Process a single ImportJob in its own DB session."""
    with SessionLocal() as db:
        job = db.get(ImportJob, job_id)
        if job is None or job.status != ImportJobStatus.PENDING:
            return
        job.status = ImportJobStatus.RUNNING
        job.started_at = datetime.utcnow()
        db.commit()

        try:
            content = base64.b64decode(job.file_content_b64)
            ext = detect_extension(job.filename, job.content_type)

            if job.job_type == ImportJobType.ANIMALS:
                cleaned, outcomes, recognized, unknown, file_error = parse_and_validate(content, ext)
                if file_error:
                    job.status = ImportJobStatus.FAILED
                    job.error_message = file_error
                    job.finished_at = datetime.utcnow()
                    db.commit()
                    return

                result = commit_animals(db, cleaned, outcomes, user_id=job.created_by_id)
                result.columns_detected = recognized
                job.total_rows = result.total_rows
                job.rows_created = result.rows_created
                job.rows_updated = result.rows_updated
                job.rows_failed = result.rows_failed
                job.result = result_to_dict(result)
                job.status = ImportJobStatus.COMPLETED
                job.finished_at = datetime.utcnow()
                db.commit()
            else:
                job.status = ImportJobStatus.FAILED
                job.error_message = f"Unsupported job type: {job.job_type}"
                job.finished_at = datetime.utcnow()
                db.commit()
        except Exception as e:
            log.exception("Job %s failed", job_id)
            db.rollback()
            job = db.get(ImportJob, job_id)
            if job:
                job.status = ImportJobStatus.FAILED
                job.error_message = str(e)[:2000]
                job.finished_at = datetime.utcnow()
                db.commit()


def _claim_one_pending() -> int | None:
    """Find one PENDING job. Return its id, or None if none waiting."""
    with SessionLocal() as db:
        job = db.scalar(
            select(ImportJob)
            .where(ImportJob.status == ImportJobStatus.PENDING)
            .order_by(ImportJob.created_at)
            .limit(1)
        )
        return job.id if job else None


def _worker_loop() -> None:
    log.info("Import worker started")
    while not _stop_event.is_set():
        try:
            job_id = _claim_one_pending()
            if job_id is not None:
                _process_job(job_id)
                # Loop back immediately in case more jobs are queued
                continue
        except Exception:
            log.exception("Worker loop error")
        # Wait, but break out early if stop is signalled
        _stop_event.wait(POLL_INTERVAL_SECONDS)
    log.info("Import worker stopped")


def start_worker() -> None:
    global _worker_thread
    if _worker_thread and _worker_thread.is_alive():
        return
    _stop_event.clear()
    _worker_thread = threading.Thread(target=_worker_loop, name="import-worker", daemon=True)
    _worker_thread.start()


def stop_worker() -> None:
    _stop_event.set()
