"""Amazon Textract OCR engine.

Uses Textract's AnalyzeDocument API with FORMS and TABLES feature types to
extract key-value pairs and tables from scanned documents. Key-value pairs
are then mapped onto the canonical field names defined in DOCUMENT_FIELDS
using per-document-type synonym maps and normalizers.

Activation:
  1. `boto3` is in requirements.txt
  2. Set OCR_ENGINE=textract in environment
  3. Provide AWS credentials via IAM role (preferred for ECS) or env vars
  4. Set AWS_REGION (Textract is regional)

Limits:
  - Textract synchronous AnalyzeDocument: 10 MB file, single-page only for PDFs
    (the API accepts multi-page PDFs only via the async StartDocumentAnalysis
    flow, which requires S3). For now we use the sync path and rely on the
    OCR_MAX_FILE_BYTES guard upstream.
  - Supported: PNG, JPEG, single-page PDF, TIFF.
"""
from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.services.ocr import (
    DOCUMENT_FIELDS,
    DocumentType,
    ExtractionResult,
    FieldExtraction,
    OCREngine,
    register_engine,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Synonym maps: how the words on a form map to our canonical field names.
# Keys are normalized (lowercased, alphanumeric-only) Textract KEY strings.
# Values are the canonical field_name our schema expects.
#
# Add aliases here as you encounter new form layouts; this is the only place
# that knows about real-world form vocabulary.
# ---------------------------------------------------------------------------
FIELD_SYNONYMS: dict[DocumentType, dict[str, str]] = {
    DocumentType.ANIMAL: {
        "tag": "tag_number", "tagnumber": "tag_number", "tagno": "tag_number",
        "eartag": "tag_number", "id": "tag_number", "animalid": "tag_number",
        "name": "name", "animalname": "name",
        "sex": "sex", "gender": "sex",
        "breed": "breed",
        "dob": "date_of_birth", "dateofbirth": "date_of_birth", "birthdate": "date_of_birth",
        "status": "status",
        "acquiredon": "acquired_on", "acquireddate": "acquired_on", "purchasedate": "acquired_on",
        "acquiredprice": "acquired_price", "price": "acquired_price", "purchaseprice": "acquired_price",
        "acquiredfrom": "acquired_from", "from": "acquired_from", "seller": "acquired_from",
    },
    DocumentType.BIRTH: {
        "calftag": "calf_tag_number", "calftagnumber": "calf_tag_number", "calfid": "calf_tag_number",
        "calfname": "calf_name",
        "calfsex": "calf_sex", "sex": "calf_sex",
        "calfbreed": "calf_breed", "breed": "calf_breed",
        "damtag": "dam_tag_number", "damtagnumber": "dam_tag_number",
        "dam": "dam_tag_number", "mother": "dam_tag_number", "motherid": "dam_tag_number",
        "birthdate": "birth_date", "dateofbirth": "birth_date", "date": "birth_date",
        "alive": "alive_at_birth", "aliveatbirth": "alive_at_birth", "livebirth": "alive_at_birth",
        "notes": "notes", "comments": "notes",
    },
    DocumentType.DEATH: {
        "animaltag": "animal_tag_number", "tag": "animal_tag_number", "tagnumber": "animal_tag_number",
        "animalid": "animal_tag_number", "id": "animal_tag_number",
        "deathdate": "death_date", "dateofdeath": "death_date", "date": "death_date",
        "disposition": "disposition",
        "cause": "cause", "causeofdeath": "cause", "reason": "cause",
        "notes": "notes", "comments": "notes",
    },
    DocumentType.TRANSACTION: {
        "animaltag": "animal_tag_number", "tag": "animal_tag_number", "tagnumber": "animal_tag_number",
        "id": "animal_tag_number",
        "direction": "direction", "type": "direction",
        "transactiondate": "transaction_date", "date": "transaction_date", "saledate": "transaction_date",
        "purchasedate": "transaction_date",
        "counterparty": "counterparty", "buyer": "counterparty", "seller": "counterparty",
        "to": "counterparty", "from": "counterparty",
        "price": "price", "amount": "price", "total": "price",
        "notes": "notes", "comments": "notes",
    },
    DocumentType.MILKING: {
        "animaltag": "animal_tag_number", "tag": "animal_tag_number", "tagnumber": "animal_tag_number",
        "cowid": "animal_tag_number", "id": "animal_tag_number",
        "milkingdate": "milking_date", "date": "milking_date",
        "shift": "shift", "time": "shift", "session": "shift",
        "volume": "volume_liters", "volumeliters": "volume_liters", "litres": "volume_liters",
        "liters": "volume_liters", "quantity": "volume_liters", "milk": "volume_liters",
        "fat": "fat_pct", "fatpct": "fat_pct", "fatpercent": "fat_pct", "butterfat": "fat_pct",
        "notes": "notes",
    },
    DocumentType.INVENTORY_DELIVERY: {
        "item": "item_name", "itemname": "item_name", "product": "item_name",
        "description": "item_name", "material": "item_name",
        "quantity": "quantity", "qty": "quantity", "amount": "quantity",
        "unit": "unit", "uom": "unit",
        "unitcost": "unit_cost", "unitprice": "unit_cost", "priceperunit": "unit_cost",
        "rate": "unit_cost",
        "date": "movement_date", "deliverydate": "movement_date", "movementdate": "movement_date",
        "invoicedate": "movement_date",
        "supplier": "source_or_destination", "vendor": "source_or_destination",
        "from": "source_or_destination", "source": "source_or_destination",
        "destination": "source_or_destination",
        "reference": "reference", "invoice": "reference", "invoiceno": "reference",
        "invoicenumber": "reference", "po": "reference", "ponumber": "reference",
        "deliveryno": "reference",
    },
    DocumentType.INVENTORY_ITEM: {
        "name": "name", "itemname": "name", "product": "name",
        "category": "category", "type": "category",
        "unit": "unit", "uom": "unit",
        "reorderthreshold": "reorder_threshold", "reorderlevel": "reorder_threshold",
        "minimum": "reorder_threshold", "minstock": "reorder_threshold",
        "notes": "notes", "description": "notes",
    },
}


# ---------------------------------------------------------------------------
# Value normalizers: take Textract's raw VALUE string and coerce it into the
# right Python type for our schema. Each returns (normalized_value, warning).
# Warning is None on success or a short string when the value was unparseable
# but kept as raw text.
# ---------------------------------------------------------------------------

_DATE_PATTERNS = [
    "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%m-%d-%Y", "%d-%m-%Y",
    "%B %d, %Y", "%d %B %Y", "%d %b %Y", "%b %d, %Y", "%Y/%m/%d",
]


def _norm_date(raw: str) -> tuple[Any, str | None]:
    s = raw.strip()
    for pattern in _DATE_PATTERNS:
        try:
            return datetime.strptime(s, pattern).date().isoformat(), None
        except ValueError:
            continue
    # Last-ditch: extract first run of digits-like date
    m = re.search(r"(\d{1,4}[-/]\d{1,2}[-/]\d{1,4})", s)
    if m:
        for pattern in _DATE_PATTERNS:
            try:
                return datetime.strptime(m.group(1), pattern).date().isoformat(), None
            except ValueError:
                continue
    return s, "could not parse as date"


def _norm_float(raw: str) -> tuple[Any, str | None]:
    # Strip currency symbols, commas, units; keep digits, dot, minus.
    cleaned = re.sub(r"[^\d.\-]", "", raw)
    if not cleaned or cleaned in {"-", ".", "-."}:
        return raw, "could not parse as number"
    try:
        return float(cleaned), None
    except ValueError:
        return raw, "could not parse as number"


def _norm_bool(raw: str) -> tuple[Any, str | None]:
    s = raw.strip().lower()
    if s in {"yes", "y", "true", "t", "1", "alive", "live", "selected"}:
        return True, None
    if s in {"no", "n", "false", "f", "0", "dead", "stillborn", "not_selected"}:
        return False, None
    return raw, "could not parse as boolean"


def _norm_sex(raw: str) -> tuple[Any, str | None]:
    s = raw.strip().lower()
    if s in {"f", "female", "cow", "heifer"}:
        return "female", None
    if s in {"m", "male", "bull", "steer"}:
        return "male", None
    return raw, "could not parse as sex"


def _norm_direction(raw: str) -> tuple[Any, str | None]:
    s = raw.strip().lower()
    if "sal" in s or "sold" in s or s == "out":
        return "sale", None
    if "purch" in s or "bought" in s or "buy" in s or s == "in":
        return "purchase", None
    return raw, "could not parse as direction"


def _norm_shift(raw: str) -> tuple[Any, str | None]:
    s = raw.strip().lower()
    if s in {"am", "morning", "morn", "early"}:
        return "morning", None
    if s in {"pm", "evening", "eve", "night", "late"}:
        return "evening", None
    if s in {"midday", "noon", "mid", "afternoon"}:
        return "midday", None
    return raw, "could not parse as shift"


def _passthrough(raw: str) -> tuple[Any, str | None]:
    return raw.strip(), None


# Per-(doc_type, field) normalizer table. Anything not listed passes through
# as a stripped string.
NORMALIZERS: dict[tuple[DocumentType, str], Any] = {
    # ANIMAL
    (DocumentType.ANIMAL, "sex"): _norm_sex,
    (DocumentType.ANIMAL, "date_of_birth"): _norm_date,
    (DocumentType.ANIMAL, "acquired_on"): _norm_date,
    (DocumentType.ANIMAL, "acquired_price"): _norm_float,
    # BIRTH
    (DocumentType.BIRTH, "calf_sex"): _norm_sex,
    (DocumentType.BIRTH, "birth_date"): _norm_date,
    (DocumentType.BIRTH, "alive_at_birth"): _norm_bool,
    # DEATH
    (DocumentType.DEATH, "death_date"): _norm_date,
    # TRANSACTION
    (DocumentType.TRANSACTION, "direction"): _norm_direction,
    (DocumentType.TRANSACTION, "transaction_date"): _norm_date,
    (DocumentType.TRANSACTION, "price"): _norm_float,
    # MILKING
    (DocumentType.MILKING, "milking_date"): _norm_date,
    (DocumentType.MILKING, "shift"): _norm_shift,
    (DocumentType.MILKING, "volume_liters"): _norm_float,
    (DocumentType.MILKING, "fat_pct"): _norm_float,
    # INVENTORY_DELIVERY
    (DocumentType.INVENTORY_DELIVERY, "quantity"): _norm_float,
    (DocumentType.INVENTORY_DELIVERY, "unit_cost"): _norm_float,
    (DocumentType.INVENTORY_DELIVERY, "movement_date"): _norm_date,
    # INVENTORY_ITEM
    (DocumentType.INVENTORY_ITEM, "reorder_threshold"): _norm_float,
}


def _normalize(doc_type: DocumentType, field_name: str, raw: str) -> tuple[Any, str | None]:
    fn = NORMALIZERS.get((doc_type, field_name), _passthrough)
    return fn(raw)


def _slug(s: str) -> str:
    """Reduce a Textract KEY to a lookup token: lowercase, alphanumeric only."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ---------------------------------------------------------------------------
# Textract block-graph parsing
# ---------------------------------------------------------------------------

@dataclass
class _KV:
    key: str
    value: str
    confidence: float  # 0..1; min of key/value confidences


def _index_blocks(blocks: list[dict]) -> dict[str, dict]:
    return {b["Id"]: b for b in blocks}


def _text_for_block(block: dict, blocks_by_id: dict[str, dict]) -> str:
    """Walk the CHILD relationship to assemble the text under a block."""
    parts: list[str] = []
    for rel in block.get("Relationships", []) or []:
        if rel.get("Type") != "CHILD":
            continue
        for child_id in rel.get("Ids", []):
            child = blocks_by_id.get(child_id)
            if not child:
                continue
            if child["BlockType"] == "WORD":
                parts.append(child.get("Text", ""))
            elif child["BlockType"] == "SELECTION_ELEMENT":
                # Checkboxes / radios — surface their state textually.
                parts.append(
                    "SELECTED" if child.get("SelectionStatus") == "SELECTED" else "NOT_SELECTED"
                )
    return " ".join(p for p in parts if p)


def _extract_kv_pairs(blocks: list[dict]) -> list[_KV]:
    """Pull KEY/VALUE pairs out of a Textract block graph.

    Textract emits KEY_VALUE_SET blocks with an EntityTypes list. A KEY block
    has a VALUE relationship pointing at the matching VALUE block; both have
    CHILD relationships pointing at the WORDs that compose their text.
    """
    blocks_by_id = _index_blocks(blocks)
    pairs: list[_KV] = []
    for block in blocks:
        if block.get("BlockType") != "KEY_VALUE_SET":
            continue
        if "KEY" not in (block.get("EntityTypes") or []):
            continue

        key_text = _text_for_block(block, blocks_by_id)
        key_conf = (block.get("Confidence") or 0.0) / 100.0

        value_text = ""
        value_conf = 0.0
        for rel in block.get("Relationships", []) or []:
            if rel.get("Type") != "VALUE":
                continue
            for value_id in rel.get("Ids", []):
                value_block = blocks_by_id.get(value_id)
                if not value_block:
                    continue
                value_text = _text_for_block(value_block, blocks_by_id)
                value_conf = (value_block.get("Confidence") or 0.0) / 100.0

        if not key_text.strip():
            continue

        pair_conf = min(key_conf, value_conf) if value_conf else key_conf
        pairs.append(_KV(key=key_text, value=value_text, confidence=pair_conf))
    return pairs


def _full_text(blocks: list[dict]) -> str:
    """LINE blocks already contain word-joined text; use them for the raw dump."""
    lines = [b.get("Text", "") for b in blocks if b.get("BlockType") == "LINE"]
    return "\n".join(l for l in lines if l)


def _map_to_fields(
    pairs: list[_KV],
    doc_type: DocumentType,
) -> tuple[list[FieldExtraction], list[str]]:
    """Apply the synonym map + normalizers. Returns (fields, warnings)."""
    synonyms = FIELD_SYNONYMS.get(doc_type, {})
    expected = set(DOCUMENT_FIELDS[doc_type])
    by_field: dict[str, FieldExtraction] = {}
    warnings: list[str] = []

    for pair in pairs:
        slug = _slug(pair.key)
        if not slug:
            continue
        canonical = synonyms.get(slug)
        if not canonical:
            # Fallback: if the slug itself matches a canonical name, use it.
            if slug in {_slug(e) for e in expected}:
                canonical = next(e for e in expected if _slug(e) == slug)
            else:
                continue

        value, warn = _normalize(doc_type, canonical, pair.value)
        if warn:
            warnings.append(f"{canonical}: {warn} (raw: {pair.value!r})")

        existing = by_field.get(canonical)
        if existing and existing.confidence >= pair.confidence:
            # Already have a higher-confidence reading for this field — keep it.
            continue
        by_field[canonical] = FieldExtraction(
            field_name=canonical,
            value=value,
            confidence=pair.confidence,
            raw_text=pair.value,
        )

    return list(by_field.values()), warnings


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class TextractOCREngine(OCREngine):
    name = "textract"

    def __init__(self) -> None:
        self._client = None  # lazy: don't create boto3 client on import

    def _get_client(self):
        if self._client is None:
            try:
                import boto3  # type: ignore
            except ImportError as e:
                raise RuntimeError(
                    "boto3 is required for the Textract engine. "
                    "Install it (`pip install boto3`) and redeploy."
                ) from e
            region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
            self._client = (
                boto3.client("textract", region_name=region) if region
                else boto3.client("textract")
            )
        return self._client

    def extract(
        self,
        content: bytes,
        content_type: str,
        document_type: DocumentType,
    ) -> ExtractionResult:
        client = self._get_client()

        try:
            response = client.analyze_document(
                Document={"Bytes": content},
                FeatureTypes=["FORMS", "TABLES"],
            )
        except Exception as e:
            # Bubble up an informative error; the endpoint will convert to HTTP 500.
            logger.exception("Textract analyze_document failed")
            raise RuntimeError(f"Textract call failed: {e}") from e

        blocks = response.get("Blocks", []) or []
        raw_text = _full_text(blocks)
        pairs = _extract_kv_pairs(blocks)
        fields, warnings = _map_to_fields(pairs, document_type)

        if fields:
            overall = sum(f.confidence for f in fields) / len(fields)
        else:
            overall = 0.0
            warnings.append(
                "No expected fields matched the form's key/value pairs. "
                "Check the synonym map for this document_type, or verify the scan quality."
            )

        return ExtractionResult(
            document_type=document_type,
            fields=fields,
            raw_text=raw_text,
            engine_name=self.name,
            overall_confidence=overall,
            warnings=warnings,
        )


register_engine(TextractOCREngine())
