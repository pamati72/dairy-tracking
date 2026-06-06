"""Document type catalogue admin endpoints.

Per the agreed spec, updates to the `fields` array use all-or-none replace
semantics: the new payload's `fields` list (when present) entirely replaces
the existing rows. Omitting `fields` from the patch leaves them alone.

Restricted to OWNER and MANAGER — accountants and workers can upload
documents but not edit the catalogue.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.v1.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.document_type import (
    DocumentTypeDef, DocumentTypeField, DocumentTypeKind,
)
from app.models.user import User, UserRole
from app.schemas.document_type import (
    DocumentTypeCreate, DocumentTypeOut, DocumentTypeUpdate,
)

router = APIRouter(prefix="/document-types", tags=["document-types"])


def _serialize(dt: DocumentTypeDef) -> DocumentTypeOut:
    return DocumentTypeOut.model_validate(dt)


@router.get("", response_model=list[DocumentTypeOut])
def list_document_types(
    include_inactive: bool = False,
    kind: DocumentTypeKind | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = (
        select(DocumentTypeDef)
        .options(selectinload(DocumentTypeDef.fields))
        .order_by(DocumentTypeDef.label)
    )
    if not include_inactive:
        stmt = stmt.where(DocumentTypeDef.is_active.is_(True))
    if kind:
        stmt = stmt.where(DocumentTypeDef.kind == kind)
    return [_serialize(d) for d in db.scalars(stmt).all()]


@router.post("", response_model=DocumentTypeOut, status_code=status.HTTP_201_CREATED)
def create_document_type(
    payload: DocumentTypeCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER)),
):
    dt = DocumentTypeDef(
        code=payload.code,
        label=payload.label,
        kind=payload.kind,
        description=payload.description,
    )
    for f in payload.fields:
        dt.fields.append(DocumentTypeField(**f.model_dump()))
    db.add(dt)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"Document type code '{payload.code}' already exists",
        )
    db.refresh(dt)
    return _serialize(dt)


@router.get("/{doc_type_id}", response_model=DocumentTypeOut)
def get_document_type(
    doc_type_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    dt = db.get(DocumentTypeDef, doc_type_id)
    if not dt:
        raise HTTPException(status_code=404, detail="Document type not found")
    return _serialize(dt)


@router.patch("/{doc_type_id}", response_model=DocumentTypeOut)
def update_document_type(
    doc_type_id: int,
    payload: DocumentTypeUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER)),
):
    dt = db.get(DocumentTypeDef, doc_type_id)
    if not dt:
        raise HTTPException(status_code=404, detail="Document type not found")

    data = payload.model_dump(exclude_unset=True)

    # Top-level metadata
    for k in ("label", "kind", "description", "is_active"):
        if k in data:
            setattr(dt, k, data[k])

    # All-or-none replace on fields
    if payload.fields is not None:
        # cascade="all, delete-orphan" on the relationship cleans up the old rows
        dt.fields.clear()
        db.flush()
        for f in payload.fields:
            dt.fields.append(DocumentTypeField(**f.model_dump()))

    db.commit()
    db.refresh(dt)
    return _serialize(dt)
