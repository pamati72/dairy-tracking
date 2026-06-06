"""Import job model: tracks async file-upload processing."""
from datetime import datetime
import enum

from sqlalchemy import String, DateTime, Enum as SqlEnum, Integer, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class ImportJobStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ImportJobType(str, enum.Enum):
    ANIMALS = "animals"
    # future: INVENTORY, MILKINGS, etc.


class ImportJob(Base):
    """A queued or completed file-import job."""
    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_type: Mapped[ImportJobType] = mapped_column(
        SqlEnum(ImportJobType, name="import_job_type", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    status: Mapped[ImportJobStatus] = mapped_column(
        SqlEnum(ImportJobStatus, name="import_job_status", values_callable=lambda x: [e.value for e in x]),
        default=ImportJobStatus.PENDING,
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    # File contents stored as bytes in DB for simplicity. In AWS we'd swap to S3 key.
    file_content_b64: Mapped[str] = mapped_column(String, nullable=False)
    content_type: Mapped[str] = mapped_column(String(80), nullable=False)

    total_rows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rows_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Per-row errors and any job-level summary, stored as JSON
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.utcnow(), nullable=False, index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
