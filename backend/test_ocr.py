"""Test the OCR endpoints end-to-end with the mock engine."""
from fastapi.testclient import TestClient
from app.main import app
from app.db.seed import seed


def get_token(c: TestClient) -> dict:
    r = c.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "changeme123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_document_types_lists_all(c, h):
    r = c.get("/api/v1/ocr/document-types", headers=h)
    assert r.status_code == 200
    body = r.json()
    types = {t["key"] for t in body["types"]}
    expected = {"animal", "birth", "death", "transaction", "milking",
                "inventory_delivery", "inventory_item"}
    assert types == expected, f"got {types}"
    assert body["engine"] == "mock"
    assert body["low_confidence_threshold"] == 0.80
    print(f"✓ /document-types returns all 7 types, engine=mock")


def test_scan_inventory_delivery(c, h):
    """Most important case — delivery receipts were the original requirement."""
    r = c.post(
        "/api/v1/ocr/scan",
        headers=h,
        data={"document_type": "inventory_delivery"},
        files={"file": ("receipt.pdf", b"fake pdf bytes for delivery", "application/pdf")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "scan_id" in body
    assert body["document_type"] == "inventory_delivery"
    assert body["engine_name"] == "mock"
    field_names = {f["field_name"] for f in body["fields"]}
    assert "item_name" in field_names
    assert "quantity" in field_names
    assert "unit" in field_names
    # Every field has a confidence and low_confidence flag
    for f in body["fields"]:
        assert "confidence" in f
        assert "low_confidence" in f
        assert isinstance(f["low_confidence"], bool)
    print(f"✓ scan inventory_delivery → {len(body['fields'])} fields extracted, scan_id={body['scan_id']}")


def test_deterministic_same_file(c, h):
    """Same file content → same OCR result (good for the mock engine)."""
    content = b"deterministic test content xyz"
    r1 = c.post("/api/v1/ocr/scan", headers=h,
                data={"document_type": "animal"},
                files={"file": ("a.png", content, "image/png")})
    r2 = c.post("/api/v1/ocr/scan", headers=h,
                data={"document_type": "animal"},
                files={"file": ("a.png", content, "image/png")})
    v1 = {f["field_name"]: f["value"] for f in r1.json()["fields"]}
    v2 = {f["field_name"]: f["value"] for f in r2.json()["fields"]}
    assert v1 == v2, f"mock OCR should be deterministic; got {v1} vs {v2}"
    print("✓ mock OCR is deterministic for the same file content")


def test_low_confidence_flagged(c, h):
    """Some fields should land in the low-confidence range."""
    # Run several scans; at least one field across all of them should be flagged
    any_low = False
    for i in range(5):
        r = c.post("/api/v1/ocr/scan", headers=h,
                   data={"document_type": "milking"},
                   files={"file": (f"m{i}.png", f"content {i}".encode(), "image/png")})
        for f in r.json()["fields"]:
            if f["low_confidence"]:
                any_low = True
                assert f["confidence"] < 0.80
    assert any_low, "expected at least one low-confidence field across 5 mock scans"
    print("✓ low_confidence flag fires below threshold")


def test_link_scan_to_entity(c, h):
    """After saving the form, frontend posts the link."""
    r = c.post("/api/v1/ocr/scan", headers=h,
               data={"document_type": "animal"},
               files={"file": ("a.png", b"x", "image/png")})
    scan_id = r.json()["scan_id"]

    r = c.post(f"/api/v1/ocr/scans/{scan_id}/link", headers=h,
               data={"entity_type": "animal", "entity_id": 42})
    assert r.status_code == 204

    r = c.get(f"/api/v1/ocr/scans?entity_type=animal&entity_id=42", headers=h)
    body = r.json()
    assert len(body) == 1
    assert body[0]["id"] == scan_id
    assert body[0]["linked_entity_type"] == "animal"
    assert body[0]["linked_entity_id"] == 42
    print("✓ link scan → query by entity returns the scan")


def test_bad_document_type(c, h):
    r = c.post("/api/v1/ocr/scan", headers=h,
               data={"document_type": "passport"},
               files={"file": ("a.png", b"x", "image/png")})
    assert r.status_code == 400
    assert "Allowed" in r.json()["detail"]
    print("✓ unknown document_type → 400 with allowed list")


def test_empty_file_rejected(c, h):
    r = c.post("/api/v1/ocr/scan", headers=h,
               data={"document_type": "animal"},
               files={"file": ("a.png", b"", "image/png")})
    assert r.status_code == 400
    print("✓ empty file → 400")


def test_scans_listed(c, h):
    r = c.get("/api/v1/ocr/scans?limit=5", headers=h)
    assert r.status_code == 200
    assert len(r.json()) > 0
    # Sorted newest-first
    rows = r.json()
    for i in range(len(rows) - 1):
        assert rows[i]["created_at"] >= rows[i+1]["created_at"]
    print(f"✓ /ocr/scans returns {len(rows)} recent scans, sorted desc")


def main():
    seed()
    c = TestClient(app)
    with c:
        h = get_token(c)
        test_document_types_lists_all(c, h)
        test_scan_inventory_delivery(c, h)
        test_deterministic_same_file(c, h)
        test_low_confidence_flagged(c, h)
        test_link_scan_to_entity(c, h)
        test_bad_document_type(c, h)
        test_empty_file_rejected(c, h)
        test_scans_listed(c, h)
    print()
    print("ALL OCR TESTS PASSED ✓")


if __name__ == "__main__":
    main()
