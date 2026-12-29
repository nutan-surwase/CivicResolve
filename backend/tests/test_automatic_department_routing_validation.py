import csv
from pathlib import Path
import agentic

DATA = Path(__file__).parents[1] / "data"

def test_all_category_department_references_exist_in_department_directory():
    agentic.STORE.load()
    departments = {d["id"] for d in agentic.STORE.depts}
    assert agentic.STORE.cats
    assert all(c["dept_id"] in departments for c in agentic.STORE.cats.values())

def test_all_category_departments_have_active_mapping_for_all_listed_talukas():
    agentic.STORE.load()
    active = {(r["department_id"], r["taluka_name"].casefold()) for r in agentic.STORE.dept_taluka_mappings if agentic._bool(r.get("is_active", "true"))}
    with (DATA / "talukas.csv").open(encoding="utf-8-sig") as f:
        talukas = list(csv.DictReader(f))
    for category in agentic.STORE.cats.values():
        for taluka in talukas:
            name = taluka.get("taluka") or taluka.get("taluka_name") or taluka.get("name")
            assert (category["dept_id"], name.casefold()) in active, (category["id"], name)

def test_routing_rejects_unknown_taluka_and_department_mismatch():
    agentic.STORE.load()
    water = next(c for c in agentic.STORE.cats.values() if c["dept_id"] == "D002")
    assert agentic.validate_department_route(water, "Unknown Taluka")["reason"] == "DEPARTMENT_OUTSIDE_TALUKA_JURISDICTION"
    assert agentic.validate_department_route(water, None)["reason"] == "TALUKA_NOT_IDENTIFIED"

def test_routing_accepts_category_department_inside_active_jurisdiction():
    agentic.STORE.load()
    water = next(c for c in agentic.STORE.cats.values() if c["dept_id"] == "D002")
    result = agentic.validate_department_route(water, "Kinwat")
    assert result["valid"] is True
    assert result["department_id"] == "D002"
