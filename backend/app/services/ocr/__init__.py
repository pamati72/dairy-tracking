"""OCR engine abstraction.

Defines:
  - The DocumentType enum (what kind of form is being scanned)
  - FieldExtraction & ExtractionResult value classes
  - The OCREngine abstract base
  - get_engine() factory that returns the configured implementation

Engines (mock, tesseract, textract) live in sibling modules and register
themselves by name in OCR_ENGINES.
"""
from __future__ import annotations

import abc
import enum
from dataclasses import dataclass, field
from typing import Any

class DocumentType(str, enum.Enum):
    """Kinds of forms a user can scan into."""
    ANIMAL = "animal"
    BIRTH = "birth"
    DEATH = "death"
    TRANSACTION = "transaction"      # sale/purchase
    MILKING = "milking"
    INVENTORY_DELIVERY = "inventory_delivery"  # delivery receipt → inventory IN movement
    INVENTORY_ITEM = "inventory_item"


# Per-document-type field hints. Each engine MAY use these to guide extraction.
# This is also the contract for what the frontend can expect back.
DOCUMENT_FIELDS: dict[DocumentType, list[str]] = {
    DocumentType.ANIMAL: [
        "tag_number", "name", "sex", "breed", "date_of_birth", "status",
        "acquired_on", "acquired_price", "acquired_from",
    ],
    DocumentType.BIRTH: [
        "calf_tag_number", "calf_name", "calf_sex", "calf_breed",
        "dam_tag_number", "birth_date", "alive_at_birth", "notes",
    ],
    DocumentType.DEATH: ["animal_tag_number", "death_date", "disposition", "cause", "notes"],
    DocumentType.TRANSACTION: [
        "animal_tag_number", "direction", "transaction_date",
        "counterparty", "price", "notes",
    ],
    DocumentType.MILKING: [
        "animal_tag_number", "milking_date", "shift", "volume_liters", "fat_pct", "notes",
    ],
    DocumentType.INVENTORY_DELIVERY: [
        "item_name", "quantity", "unit", "unit_cost",
        "movement_date", "source_or_destination", "reference",
    ],
    DocumentType.INVENTORY_ITEM: ["name", "category", "unit", "reorder_threshold", "notes"],
}


@dataclass
class FieldExtraction:
    """One extracted value plus its confidence."""
    field_name: str
    value: Any
    confidence: float  # 0.0 to 1.0
    raw_text: str | None = None  # what was on the document, before normalization


@dataclass
class ExtractionResult:
    """All extractions from one scanned document."""
    document_type: DocumentType
    fields: list[FieldExtraction]
    raw_text: str = ""             # full OCR text dump, for transparency
    engine_name: str = ""
    overall_confidence: float = 0.0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "document_type": self.document_type.value,
            "engine_name": self.engine_name,
            "overall_confidence": round(self.overall_confidence, 3),
            "raw_text": self.raw_text,
            "warnings": self.warnings,
            "fields": [
                {
                    "field_name": f.field_name,
                    "value": f.value,
                    "confidence": round(f.confidence, 3),
                    "low_confidence": f.confidence < LOW_CONFIDENCE_THRESHOLD,
                    "raw_text": f.raw_text,
                }
                for f in self.fields
            ],
        }


# Below this threshold, the frontend marks the field as "must be confirmed by user".
LOW_CONFIDENCE_THRESHOLD = 0.80


class OCREngine(abc.ABC):
    """Abstract OCR engine. Implementations: Mock, Tesseract, Textract."""

    name: str

    @abc.abstractmethod
    def extract(
        self,
        content: bytes,
        content_type: str,
        document_type: DocumentType,
    ) -> ExtractionResult: ...


# Engine registry, populated by individual engine modules
OCR_ENGINES: dict[str, OCREngine] = {}


def register_engine(engine: OCREngine) -> None:
    OCR_ENGINES[engine.name] = engine


def get_engine(name: str | None = None) -> OCREngine:
    """Return the configured engine; default to 'mock' if none specified."""
    from app.core.config import settings
    engine_name = name or settings.OCR_ENGINE
    if engine_name not in OCR_ENGINES:
        available = list(OCR_ENGINES.keys())
        raise ValueError(
            f"OCR engine '{engine_name}' not registered. Available: {available}"
        )
    return OCR_ENGINES[engine_name]


# Import engine modules at the bottom so they register themselves.
# (Must be at the bottom to avoid circular import: each engine module imports
# from app.services.ocr.)
from app.services.ocr import mock_engine  # noqa: E402, F401
from app.services.ocr import textract_engine  # noqa: E402, F401
