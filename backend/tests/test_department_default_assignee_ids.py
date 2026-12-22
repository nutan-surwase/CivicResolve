import csv
from pathlib import Path

import agentic


def test_all_departments_have_unique_demo_assignee_ids():
    path = Path(agentic.DATA) / "department_directory.csv"
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 20
    ids = [row["default_assignee_id"] for row in rows]
    assert all(ids)
    assert len(ids) == len(set(ids))
    assert all(value.startswith("OFF-D") and value.endswith("-001") for value in ids)
    assert all("synthetic demo account ID" in row["notes"] for row in rows)


def test_category_assignees_match_department_directory():
    data = Path(agentic.DATA)
    with (data / "department_directory.csv").open(encoding="utf-8-sig", newline="") as f:
        departments = {r["department_id"]: r["default_assignee_id"] for r in csv.DictReader(f)}
    with (data / "grievance_category_master.csv").open(encoding="utf-8-sig", newline="") as f:
        categories = list(csv.DictReader(f))
    for row in categories:
        department_id = row.get("responsible_department_id", "")
        if department_id in departments:
            assert row["default_assignee"] == departments[department_id]


def test_store_uses_department_assignee_id_as_fallback(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    with (data / "department_directory.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["department_id", "department_name", "default_assignee_id"])
        writer.writeheader()
        writer.writerow({"department_id": "D002", "department_name": "Water Department", "default_assignee_id": "OFF-D002-001"})
    with (data / "grievance_category_master.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["category_id", "category_name", "responsible_department_id", "sla_days", "sensitive", "identity_hiding", "auto_resolution"])
        writer.writeheader()
        writer.writerow({"category_id": "WATER", "category_name": "Water Supply", "responsible_department_id": "D002", "sla_days": "3", "sensitive": "false", "identity_hiding": "false", "auto_resolution": "true"})
    monkeypatch.setattr(agentic, "DATA", str(data))
    store = agentic.Store()
    store.load()
    assert store.cats["WATER"]["default_assignee"] == "OFF-D002-001"
