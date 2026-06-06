"""Document type catalogue schemas.

Per the agreed spec, updates to a document type's *field list* use
all-or-none replace semantics: the update payload's `fields` array is the
new canonical set, replacing whatever was there. There is no per-field
PATCH endpoint. This keeps the admin UI simple (one form, one save) and
sidesteps the messy reordering / partial-update case.

Updates to top-level metadata (label, kind, description, is_active) are
independent and can be sent with or without `fields`.
"""
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

from app.models.document_type import DocumentTypeKind, FieldDataType


class DocumentTypeFieldIn(BaseModel):
    field_name: str = Field(min_length=1, max_length=64,
                            pattern=r"^[a-z][a-z0-9_]*$",
                            description="snake_case identifier")
    data_type: FieldDataType = FieldDataType.STRING
    is_required: bool = False
    synonyms: list[str] = Field(default_factory=list)
    display_order: int = 0


class DocumentTypeFieldOut(DocumentTypeFieldIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class DocumentTypeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64,
                      pattern=r"^[a-z][a-z0-9_]*$",
                      description="Stable machine identifier, snake_case")
    label: str = Field(min_length=1, max_length=255)
    kind: DocumentTypeKind = DocumentTypeKind.OTHER
    description: str | None = Field(default=None, max_length=1000)
    fields: list[DocumentTypeFieldIn] = Field(default_factory=list)


class DocumentTypeUpdate(BaseModel):
    """All-or-none replace on `fields` (omitted = leave fields alone;
    present = replace them entirely with this list)."""
    label: str | None = Field(default=None, min_length=1, max_length=255)
    kind: DocumentTypeKind | None = None
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None
    fields: list[DocumentTypeFieldIn] | None = None


class DocumentTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    label: str
    kind: DocumentTypeKind
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    fields: list[DocumentTypeFieldOut]
