import csv
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import agentic
import main


def test_department_directory_contains_all_twenty_uploaded_departments():
    with (Path(__file__).parents[1] / "data" / "department_directory.csv").open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 20
    assert [row["department_id"] for row in rows] == [f"D{i:03d}" for i in range(1, 21)]
    assert all(row["department_name"] and row["service_scope"] for row in rows)


def test_store_loads_full_department_directory_metadata():
    store = agentic.Store()
    store.load()
    assert len(store.depts) == 20
    water = next(row for row in store.depts if row["id"] == "D002")
    assert water["name"] == "Water Supply Department"
    assert water["contact_email"] == "demo-water@example.invalid"
    assert water["mock_webhook_id"] == "MOCK-WEBHOOK-D002"
    assert water["is_real_contact"] is False
    assert "16 sample talukas" in water["jurisdiction_mapping"]


def test_officer_department_auth_accepts_new_directory_department():
    with patch.object(main, "DEMO_OFFICER_ALLOWED_DEPARTMENTS", ",".join(main.DEPARTMENTS)):
        selected = main._officer_department_for_credentials("officer@demo.gov", "Officer@123", "Disaster Management Cell")
    assert selected == "Disaster Management Cell"


def test_all_uploaded_department_names_are_in_officer_allowlist():
    with (Path(__file__).parents[1] / "data" / "department_directory.csv").open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert all(row["department_name"] in main.DEPARTMENTS for row in rows)


def test_all_department_contacts_are_explicitly_demo_only():
    with (Path(__file__).parents[1] / "data" / "department_directory.csv").open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 20
    for row in rows:
        assert row["contact_person_demo"]
        assert row["contact_designation_demo"] == "Department Duty Officer (Demo)"
        assert row["contact_phone_demo"].startswith("00000")
        assert row["contact_status"] == "DEMO_ONLY_NOT_A_REAL_CONTACT"
        assert row["contact_email_demo"].endswith("@example.invalid")
        assert row["is_real_contact"].lower() == "false"


def test_store_loads_demo_officer_contact_fields():
    store = agentic.Store()
    store.load()
    water = next(row for row in store.depts if row["id"] == "D002")
    assert water["contact_person_demo"] == "Water Supply Officer 002"
    assert water["contact_designation_demo"] == "Department Duty Officer (Demo)"
    assert water["contact_phone_demo"] == "00000 00000 (demo placeholder)"
    assert water["contact_status"] == "DEMO_ONLY_NOT_A_REAL_CONTACT"
