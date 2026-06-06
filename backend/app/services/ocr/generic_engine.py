"""Generic OCR extraction for admin-defined document types.

The legacy form-OCR (animal, birth, milking, etc.) uses the hardcoded
`DocumentType` enum, `FIELD_SYNONYMS`, and `NORMALIZERS` tables in
`textract_engine.py`. Those exist for form types where we have strong prior
knowledge of the layout.

For *catalogue* document types (DocumentTypeDef rows), the schema is
data-driven: each `DocumentTypeField` carries its own synonyms and data
type. This module bridges the two: it runs Textract (or the mock engine)
on the bytes, then maps the resulting key/value pairs onto the catalogue
schema using each field's synonyms.

It also extracts line items from any Textract TABLE the document contains
— the AP workflow uses these for substring item-matching between delivery
receipts and invoices.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Any

from app.core.config import settings
from app.models.document_type import DocumentTypeDef, DocumentTypeField, FieldDataType
from app.models.vendor import normalize_vendor_name

logger = logging.getLogger(__name__)


@dataclass
class LineItemExtraction:
    item_name: str
    quantity: float | None = None
    unit: str | None = None
    unit_price: float | None = None
    total: float | None = None


@dataclass
class GenericExtraction:
    extracted_fields: dict[str, Any]   # field_name -> value
    field_confidences: dict[str, float]
    line_items: list[LineItemExtraction] = field(default_factory=list)
    raw_text: str = ""
    engine_name: str = ""
    overall_confidence: float = 0.0
    warnings: list[str] = field(default_factory=list)
    vendor_name: str | None = None
    document_date: date | None = None
    reference_number: str | None = None
    total_amount: float | None = None


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _parse_number(raw: str) -> float | None:
    if raw is None:
        return None
    s = re.sub(r"[^0-9.\-]", "", str(raw))
    if not s or s in {"-", "."}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_date(raw: str) -> date | None:
    if not raw:
        return None
    s = str(raw).strip()
    # Try a handful of common forms; if none work, give up — the user
    # can correct it in the UI.
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%m-%d-%Y",
                "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_bool(raw: str) -> bool | None:
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if s in {"true", "yes", "y", "1", "selected", "checked"}:
        return True
    if s in {"false", "no", "n", "0", "not_selected", "unchecked"}:
        return False
    return None


def _coerce(value: str, data_type: FieldDataType) -> tuple[Any, str | None]:
    """Return (coerced_value, warning_or_None)."""
    if data_type == FieldDataType.NUMBER:
        v = _parse_number(value)
        return v, (None if v is not None else f"could not parse as number: {value!r}")
    if data_type == FieldDataType.DATE:
        v = _parse_date(value)
        if v is None:
            return value, f"could not parse as date: {value!r}"
        return v.isoformat(), None
    if data_type == FieldDataType.BOOL:
        v = _parse_bool(value)
        return v, (None if v is not None else f"could not parse as bool: {value!r}")
    # STRING
    return value.strip(), None


def _build_synonym_index(doc_type: DocumentTypeDef) -> dict[str, DocumentTypeField]:
    """Map every slug (field_name + each synonym) -> the field it belongs to.

    Last write wins on collisions, which is fine — the admin shouldn't list
    the same synonym under two fields; if they do, we just pick one.
    """
    index: dict[str, DocumentTypeField] = {}
    for f in doc_type.fields:
        index[_slug(f.field_name)] = f
        for syn in (f.synonyms or []):
            if syn:
                index[_slug(syn)] = f
    return index


# ---------------------------------------------------------------------------
# Textract block-graph parsing — duplicated minimally from textract_engine
# so this module is self-contained.
# ---------------------------------------------------------------------------

@dataclass
class _KV:
    key: str
    value: str
    confidence: float


def _index_blocks(blocks: list[dict]) -> dict[str, dict]:
    return {b["Id"]: b for b in blocks}


def _text_for_block(block: dict, blocks_by_id: dict[str, dict]) -> str:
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
                parts.append(
                    "SELECTED" if child.get("SelectionStatus") == "SELECTED" else "NOT_SELECTED"
                )
    return " ".join(p for p in parts if p)


def _extract_kv_pairs(blocks: list[dict]) -> list[_KV]:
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
    lines = [b.get("Text", "") for b in blocks if b.get("BlockType") == "LINE"]
    return "\n".join(l for l in lines if l)


def _extract_tables(blocks: list[dict]) -> list[list[list[str]]]:
    """Return Textract tables as a list of (rows of cells of text)."""
    blocks_by_id = _index_blocks(blocks)
    tables: list[list[list[str]]] = []

    for block in blocks:
        if block.get("BlockType") != "TABLE":
            continue
        # Collect cells under this table
        cells: list[dict] = []
        for rel in block.get("Relationships", []) or []:
            if rel.get("Type") != "CHILD":
                continue
            for cid in rel.get("Ids", []):
                c = blocks_by_id.get(cid)
                if c and c.get("BlockType") == "CELL":
                    cells.append(c)
        if not cells:
            continue

        n_rows = max(c.get("RowIndex", 1) for c in cells)
        n_cols = max(c.get("ColumnIndex", 1) for c in cells)
        grid = [["" for _ in range(n_cols)] for _ in range(n_rows)]
        for c in cells:
            r = c.get("RowIndex", 1) - 1
            col = c.get("ColumnIndex", 1) - 1
            grid[r][col] = _text_for_block(c, blocks_by_id)
        tables.append(grid)
    return tables


# ---------------------------------------------------------------------------
# Heuristic line-item extraction
# ---------------------------------------------------------------------------

_ITEM_HEADER_TOKENS = {"item", "description", "product", "particulars", "good", "goods"}
_QTY_HEADER_TOKENS = {"qty", "quantity", "count", "units"}
_UNIT_HEADER_TOKENS = {"unit", "uom", "measure"}
_UNIT_PRICE_HEADER_TOKENS = {"unitprice", "price", "rate", "perunit"}
_TOTAL_HEADER_TOKENS = {"total", "amount", "linetotal", "subtotal", "extendedprice"}


def _identify_column(header: str) -> str | None:
    s = _slug(header)
    if not s:
        return None
    if any(t in s for t in _ITEM_HEADER_TOKENS):
        return "item_name"
    if any(t in s for t in _QTY_HEADER_TOKENS):
        return "quantity"
    if any(t in s for t in _UNIT_HEADER_TOKENS) and "price" not in s:
        return "unit"
    if any(t in s for t in _UNIT_PRICE_HEADER_TOKENS):
        return "unit_price"
    if any(t in s for t in _TOTAL_HEADER_TOKENS):
        return "total"
    return None


def _table_to_line_items(table: list[list[str]]) -> list[LineItemExtraction]:
    if len(table) < 2:
        return []
    header = table[0]
    col_map: dict[int, str] = {}
    for i, h in enumerate(header):
        kind = _identify_column(h)
        if kind:
            col_map[i] = kind
    if "item_name" not in col_map.values():
        return []

    items: list[LineItemExtraction] = []
    for row in table[1:]:
        kwargs: dict[str, Any] = {}
        for i, val in enumerate(row):
            kind = col_map.get(i)
            if not kind:
                continue
            if kind == "item_name":
                kwargs["item_name"] = (val or "").strip()
            elif kind in {"quantity", "unit_price", "total"}:
                kwargs[kind] = _parse_number(val)
            elif kind == "unit":
                kwargs["unit"] = (val or "").strip() or None
        name = kwargs.get("item_name")
        if name:
            items.append(LineItemExtraction(**kwargs))
    return items


# ---------------------------------------------------------------------------
# Vendor / header heuristics — Textract often won't put "Vendor" on a key
# ---------------------------------------------------------------------------

_VENDOR_KEY_TOKENS = {
    "vendor", "supplier", "billedby", "soldby", "from",
    "remitto", "company", "billfrom",
}
_DATE_KEY_TOKENS = {"date", "invoicedate", "deliverydate", "issuedate", "docdate"}
_REF_KEY_TOKENS = {
    "invoiceno", "invoicenumber", "invoice",
    "ponumber", "purchaseorder", "ordernumber", "orderno",
    "receiptno", "receipt", "referenceno", "reference", "docno",
}
_TOTAL_KEY_TOKENS = {"total", "grandtotal", "amountdue", "balance", "totaldue"}


def _scan_header_fields(pairs: list[_KV]) -> dict[str, tuple[str, float]]:
    """Pick vendor/date/ref/total out of the KV pairs by header heuristics."""
    found: dict[str, tuple[str, float]] = {}
    for p in pairs:
        slug = _slug(p.key)
        if not slug or not p.value:
            continue
        if "vendor" not in found and any(t in slug for t in _VENDOR_KEY_TOKENS):
            found["vendor"] = (p.value.strip(), p.confidence)
        if "date" not in found and any(t == slug or slug.endswith(t) for t in _DATE_KEY_TOKENS):
            found["date"] = (p.value.strip(), p.confidence)
        if "reference" not in found and any(t in slug for t in _REF_KEY_TOKENS):
            found["reference"] = (p.value.strip(), p.confidence)
        if "total" not in found and any(t == slug or slug.endswith(t) for t in _TOTAL_KEY_TOKENS):
            found["total"] = (p.value.strip(), p.confidence)
    return found


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------

def _textract_blocks(content: bytes) -> list[dict]:
    """Call Textract AnalyzeDocument with FORMS+TABLES. Raises on failure."""
    try:
        import boto3  # type: ignore
    except ImportError as e:
        raise RuntimeError("boto3 is required for the Textract engine") from e
    import os
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    client = boto3.client("textract", region_name=region) if region else boto3.client("textract")
    resp = client.analyze_document(
        Document={"Bytes": content},
        FeatureTypes=["FORMS", "TABLES"],
    )
    return resp.get("Blocks", []) or []


def extract_generic(
    content: bytes,
    content_type: str,
    doc_type: DocumentTypeDef,
) -> GenericExtraction:
    """Run the configured OCR engine against the bytes and map results onto
    the document type's field schema. Falls back to the mock engine when
    OCR_ENGINE=mock (returns an empty extraction with a warning — the user
    can fill in fields manually).
    """
    engine = settings.OCR_ENGINE

    if engine == "mock":
        return _mock_extract(doc_type)

    if engine == "textract":
        try:
            blocks = _textract_blocks(content)
        except Exception as e:
            logger.exception("Textract call failed for generic extraction")
            return GenericExtraction(
                extracted_fields={},
                field_confidences={},
                engine_name="textract",
                warnings=[f"Textract call failed: {e}"],
            )
        return _map_blocks(blocks, doc_type)

    return GenericExtraction(
        extracted_fields={},
        field_confidences={},
        engine_name=engine,
        warnings=[f"Unknown OCR engine: {engine!r}"],
    )


def _mock_extract(doc_type: DocumentTypeDef) -> GenericExtraction:
    """Mock engine: produces an empty result with a warning. Used in dev so
    the workflow is exercisable end-to-end without AWS."""
    return GenericExtraction(
        extracted_fields={},
        field_confidences={},
        engine_name="mock",
        overall_confidence=0.0,
        warnings=[
            "OCR_ENGINE=mock — no fields auto-extracted. "
            "Set OCR_ENGINE=textract (with AWS creds) for real extraction, "
            "or fill in the fields manually."
        ],
    )


def _map_blocks(blocks: list[dict], doc_type: DocumentTypeDef) -> GenericExtraction:
    pairs = _extract_kv_pairs(blocks)
    raw_text = _full_text(blocks)
    tables = _extract_tables(blocks)

    # ---- Custom schema field mapping ----
    syn_index = _build_synonym_index(doc_type)
    expected = {f.field_name: f for f in doc_type.fields}

    extracted: dict[str, Any] = {}
    confidences: dict[str, float] = {}
    warnings: list[str] = []

    for p in pairs:
        slug = _slug(p.key)
        if not slug:
            continue
        field_def = syn_index.get(slug)
        if not field_def:
            continue
        # Higher-confidence reading wins
        if field_def.field_name in confidences and confidences[field_def.field_name] >= p.confidence:
            continue
        value, warn = _coerce(p.value, field_def.data_type)
        if warn:
            warnings.append(f"{field_def.field_name}: {warn}")
        extracted[field_def.field_name] = value
        confidences[field_def.field_name] = p.confidence

    # Required fields that didn't show up
    for name, f in expected.items():
        if f.is_required and name not in extracted:
            warnings.append(f"required field '{name}' not found by OCR")

    # ---- Header heuristics (vendor / date / ref / total) ----
    header = _scan_header_fields(pairs)
    vendor_name = header.get("vendor", (None, 0.0))[0]
    document_date = _parse_date(header.get("date", ("", 0.0))[0]) if "date" in header else None
    reference_number = header.get("reference", (None, 0.0))[0]
    total_amount = _parse_number(header.get("total", ("", 0.0))[0]) if "total" in header else None

    # If the catalogue schema includes these names explicitly, the schema
    # mapping wins (its value is already in `extracted`).
    if "vendor" in extracted and isinstance(extracted["vendor"], str):
        vendor_name = extracted["vendor"]
    if "document_date" in extracted and isinstance(extracted["document_date"], str):
        d = _parse_date(extracted["document_date"])
        if d:
            document_date = d
    if "reference_number" in extracted and isinstance(extracted["reference_number"], str):
        reference_number = extracted["reference_number"]
    if "total_amount" in extracted and isinstance(extracted["total_amount"], (int, float)):
        total_amount = float(extracted["total_amount"])

    # Normalize vendor for downstream matching (the caller will look this up
    # in the vendors table).
    if vendor_name:
        vendor_name = vendor_name.strip()

    # ---- Line items from tables ----
    line_items: list[LineItemExtraction] = []
    for t in tables:
        line_items.extend(_table_to_line_items(t))

    # ---- Confidence summary ----
    if confidences:
        overall = sum(confidences.values()) / len(confidences)
    else:
        overall = 0.0
        warnings.append(
            "No expected fields matched the form's key/value pairs. "
            "Check the synonyms on this document type's fields, "
            "or verify the scan quality."
        )

    return GenericExtraction(
        extracted_fields=extracted,
        field_confidences=confidences,
        line_items=line_items,
        raw_text=raw_text,
        engine_name="textract",
        overall_confidence=overall,
        warnings=warnings,
        vendor_name=vendor_name,
        document_date=document_date,
        reference_number=reference_number,
        total_amount=total_amount,
    )


def normalize_item_name(name: str) -> str:
    """Canonical form for substring item matching."""
    return " ".join((name or "").lower().split())


# Re-export for the matching service
__all__ = [
    "GenericExtraction",
    "LineItemExtraction",
    "extract_generic",
    "normalize_item_name",
    "normalize_vendor_name",
]
