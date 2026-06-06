"""Test the animal import feature against a real Postgres backend."""
import io
import time

import pandas as pd
from fastapi.testclient import TestClient

from app.db.session import Base, engine
import app.models  # noqa: F401
from app.main import app
from app.db.seed import seed


def get_token(c: TestClient) -> dict:
    r = c.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "changeme123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_csv_template_download(c, h):
    r = c.get("/api/v1/animals/import/template", headers=h)
    assert r.status_code == 200
    text = r.content.decode()
    assert "tag_number" in text and "sex" in text
    print("✓ template downloads correctly")


def test_preview_valid_csv(c, h):
    csv = (
        "tag_number,sex,breed,date_of_birth,status\n"
        "B001,female,Holstein,2022-01-15,lactating\n"
        "B002,female,Jersey,2023-03-20,active\n"
        "B003,male,Holstein,2024-07-01,active\n"
    )
    r = c.post(
        "/api/v1/animals/import/preview",
        headers=h,
        files={"file": ("test.csv", csv.encode(), "text/csv")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total_rows"] == 3
    assert body["valid_rows"] == 3
    assert body["rows_with_errors"] == 0
    assert "tag_number" in body["columns_detected"]
    print("✓ preview validates clean CSV (3 valid rows)")


def test_preview_with_errors(c, h):
    csv = (
        "tag_number,sex,date_of_birth\n"
        "B010,female,2022-01-15\n"           # OK
        ",female,2022-01-15\n"                # missing tag
        "B011,banana,2022-01-15\n"            # bad sex
        "B012,male,not-a-date\n"              # bad date
    )
    r = c.post(
        "/api/v1/animals/import/preview",
        headers=h,
        files={"file": ("test.csv", csv.encode(), "text/csv")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total_rows"] == 4
    assert body["valid_rows"] == 1
    assert body["rows_with_errors"] == 3
    # Each error row should have actual error messages
    err_outcomes = [o for o in body["outcomes"] if o["action"] == "error"]
    assert len(err_outcomes) == 3
    for o in err_outcomes:
        assert o["errors"], f"row {o['row_number']} marked error with no error messages"
    print("✓ preview catches missing tag, bad sex, bad date")


def test_sync_commit(c, h):
    csv = (
        "tag_number,sex,breed,status\n"
        "C001,female,Holstein,lactating\n"
        "C002,female,Jersey,active\n"
        "C003,male,Holstein,active\n"
    )
    r = c.post(
        "/api/v1/animals/import/commit",
        headers=h,
        files={"file": ("test.csv", csv.encode(), "text/csv")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rows_created"] == 3
    assert body["rows_updated"] == 0
    assert body["rows_failed"] == 0
    # Verify they actually exist
    r = c.get("/api/v1/animals?search=C00", headers=h)
    assert len(r.json()) == 3
    print("✓ sync commit creates 3 animals")


def test_sync_commit_update_existing(c, h):
    # First import creates C100
    csv1 = "tag_number,sex,breed,status\nC100,female,Holstein,lactating\n"
    r = c.post(
        "/api/v1/animals/import/commit", headers=h,
        files={"file": ("a.csv", csv1.encode(), "text/csv")},
    )
    assert r.json()["rows_created"] == 1

    # Second import with same tag should update, not create
    csv2 = "tag_number,sex,breed,status,name\nC100,female,Jersey,dry,Daisy\n"
    r = c.post(
        "/api/v1/animals/import/commit", headers=h,
        files={"file": ("b.csv", csv2.encode(), "text/csv")},
    )
    body = r.json()
    assert body["rows_created"] == 0, body
    assert body["rows_updated"] == 1, body

    r = c.get("/api/v1/animals?search=C100", headers=h)
    animals = r.json()
    assert len(animals) == 1
    assert animals[0]["breed"] == "Jersey"
    assert animals[0]["status"] == "dry"
    assert animals[0]["name"] == "Daisy"
    print("✓ duplicate tag updates existing animal")


def test_excel_upload(c, h):
    # Generate an xlsx in memory
    df = pd.DataFrame([
        {"Tag #": "E001", "Gender": "Female", "Breed": "Holstein", "Status": "lactating"},
        {"Tag #": "E002", "Gender": "F", "Breed": "Jersey", "Status": "active"},
        {"Tag #": "E003", "Gender": "Male", "Breed": "Angus", "Status": "active"},
    ])
    buf = io.BytesIO()
    df.to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    r = c.post(
        "/api/v1/animals/import/commit",
        headers=h,
        files={"file": ("test.xlsx", buf.getvalue(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rows_created"] == 3, body
    print("✓ Excel upload with synonyms (Tag #, Gender, F) creates 3 animals")


def test_async_job_for_large_file(c, h):
    # Build a CSV with > 500 rows to trigger async path
    rows = ["tag_number,sex,status"]
    for i in range(600):
        rows.append(f"X{i:04d},female,active")
    csv = "\n".join(rows) + "\n"
    r = c.post(
        "/api/v1/animals/import/commit",
        headers=h,
        files={"file": ("big.csv", csv.encode(), "text/csv")},
    )
    assert r.status_code == 200, r.text
    job = r.json()
    assert "status" in job
    assert job["status"] == "pending"
    assert job["filename"] == "big.csv"
    job_id = job["id"]
    print(f"✓ 600-row file enqueued as job #{job_id}, status=pending")

    # Poll until done (worker is running in same process)
    for attempt in range(30):
        time.sleep(0.5)
        r = c.get(f"/api/v1/animals/import/jobs/{job_id}", headers=h)
        assert r.status_code == 200
        job = r.json()
        if job["status"] in ("completed", "failed"):
            break
    assert job["status"] == "completed", job
    assert job["rows_created"] == 600, job
    assert job["rows_failed"] == 0, job
    print(f"✓ background worker completed job: 600 created in {attempt * 0.5:.1f}s")


def test_force_async(c, h):
    # Even a tiny file goes async when force_async=true
    csv = "tag_number,sex\nF001,female\n"
    r = c.post(
        "/api/v1/animals/import/commit",
        headers=h,
        files={"file": ("tiny.csv", csv.encode(), "text/csv")},
        data={"force_async": "true"},
    )
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["status"] == "pending"
    job_id = job["id"]

    for _ in range(20):
        time.sleep(0.3)
        r = c.get(f"/api/v1/animals/import/jobs/{job_id}", headers=h)
        if r.json()["status"] in ("completed", "failed"):
            break
    assert r.json()["status"] == "completed"
    print("✓ force_async=true bypasses sync threshold")


def test_jobs_list(c, h):
    r = c.get("/api/v1/animals/import/jobs", headers=h)
    assert r.status_code == 200
    jobs = r.json()
    assert len(jobs) >= 2
    # Most recent first
    for i in range(len(jobs) - 1):
        assert jobs[i]["created_at"] >= jobs[i+1]["created_at"]
    print(f"✓ jobs list returns {len(jobs)} jobs, sorted desc")


def test_bad_file(c, h):
    # File missing required columns
    csv = "name,breed\nFoo,Holstein\n"
    r = c.post(
        "/api/v1/animals/import/preview",
        headers=h,
        files={"file": ("bad.csv", csv.encode(), "text/csv")},
    )
    body = r.json()
    assert body["file_error"] is not None
    assert "tag_number" in body["file_error"].lower() or "sex" in body["file_error"].lower()
    print(f"✓ missing required columns rejected: {body['file_error']}")


def main():
    Base.metadata.create_all(engine)  # idempotent
    seed()
    c = TestClient(app)
    with c:  # triggers lifespan → starts worker
        h = get_token(c)
        test_csv_template_download(c, h)
        test_preview_valid_csv(c, h)
        test_preview_with_errors(c, h)
        test_sync_commit(c, h)
        test_sync_commit_update_existing(c, h)
        test_excel_upload(c, h)
        test_async_job_for_large_file(c, h)
        test_force_async(c, h)
        test_jobs_list(c, h)
        test_bad_file(c, h)
    print()
    print("ALL IMPORT TESTS PASSED ✓")


if __name__ == "__main__":
    main()
