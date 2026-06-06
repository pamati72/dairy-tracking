"""Tests for the Textract OCR engine.

We don't call real AWS here. Instead we monkey-patch the engine's `_get_client`
to return a stub that yields canned Textract block-graph responses, and verify
that:
  - KEY/VALUE pairs are correctly extracted from the block graph
  - The synonym map collapses variants ("Tag No" / "Ear Tag" / etc.) onto the
    canonical schema field names
  - Per-field normalizers coerce raw strings into the right Python types
  - Confidence scores propagate from Textract (% → 0..1 fraction)
  - Unmapped keys are dropped (no false-positive fields)
"""
from __future__ import annotations

import uuid

from app.services.ocr import DocumentType
from app.services.ocr.textract_engine import TextractOCREngine, _slug


def _new_id() -> str:
    return str(uuid.uuid4())


def _word_block(text: str, confidence: float = 99.0) -> dict:
    return {"Id": _new_id(), "BlockType": "WORD", "Text": text, "Confidence": confidence}


def _line_block(text: str, child_ids: list[str]) -> dict:
    return {
        "Id": _new_id(),
        "BlockType": "LINE",
        "Text": text,
        "Confidence": 99.0,
        "Relationships": [{"Type": "CHILD", "Ids": child_ids}],
    }


def _kv_pair(key_text: str, value_text: str, key_conf: float = 95.0, value_conf: float = 92.0):
    """Build the WORD + KEY_VALUE_SET blocks for one form field."""
    key_words = [_word_block(t, key_conf) for t in key_text.split()]
    value_words = [_word_block(t, value_conf) for t in value_text.split()] if value_text else []

    value_block = {
        "Id": _new_id(),
        "BlockType": "KEY_VALUE_SET",
        "EntityTypes": ["VALUE"],
        "Confidence": value_conf,
        "Relationships": (
            [{"Type": "CHILD", "Ids": [w["Id"] for w in value_words]}] if value_words else []
        ),
    }
    key_block = {
        "Id": _new_id(),
        "BlockType": "KEY_VALUE_SET",
        "EntityTypes": ["KEY"],
        "Confidence": key_conf,
        "Relationships": [
            {"Type": "CHILD", "Ids": [w["Id"] for w in key_words]},
            {"Type": "VALUE", "Ids": [value_block["Id"]]},
        ],
    }
    return [*key_words, *value_words, key_block, value_block]


def _fake_textract_response(kv_pairs: list[tuple[str, str]]) -> dict:
    """Compose a complete fake `analyze_document` response."""
    blocks: list[dict] = []
    for key, value in kv_pairs:
        blocks.extend(_kv_pair(key, value))
    # Also add LINE blocks for the raw-text dump.
    for key, value in kv_pairs:
        word_ids = [_word_block(t)["Id"] for t in f"{key} {value}".split()]
        blocks.append(_line_block(f"{key} {value}", word_ids))
    return {"Blocks": blocks}


class _FakeClient:
    def __init__(self, response: dict):
        self.response = response
        self.last_call: dict | None = None

    def analyze_document(self, **kwargs):
        self.last_call = kwargs
        return self.response


def _make_engine(response: dict) -> tuple[TextractOCREngine, _FakeClient]:
    engine = TextractOCREngine()
    client = _FakeClient(response)
    engine._client = client  # bypass lazy boto3 init
    return engine, client


# --- Tests ---------------------------------------------------------------

def test_slug_normalization():
    assert _slug("Tag #") == "tag"
    assert _slug("Date of Birth") == "dateofbirth"
    assert _slug("Animal ID:") == "animalid"
    print("✓ _slug strips non-alphanumeric and lowercases")


def test_inventory_delivery_basic_extraction():
    """The original use case: a delivery receipt with item / qty / price."""
    response = _fake_textract_response([
        ("Item", "Alfalfa Hay"),
        ("Quantity", "500"),
        ("Unit", "kg"),
        ("Unit Cost", "$0.85"),
        ("Date", "2024-03-15"),
        ("Supplier", "FeedCo Supplies"),
        ("Invoice #", "INV-12345"),
        ("Random Extra Field", "ignore me"),  # should NOT map to anything
    ])
    engine, client = _make_engine(response)
    result = engine.extract(b"fake-bytes", "image/png", DocumentType.INVENTORY_DELIVERY)

    # FeatureTypes were requested
    assert client.last_call["FeatureTypes"] == ["FORMS", "TABLES"]
    assert client.last_call["Document"]["Bytes"] == b"fake-bytes"

    by_name = {f.field_name: f for f in result.fields}
    assert by_name["item_name"].value == "Alfalfa Hay"
    assert by_name["quantity"].value == 500.0
    assert by_name["unit"].value == "kg"
    assert by_name["unit_cost"].value == 0.85  # currency stripped
    assert by_name["movement_date"].value == "2024-03-15"
    assert by_name["source_or_destination"].value == "FeedCo Supplies"
    assert by_name["reference"].value == "INV-12345"
    # "Random Extra Field" is NOT in the synonym map and NOT a canonical name
    assert "random_extra_field" not in by_name
    # Confidence in 0..1
    for f in result.fields:
        assert 0.0 <= f.confidence <= 1.0
    print(f"✓ inventory_delivery: 7 expected fields extracted, unknown key dropped")


def test_synonyms_collapse_variants():
    """Multiple raw key names for the same canonical field should all work."""
    response = _fake_textract_response([("Ear Tag", "A042")])
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.ANIMAL)
    by_name = {f.field_name: f for f in result.fields}
    assert by_name["tag_number"].value == "A042"

    response = _fake_textract_response([("Animal ID", "A042")])
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.ANIMAL)
    by_name = {f.field_name: f for f in result.fields}
    assert by_name["tag_number"].value == "A042"
    print("✓ 'Ear Tag' and 'Animal ID' both map to tag_number")


def test_sex_normalization():
    response = _fake_textract_response([("Sex", "F")])
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.ANIMAL)
    assert {f.field_name: f.value for f in result.fields}["sex"] == "female"

    response = _fake_textract_response([("Gender", "Bull")])
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.ANIMAL)
    assert {f.field_name: f.value for f in result.fields}["sex"] == "male"
    print("✓ sex normalizer: F→female, Bull→male")


def test_date_normalization_multiple_formats():
    cases = [
        ("3/15/2024", "2024-03-15"),
        ("15/03/2024", "2024-03-15"),  # falls through to %d/%m/%Y
        ("March 15, 2024", "2024-03-15"),
        ("2024-03-15", "2024-03-15"),
    ]
    for raw, expected in cases:
        response = _fake_textract_response([("DOB", raw)])
        engine, _ = _make_engine(response)
        result = engine.extract(b"x", "image/png", DocumentType.ANIMAL)
        dob = {f.field_name: f.value for f in result.fields}["date_of_birth"]
        # At least one parser should win for each
        assert dob == expected, f"expected {expected!r} for {raw!r}, got {dob!r}"
    print("✓ date normalizer handles MM/DD/YYYY, ISO, and English forms")


def test_currency_stripped_from_price():
    response = _fake_textract_response([
        ("Tag", "A100"),
        ("Direction", "Sale"),
        ("Price", "$1,250.00"),
    ])
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.TRANSACTION)
    by_name = {f.field_name: f.value for f in result.fields}
    assert by_name["price"] == 1250.0
    assert by_name["direction"] == "sale"
    print("✓ '$1,250.00' → 1250.0; 'Sale' → 'sale'")


def test_bool_for_alive_at_birth():
    for raw, expected in [("Yes", True), ("No", False), ("alive", True)]:
        response = _fake_textract_response([("Alive at Birth", raw)])
        engine, _ = _make_engine(response)
        result = engine.extract(b"x", "image/png", DocumentType.BIRTH)
        v = {f.field_name: f.value for f in result.fields}["alive_at_birth"]
        assert v is expected, f"{raw!r} → {v!r} (expected {expected!r})"
    print("✓ alive_at_birth: Yes/No/alive all parse correctly")


def test_confidence_converted_from_percent():
    """Textract returns 0..100, our schema expects 0..1."""
    response = _fake_textract_response([("Tag", "A100")])
    # Modify the response to set specific confidences
    for b in response["Blocks"]:
        if b.get("BlockType") == "KEY_VALUE_SET":
            b["Confidence"] = 88.0
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.ANIMAL)
    assert abs(result.fields[0].confidence - 0.88) < 0.01
    print("✓ confidence: 88.0 → 0.88")


def test_no_matches_yields_warning():
    """If nothing in the form matches our schema, surface a clear warning."""
    response = _fake_textract_response([
        ("Astrological Sign", "Taurus"),
        ("Favorite Color", "Blue"),
    ])
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.ANIMAL)
    assert result.fields == []
    assert result.overall_confidence == 0.0
    assert any("No expected fields matched" in w for w in result.warnings)
    print("✓ no matches → empty fields + clear warning")


def test_raw_text_assembled_from_lines():
    response = _fake_textract_response([("Item", "Hay"), ("Quantity", "100")])
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.INVENTORY_DELIVERY)
    assert "Item Hay" in result.raw_text
    assert "Quantity 100" in result.raw_text
    print("✓ raw_text dump assembled from LINE blocks")


def test_engine_name_is_textract():
    response = _fake_textract_response([("Tag", "A1")])
    engine, _ = _make_engine(response)
    result = engine.extract(b"x", "image/png", DocumentType.ANIMAL)
    assert result.engine_name == "textract"
    print("✓ engine_name is 'textract'")


def main():
    test_slug_normalization()
    test_inventory_delivery_basic_extraction()
    test_synonyms_collapse_variants()
    test_sex_normalization()
    test_date_normalization_multiple_formats()
    test_currency_stripped_from_price()
    test_bool_for_alive_at_birth()
    test_confidence_converted_from_percent()
    test_no_matches_yields_warning()
    test_raw_text_assembled_from_lines()
    test_engine_name_is_textract()
    print()
    print("ALL TEXTRACT TESTS PASSED ✓")


if __name__ == "__main__":
    main()
