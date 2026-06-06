"""Import job Pydantic schemas."""
from datetime import datetime
from pydantic import BaseModel, ConfigDict

from app.models.import_job import ImportJobStatus, ImportJobType


class ImportJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_type: ImportJobType
    status: ImportJobStatus
    filename: str
    content_type: str
    total_rows: int | None
    rows_created: int
    rows_updated: int
    rows_failed: int
    result: dict | None
    error_message: str | None
    created_by_id: int | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ImportPreviewResponse(BaseModel):
    """Synchronous preview result, no DB writes performed."""
    columns_detected: list[str]
    columns_unknown: list[str]
    total_rows: int
    valid_rows: int
    rows_with_errors: int
    file_error: str | None
    outcomes: list[dict]


class ImportSyncResponse(BaseModel):
    """Synchronous commit response."""
    total_rows: int
    rows_created: int
    rows_updated: int
    rows_failed: int
    columns_detected: list[str]
    outcomes: list[dict]
