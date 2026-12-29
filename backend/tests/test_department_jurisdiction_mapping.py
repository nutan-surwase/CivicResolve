import csv
from pathlib import Path
import agentic

DATA = Path(__file__).parents[1] / "data"

def test_normalized_mapping_covers_each_department_and_taluka():
    with (DATA / "department_directory.csv").open(encoding="utf-8-sig") as f: depts = list(csv.DictReader(f))
    with (DATA / "talukas.csv").open(encoding="utf-8-sig") as f: talukas = list(csv.DictReader(f))
    with (DATA / "department_taluka_mapping.csv").open(encoding="utf-8-sig") as f: mappings = list(csv.DictReader(f))
    assert len(mappings) == len(depts) * len(talukas) == 320
    assert len({r["mapping_id"] for r in mappings}) == 320
    assert all(r["department_id"] in {d["department_id"] for d in depts} for r in mappings)
    assert all(r["taluka_id"] in {t["taluka_id"] for t in talukas} for r in mappings)

def test_store_loads_structured_department_taluka_mappings():
    store = agentic.Store(); store.load()
    assert len(store.dept_taluka_mappings) == 320
    assert any(r["department_id"] == "D002" and r["taluka_id"] == "T011" for r in store.dept_taluka_mappings)

def test_department_lookup_uses_structured_taluka_mapping():
    agentic.STORE.load()
    water = agentic.dept_row("Water Supply Department", "Kinwat")
    assert water and water["id"] == "D002"

def test_unknown_taluka_does_not_match_a_department_jurisdiction():
    agentic.STORE.load()
    assert agentic.dept_row("Water Supply Department", "Unknown Taluka") is None
