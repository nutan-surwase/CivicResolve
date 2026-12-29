import csv
from pathlib import Path
import agentic

DATA = Path(__file__).parents[1] / "data"

def read_csv(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def test_contact_channel_master_covers_all_20_canonical_departments():
    departments = {r["department_id"] for r in read_csv("department_directory.csv")}
    rows = read_csv("contact_channels.csv")
    assert len(rows) == 20
    assert {r["department_id"] for r in rows} == departments
    assert all(r["contact_channel"].strip() and r["webhook_url"].startswith("https://example.invalid/") for r in rows)
    assert all(r["is_demo"].lower() == "true" for r in rows)

def test_all_eight_legacy_references_are_documented_in_contact_channel_master():
    rows = read_csv("contact_channels.csv")
    aliases = {a for r in rows for a in r["legacy_department_ids"].split(";") if a}
    assert aliases == {f"D{i:02d}" for i in range(1, 9)}

def test_contact_channel_loader_normalizes_legacy_ids_and_configures_every_department():
    agentic.STORE.load()
    assert len(agentic.STORE.channels) == 20
    assert all(d.get("contact_channel_configured") for d in agentic.STORE.depts)
    by_id = {d["id"]: d for d in agentic.STORE.depts}
    assert by_id["D002"]["channel"] == "MOCK_EMAIL"
    assert by_id["D005"]["channel"] == "MOCK_EMAIL"
    assert by_id["D003"]["channel"] == "MOCK_WHATSAPP"
    assert by_id["D001"]["channel"] == "MOCK_EMAIL"
    assert by_id["D020"]["channel"] == "HUMAN_QUEUE"
    assert by_id["D004"]["channel"] == "MOCK_EMAIL"
    assert by_id["D011"]["channel"] == "MOCK_EMAIL"

