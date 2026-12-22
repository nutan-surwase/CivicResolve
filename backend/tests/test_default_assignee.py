import csv

import agentic


def test_official_category_default_assignee_is_not_mistaken_for_department(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    with (data / "department_directory.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["department_id", "department_name", "service_scope", "taluka", "default_assignee"])
        writer.writeheader()
        writer.writerow({"department_id": "D002", "department_name": "Water Department", "service_scope": "Water", "taluka": "Demo Taluka", "default_assignee": "Officer-W01"})
    with (data / "grievance_category_master.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["category_id", "category_name", "responsible_department_id", "default_assignee", "sla_days", "sensitive", "identity_hiding", "auto_resolution"])
        writer.writeheader()
        writer.writerow({"category_id": "WATER", "category_name": "Water Supply", "responsible_department_id": "D002", "default_assignee": "Officer-W02", "sla_days": "3", "sensitive": "false", "identity_hiding": "false", "auto_resolution": "true"})
    monkeypatch.setattr(agentic, "DATA", str(data))
    store = agentic.Store()
    store.load()
    assert store.cats["WATER"]["dept"] == "Water Department"
    assert store.cats["WATER"]["dept_id"] == "D002"
    assert store.cats["WATER"]["default_assignee"] == "Officer-W02"


def test_department_directory_assignee_is_used_as_fallback(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    with (data / "department_directory.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["department_id", "department_name", "default_assignee"])
        writer.writeheader()
        writer.writerow({"department_id": "D002", "department_name": "Water Department", "default_assignee": "Officer-W01"})
    with (data / "grievance_category_master.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["category_id", "category_name", "responsible_department_id", "sla_days", "sensitive", "identity_hiding", "auto_resolution"])
        writer.writeheader()
        writer.writerow({"category_id": "WATER", "category_name": "Water Supply", "responsible_department_id": "D002", "sla_days": "3", "sensitive": "false", "identity_hiding": "false", "auto_resolution": "true"})
    monkeypatch.setattr(agentic, "DATA", str(data))
    store = agentic.Store()
    store.load()
    assert store.cats["WATER"]["default_assignee"] == "Officer-W01"
