"""OCR endpoints: scan a document, optionally link to an entity later."""
import base64

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_write_access
from app.core.config import settings
from app.db.session import get_db
from app.models.scanned_document import ScannedDocument
from app.models.user import User
from app.services.ocr import (
    DOCUMENT_FIELDS, DocumentType, get_engine, LOW_CONFIDENCE_THRESHOLD,
)

router = APIRouter(prefix="/ocr", tags=["ocr"])


@router.get("/document-types")
def list_document_types(_: User = Depends(get_current_user)):
    """Tell the frontend which doc types exist and what fields each produces."""
    return {
        "engine": settings.OCR_ENGINE,
        "low_confidence_threshold": LOW_CONFIDENCE_THRESHOLD,
        "types": [
            {
                "key": dt.value,
                "fields": DOCUMENT_FIELDS[dt],
            }
            for dt in DocumentType
        ],
    }


@router.post("/scan")
async def scan_document(
    document_type: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    """Run OCR on a single uploaded file and return extracted fields.

    The scan is persisted in `scanned_documents` for audit, regardless of
    whether the user eventually saves the form. The scan can later be linked
    to an entity via POST /ocr/scans/{id}/link.
    """
    # Validate document type
    try:
        dt = DocumentType(document_type)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown document_type '{document_type}'. "
                   f"Allowed: {[d.value for d in DocumentType]}",
        )

    # Read and size-check
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(content) > settings.OCR_MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large; max {settings.OCR_MAX_FILE_BYTES // (1024*1024)} MB",
        )

    # Run OCR
    try:
        engine = get_engine()
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))

    try:
        result = engine.extract(content, file.content_type or "", dt)
    except NotImplementedError as e:
        raise HTTPException(status_code=501, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR extraction failed: {e}")

    # Persist the scan record
    extraction_dict = result.to_dict()
    doc = ScannedDocument(
        document_type=dt.value,
        filename=file.filename or "upload",
        content_type=file.content_type or "",
        file_content_b64=base64.b64encode(content).decode("ascii"),
        file_size_bytes=len(content),
        engine_name=result.engine_name,
        overall_confidence=result.overall_confidence,
        extraction_result=extraction_dict,
        created_by_id=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    return {
        "scan_id": doc.id,
        **extraction_dict,
    }


@router.post("/scans/{scan_id}/link", status_code=status.HTTP_204_NO_CONTENT)
def link_scan_to_entity(
    scan_id: int,
    entity_type: str = Form(...),
    entity_id: int = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_write_access),
):
    """Associate a previously-uploaded scan with an entity (e.g. an animal or
    inventory_movement). Called by the frontend after the user saves the form."""
    doc = db.get(ScannedDocument, scan_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Scan not found")
    doc.linked_entity_type = entity_type
    doc.linked_entity_id = entity_id
    db.commit()
    return None


@router.get("/scans")
def list_scans(
    document_type: str | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """List recent scans, optionally filtered."""
    stmt = select(ScannedDocument).order_by(ScannedDocument.created_at.desc()).limit(limit)
    if document_type:
        stmt = stmt.where(ScannedDocument.document_type == document_type)
    if entity_type:
        stmt = stmt.where(ScannedDocument.linked_entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(ScannedDocument.linked_entity_id == entity_id)
    rows = db.scalars(stmt).all()
    return [
        {
            "id": r.id,
            "document_type": r.document_type,
            "filename": r.filename,
            "engine_name": r.engine_name,
            "overall_confidence": r.overall_confidence,
            "linked_entity_type": r.linked_entity_type,
            "linked_entity_id": r.linked_entity_id,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
