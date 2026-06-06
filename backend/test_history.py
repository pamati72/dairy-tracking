"""Test animal history is captured on every change path."""
import io
import time

import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.db.seed import seed


def get_token(c: TestClient) -> dict:
    r = c.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "changeme123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_initial_create_has_no_history(c, h):
    """Just creating an animal should NOT create a history row (no prior state)."""
    r = c.post("/api/v1/animals", json={"tag_number": "H001", "sex": "female", "status": "active"}, headers=h)
    animal_id = r.json()["id"]
    r = c.get(f"/api/v1/animals/{animal_id}/history", headers=h)
    body = r.json()
    assert body["current"]["tag_number"] == "H001"
    assert body["current"]["status"] == "active"
    assert body["versions"] == [], f"new animal should have no history; got: {body['versions']}"
    print("✓ initial create — no history (current state only)")
    return animal_id


def test_manual_update_creates_history(c, h, animal_id):
    """A PATCH should snapshot the prior state to history."""
    r = c.patch(f"/api/v1/animals/{animal_id}", json={"status": "lactating", "name": "Bessie"}, headers=h)
    assert r.status_code == 200

    r = c.get(f"/api/v1/animals/{animal_id}/history", headers=h)
    body = r.json()
    assert body["current"]["status"] == "lactating"
    assert body["current"]["name"] == "Bessie"

    versions = body["versions"]
    assert len(versions) == 1, f"expected 1 history row; got {len(versions)}"
    v = versions[0]
    assert v["version"] == 1
    assert v["status"] == "active", f"history should show OLD value 'active'; got {v['status']}"
    assert v["name"] is None, f"history should show OLD name (None); got {v['name']}"
    assert v["change_source"] == "manual"
    assert "status" in v["changed_fields"]
    assert "name" in v["changed_fields"]
    print(f"✓ manual update → 1 history row, source=manual, changed={v['changed_fields']}")


def test_sale_creates_history(c, h, animal_id):
    """Selling the animal updates status to 'sold' — captured as source=sale."""
    r = c.post("/api/v1/transactions", json={
        "animal_id": animal_id, "direction": "sale",
        "transaction_date": "2026-05-17", "counterparty": "Buyer", "price": 1500,
    }, headers=h)
    assert r.status_code == 201

    r = c.get(f"/api/v1/animals/{animal_id}/history", headers=h)
    body = r.json()
    assert body["current"]["status"] == "sold"

    versions = body["versions"]
    assert len(versions) == 2  # manual update + sale
    latest_history = versions[0]  # ordered desc, so newest first
    assert latest_history["version"] == 2
    assert latest_history["status"] == "lactating", f"history should show prior 'lactating'; got {latest_history['status']}"
    assert latest_history["change_source"] == "sale"
    assert "status" in latest_history["changed_fields"]
    print(f"✓ sale → source=sale, history shows prior status=lactating")


def test_import_creates_history(c, h):
    """Bulk update via import should snapshot prior state with source=import."""
    # Create animal first
    r = c.post("/api/v1/animals", json={"tag_number": "I001", "sex": "female", "status": "active", "breed": "Jersey"}, headers=h)
    animal_id = r.json()["id"]

    # Now upload a CSV that updates it
    csv = b"tag_number,sex,breed,status\nI001,female,Holstein,lactating\n"
    r = c.post(
        "/api/v1/animals/import/commit", headers=h,
        files={"file": ("u.csv", csv, "text/csv")},
    )
    body = r.json()
    assert body["rows_updated"] == 1, body

    r = c.get(f"/api/v1/animals/{animal_id}/history", headers=h)
    body = r.json()
    assert body["current"]["breed"] == "Holstein"
    assert body["current"]["status"] == "lactating"
    assert len(body["versions"]) == 1
    v = body["versions"][0]
    assert v["breed"] == "Jersey"
    assert v["status"] == "active"
    assert v["change_source"] == "import"
    print(f"✓ import update → source=import, history shows prior breed=Jersey")


def test_death_creates_history(c, h):
    """Recording a death should snapshot prior state with source=death."""
    r = c.post("/api/v1/animals", json={"tag_number": "D001", "sex": "female", "status": "lactating"}, headers=h)
    animal_id = r.json()["id"]

    r = c.post("/api/v1/deaths", json={
        "animal_id": animal_id, "death_date": "2026-05-17",
        "disposition": "natural", "cause": "old age",
    }, headers=h)
    assert r.status_code == 201

    r = c.get(f"/api/v1/animals/{animal_id}/history", headers=h)
    body = r.json()
    assert body["current"]["status"] == "dead"
    assert len(body["versions"]) == 1
    v = body["versions"][0]
    assert v["status"] == "lactating"
    assert v["change_source"] == "death"
    print(f"✓ death → source=death, history shows prior status=lactating")


def test_validity_window(c, h):
    """Each history row's valid_to should chain to the next row's valid_from."""
    r = c.post("/api/v1/animals", json={"tag_number": "V001", "sex": "female", "status": "active"}, headers=h)
    animal_id = r.json()["id"]
    time.sleep(0.1)
    c.patch(f"/api/v1/animals/{animal_id}", json={"status": "lactating"}, headers=h)
    time.sleep(0.1)
    c.patch(f"/api/v1/animals/{animal_id}", json={"status": "dry"}, headers=h)
    time.sleep(0.1)
    c.patch(f"/api/v1/animals/{animal_id}", json={"status": "pregnant"}, headers=h)

    r = c.get(f"/api/v1/animals/{animal_id}/history", headers=h)
    versions = sorted(r.json()["versions"], key=lambda v: v["version"])
    assert len(versions) == 3, f"expected 3 history rows, got {len(versions)}"
    # versions[0] is v1 (oldest): status=active → valid_to is start of v2
    # versions[1] is v2: status=lactating → valid_to is start of v3
    # versions[2] is v3: status=dry → valid_to is "now" (when pregnant was set)
    assert versions[0]["status"] == "active"
    assert versions[1]["status"] == "lactating"
    assert versions[2]["status"] == "dry"
    # Valid_from of v2 must equal valid_to of v1
    assert versions[1]["valid_from"] == versions[0]["valid_to"], (
        f"chain broken: v1.valid_to={versions[0]['valid_to']} v2.valid_from={versions[1]['valid_from']}"
    )
    assert versions[2]["valid_from"] == versions[1]["valid_to"]
    print(f"✓ validity windows chain correctly across 3 updates")


def test_audit_only_change_no_history(c, h):
    """Updating only updated_by_id (no real fields) should NOT create history."""
    r = c.post("/api/v1/animals", json={"tag_number": "A001", "sex": "female", "status": "active"}, headers=h)
    animal_id = r.json()["id"]

    # PATCH with empty body — no real changes, but updated_by_id will be re-set
    r = c.patch(f"/api/v1/animals/{animal_id}", json={}, headers=h)
    assert r.status_code == 200

    r = c.get(f"/api/v1/animals/{animal_id}/history", headers=h)
    versions = r.json()["versions"]
    assert versions == [], f"audit-only update should not create history; got: {versions}"
    print("✓ no-op update creates no history row")


def main():
    seed()
    c = TestClient(app)
    with c:
        h = get_token(c)
        animal_id = test_initial_create_has_no_history(c, h)
        test_manual_update_creates_history(c, h, animal_id)
        test_sale_creates_history(c, h, animal_id)
        test_import_creates_history(c, h)
        test_death_creates_history(c, h)
        test_validity_window(c, h)
        test_audit_only_change_no_history(c, h)
    print()
    print("ALL HISTORY TESTS PASSED ✓")


if __name__ == "__main__":
    main()
