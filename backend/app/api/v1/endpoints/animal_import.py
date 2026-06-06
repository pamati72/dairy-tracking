"""Animal import endpoints: template, preview, sync commit, async enqueue, and job status."""
import base64
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_write_access
from app.db.session import get_db
from app.models.import_job import ImportJob, ImportJobStatus, ImportJobType
from app.models.user import User
from app.schemas.import_job import (
    ImportJobOut, ImportPreviewResponse, ImportSyncResponse,
)
from app.services.animal_import import (
    commit_animals, detect_extension, parse_and_validate, result_to_dict,
)

router = APIRouter(prefix="/animals/import", tags=["animal-import"])

# Threshold: files at or below this row count are processed synchronously.
SYNC_ROW_LIMIT = 500
# Hard limit on uploaded file size (5 MB) to protect the server
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


CSV_TEMPLATE = (
    "tag_number,name,sex,breed,date_of_birth,status,acquired_on,acquired_price,acquired_from,notes\n"
    "A100,Bessie,female,Holstein,2022-03-15,lactating,,,,Top producer\n"
    "A101,,male,Jersey,2023-06-01,active,2023-08-12,1200.00,Smith Farm,Purchased at auction\n"
    "A102,Daisy,female,Holstein,2021-11-30,dry,,,,\n"
)


@router.get("/template")
def download_template(_: User = Depends(get_current_user)):
    """Download a CSV template showing required columns and example rows."""
    return StreamingResponse(
        io.BytesIO(CSV_TEMPLATE.encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="animals_template.csv"'},
    )


async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large; max {MAX_UPLOAD_BYTES // (1024*1024)} MB",
        )
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    return content


@router.post("/preview", response_model=ImportPreviewResponse)
async def preview_import(
    file: UploadFile = File(...),
    _: User = Depends(require_write_access),
):
    """Parse and validate without writing anything. Returns per-row outcomes."""
    content = await _read_upload(file)
    ext = detect_extension(file.filename or "", file.content_type)
    cleaned, outcomes, recognized, unknown, file_error = parse_and_validate(content, ext)

    return ImportPreviewResponse(
        columns_detected=recognized,
        columns_unknown=unknown,
        total_rows=len(outcomes),
        valid_rows=sum(1 for c in cleaned if c is not None),
        rows_with_errors=sum(1 for o in outcomes if o.action == "error"),
        file_error=file_error,
        outcomes=[
            {
                "row_number": o.row_number,
                "tag_number": o.tag_number,
                "action": o.action,
                "errors": o.errors,
            }
            for o in outcomes
        ],
    )


@router.post("/commit", response_model=ImportSyncResponse | ImportJobOut)
async def commit_import(
    file: UploadFile = File(...),
    force_async: bool = Form(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    """Commit the import.

    If the file has more than SYNC_ROW_LIMIT data rows (or force_async=true),
    the file is queued as an ImportJob and a job summary is returned.
    Otherwise the import is processed synchronously and the result is returned.
    """
    content = await _read_upload(file)
    ext = detect_extension(file.filename or "", file.content_type)

    # Peek at row count to decide sync vs async (without committing anything)
    cleaned, outcomes, recognized, unknown, file_error = parse_and_validate(content, ext)
    if file_error:
        raise HTTPException(status_code=400, detail=file_error)

    if force_async or len(outcomes) > SYNC_ROW_LIMIT:
        # Enqueue
        job = ImportJob(
            job_type=ImportJobType.ANIMALS,
            status=ImportJobStatus.PENDING,
            filename=file.filename or "upload",
            file_content_b64=base64.b64encode(content).decode("ascii"),
            content_type=file.content_type or "",
            created_by_id=user.id,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return ImportJobOut.model_validate(job)

    # Sync path: commit and return result
    result = commit_animals(db, cleaned, outcomes, user_id=user.id)
    result.columns_detected = recognized
    return ImportSyncResponse(
        total_rows=result.total_rows,
        rows_created=result.rows_created,
        rows_updated=result.rows_updated,
        rows_failed=result.rows_failed,
        columns_detected=result.columns_detected,
        outcomes=[
            {
                "row_number": o.row_number,
                "tag_number": o.tag_number,
                "action": o.action,
                "errors": o.errors,
            }
            for o in result.outcomes
        ],
    )


@router.get("/jobs", response_model=list[ImportJobOut])
def list_jobs(
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.scalars(
        select(ImportJob).order_by(ImportJob.created_at.desc()).limit(limit)
    ).all()


@router.get("/jobs/{job_id}", response_model=ImportJobOut)
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    job = db.get(ImportJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
