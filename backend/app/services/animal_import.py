"""Animal bulk import service.

Handles CSV and Excel files. Parses with pandas, validates each row,
and upserts by tag_number (update existing if tag matches, else create).

Used in two modes:
  - Synchronous: small file → parse_and_validate → commit_animals returning result
  - Asynchronous: large file → enqueued as ImportJob → worker calls process_animal_import_file
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.animal import Animal, AnimalSex, AnimalStatus
from app.models.animal_history import ChangeSource
from app.models.animal_history_listener import change_context

# Excel / CSV column names we accept (case-insensitive, trimmed).
# Synonyms map to canonical field names.
COLUMN_SYNONYMS: dict[str, str] = {
    "tag_number": "tag_number",
    "tag": "tag_number",
    "tag #": "tag_number",
    "tag no": "tag_number",
    "ear tag": "tag_number",
    "name": "name",
    "animal name": "name",
    "sex": "sex",
    "gender": "sex",
    "breed": "breed",
    "date_of_birth": "date_of_birth",
    "dob": "date_of_birth",
    "birth date": "date_of_birth",
    "born": "date_of_birth",
    "status": "status",
    "acquired_on": "acquired_on",
    "acquired": "acquired_on",
    "purchase date": "acquired_on",
    "acquired_price": "acquired_price",
    "price": "acquired_price",
    "purchase price": "acquired_price",
    "acquired_from": "acquired_from",
    "from": "acquired_from",
    "seller": "acquired_from",
    "notes": "notes",
}

REQUIRED_COLUMNS = {"tag_number", "sex"}


# ----- Result types -----

@dataclass
class RowOutcome:
    row_number: int  # 1-based, matches the spreadsheet row
    tag_number: str | None
    action: str  # "create", "update", "skip", "error"
    message: str | None = None
    errors: list[str] = field(default_factory=list)


@dataclass
class ImportResult:
    total_rows: int
    valid_rows: int
    rows_created: int
    rows_updated: int
    rows_failed: int
    outcomes: list[RowOutcome]
    columns_detected: list[str]
    file_error: str | None = None


# ----- Public API -----

def detect_extension(filename: str, content_type: str | None) -> str:
    """Return 'csv' or 'xlsx', based on filename or content type."""
    lower = (filename or "").lower()
    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        return "xlsx"
    if lower.endswith(".csv"):
        return "csv"
    if content_type:
        if "sheet" in content_type or "excel" in content_type:
            return "xlsx"
        if "csv" in content_type or "text" in content_type:
            return "csv"
    # Default to CSV
    return "csv"


def parse_file(content: bytes, ext: str) -> pd.DataFrame:
    """Read CSV or Excel into a DataFrame. Raises ValueError on parse failure."""
    try:
        if ext == "xlsx":
            df = pd.read_excel(io.BytesIO(content), engine="openpyxl", dtype=object)
        else:
            # Try utf-8 first, fall back to latin-1
            try:
                df = pd.read_csv(io.BytesIO(content), dtype=object, encoding="utf-8")
            except UnicodeDecodeError:
                df = pd.read_csv(io.BytesIO(content), dtype=object, encoding="latin-1")
    except Exception as e:
        raise ValueError(f"Could not parse file: {e}")
    return df


def normalize_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Lowercase + strip column names, map synonyms to canonical names.

    Returns (normalized_df, recognized_canonical_columns, unknown_columns).
    """
    rename: dict[str, str] = {}
    unknown: list[str] = []
    recognized: list[str] = []
    for col in df.columns:
        key = str(col).strip().lower()
        canonical = COLUMN_SYNONYMS.get(key)
        if canonical:
            rename[col] = canonical
            if canonical not in recognized:
                recognized.append(canonical)
        else:
            unknown.append(str(col))
    df = df.rename(columns=rename)
    # Drop duplicate-named columns after rename, keep first
    df = df.loc[:, ~df.columns.duplicated()]
    return df, recognized, unknown


def _clean(v: Any) -> Any:
    """Strip strings; treat empty / nan as None."""
    if v is None:
        return None
    if isinstance(v, float) and pd.isna(v):
        return None
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    return v


def _parse_date(v: Any) -> date | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        # Try common formats
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%m-%d-%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                pass
        # Last resort: pandas
        try:
            ts = pd.to_datetime(s, errors="raise")
            return ts.date() if not pd.isna(ts) else None
        except Exception:
            raise ValueError(f"Could not parse date: {v!r}")
    raise ValueError(f"Unrecognized date value: {v!r}")


def _parse_float(v: Any) -> float | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace("$", "").replace(",", "")
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            raise ValueError(f"Could not parse number: {v!r}")
    raise ValueError(f"Unrecognized numeric value: {v!r}")


def _parse_sex(v: Any) -> AnimalSex:
    s = _clean(v)
    if s is None:
        raise ValueError("sex is required")
    s = str(s).lower()
    if s in {"f", "female", "cow", "heifer"}:
        return AnimalSex.FEMALE
    if s in {"m", "male", "bull", "steer", "calf-m"}:
        return AnimalSex.MALE
    raise ValueError(f"Unrecognized sex: {v!r} (expected male/female)")


def _parse_status(v: Any) -> AnimalStatus:
    s = _clean(v)
    if s is None:
        return AnimalStatus.ACTIVE
    s = str(s).lower()
    for st in AnimalStatus:
        if st.value == s:
            return st
    raise ValueError(f"Unrecognized status: {v!r} (expected one of {[s.value for s in AnimalStatus]})")


def validate_row(row: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Validate one row dict. Returns (cleaned_payload, errors)."""
    errors: list[str] = []
    cleaned: dict[str, Any] = {}

    # Required: tag_number
    tag = _clean(row.get("tag_number"))
    if not tag:
        errors.append("tag_number is required")
    else:
        cleaned["tag_number"] = str(tag)

    # Required: sex
    try:
        cleaned["sex"] = _parse_sex(row.get("sex"))
    except ValueError as e:
        errors.append(str(e))

    # Optional fields
    for field_name in ("name", "breed", "acquired_from", "notes"):
        cleaned[field_name] = _clean(row.get(field_name))

    for field_name in ("date_of_birth", "acquired_on"):
        try:
            cleaned[field_name] = _parse_date(row.get(field_name))
        except ValueError as e:
            errors.append(f"{field_name}: {e}")

    try:
        price = _parse_float(row.get("acquired_price"))
        if price is not None and price < 0:
            errors.append("acquired_price cannot be negative")
        cleaned["acquired_price"] = price
    except ValueError as e:
        errors.append(f"acquired_price: {e}")

    try:
        cleaned["status"] = _parse_status(row.get("status"))
    except ValueError as e:
        errors.append(str(e))

    if errors:
        return None, errors
    return cleaned, []


def parse_and_validate(
    content: bytes, ext: str
) -> tuple[list[dict[str, Any] | None], list[RowOutcome], list[str], list[str], str | None]:
    """Parse a file and validate every row.

    Returns:
        cleaned_rows — list of cleaned payload dicts (or None if row had errors)
        outcomes     — list of RowOutcome objects (one per row)
        recognized   — list of recognized canonical columns present
        unknown      — list of column headers we did not recognize
        file_error   — top-level error message, or None
    """
    try:
        df = parse_file(content, ext)
    except ValueError as e:
        return [], [], [], [], str(e)

    if df.empty:
        return [], [], [], [], "File contains no data rows"

    df, recognized, unknown = normalize_columns(df)

    missing = REQUIRED_COLUMNS - set(recognized)
    if missing:
        return [], [], recognized, unknown, (
            f"Missing required column(s): {', '.join(sorted(missing))}. "
            f"Required: {sorted(REQUIRED_COLUMNS)}"
        )

    cleaned_rows: list[dict[str, Any] | None] = []
    outcomes: list[RowOutcome] = []

    for idx, raw in enumerate(df.to_dict(orient="records")):
        row_number = idx + 2  # +2 because row 1 is the header in user's spreadsheet
        payload, errors = validate_row(raw)
        tag = _clean(raw.get("tag_number"))
        tag = str(tag) if tag else None
        if errors:
            cleaned_rows.append(None)
            outcomes.append(RowOutcome(
                row_number=row_number,
                tag_number=tag,
                action="error",
                errors=errors,
            ))
        else:
            cleaned_rows.append(payload)
            outcomes.append(RowOutcome(
                row_number=row_number,
                tag_number=tag,
                action="pending",  # decided at commit
            ))

    return cleaned_rows, outcomes, recognized, unknown, None


def commit_animals(
    db: Session,
    cleaned_rows: list[dict[str, Any] | None],
    outcomes: list[RowOutcome],
    user_id: int | None,
) -> ImportResult:
    """Upsert animals by tag_number. Mutates outcomes to reflect final actions.

    Rows where cleaned is None (had validation errors) are skipped.
    All updates are wrapped in change_context(IMPORT) so history snapshots
    are tagged as import-driven.
    """
    rows_created = 0
    rows_updated = 0
    rows_failed = sum(1 for o in outcomes if o.action == "error")

    # Pre-fetch all existing animals with the tags in this batch (one query)
    tags = [r["tag_number"] for r in cleaned_rows if r is not None]
    existing_by_tag: dict[str, Animal] = {}
    if tags:
        rows = db.scalars(select(Animal).where(Animal.tag_number.in_(tags))).all()
        existing_by_tag = {a.tag_number: a for a in rows}

    with change_context(ChangeSource.IMPORT, user_id=user_id):
        for cleaned, outcome in zip(cleaned_rows, outcomes):
            if cleaned is None:
                continue  # already marked error
            try:
                tag = cleaned["tag_number"]
                existing = existing_by_tag.get(tag)
                if existing:
                    # Merge: update non-None fields from import; preserve existing on None
                    for k, v in cleaned.items():
                        if k == "tag_number":
                            continue
                        if v is not None:
                            setattr(existing, k, v)
                    existing.updated_by_id = user_id
                    outcome.action = "update"
                    rows_updated += 1
                else:
                    animal = Animal(
                        **cleaned,
                        created_by_id=user_id,
                        updated_by_id=user_id,
                    )
                    db.add(animal)
                    outcome.action = "create"
                    rows_created += 1
            except Exception as e:
                db.rollback()
                outcome.action = "error"
                outcome.errors.append(f"DB error: {e}")
                rows_failed += 1

        db.commit()

    valid = sum(1 for c in cleaned_rows if c is not None)
    return ImportResult(
        total_rows=len(outcomes),
        valid_rows=valid,
        rows_created=rows_created,
        rows_updated=rows_updated,
        rows_failed=rows_failed,
        outcomes=outcomes,
        columns_detected=[],
    )


def result_to_dict(result: ImportResult) -> dict:
    """Convert ImportResult to a JSON-serializable dict."""
    return {
        "total_rows": result.total_rows,
        "valid_rows": result.valid_rows,
        "rows_created": result.rows_created,
        "rows_updated": result.rows_updated,
        "rows_failed": result.rows_failed,
        "columns_detected": result.columns_detected,
        "file_error": result.file_error,
        "outcomes": [asdict(o) for o in result.outcomes],
    }
