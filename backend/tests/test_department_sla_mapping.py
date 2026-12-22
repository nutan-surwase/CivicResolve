import csv
from pathlib import Path
import agentic

DATA = Path(__file__).parents[1] / "data"

def read_csv(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def test_legacy_department_aliases_resolve_to_canonical_directory_ids():
    aliases = read_csv("department_id_aliases.csv")
    departments = {r["department_id"] for r in read_csv("department_directory.csv")}
    assert len(aliases) == 8
    assert {r["legacy_department_id"] for r in aliases} == {f"D{i:02d}" for i in range(1, 9)}
    assert all(r["canonical_department_id"] in departments for r in aliases)

def test_department_sla_master_covers_all_departments_and_valid_days():
    rows = read_csv("department_slas.csv")
    departments = {r["department_id"] for r in read_csv("department_directory.csv")}
    defaults = [r for r in rows if not r["category_id"]]
    assert {r["department_id"] for r in defaults} == departments
    assert len(defaults) == 20
    assert all(float(r["sla_days"]) > 0 for r in rows)

def test_category_sla_overrides_department_fallback_without_being_lost():
    agentic.STORE.load()
    categories = read_csv("grievance_category_master.csv")
    for row in categories:
        cid = row["category_id"]
        if cid:
            assert agentic.STORE.cats[cid]["sla"] == float(row["sla_days"])

def test_no_retired_two_digit_department_ids_remain_in_core_masters():
    for filename, field in [("department_slas.csv", "department_id"),
                            ("grievance_category_master.csv", "responsible_department_id"),
                            ("department_taluka_mapping.csv", "department_id")]:
        for row in read_csv(filename):
            value = (row.get(field) or "").strip()
            assert value not in {f"D{i:02d}" for i in range(1, 9)}

def test_legacy_id_is_normalized_when_loading_category_and_sla_rows(tmp_path, monkeypatch):
    import shutil
    copied = tmp_path / "data"
    shutil.copytree(DATA, copied)
    category_path = copied / "grievance_category_master.csv"
    text = category_path.read_text(encoding="utf-8-sig")
    text = text.replace("C003,Water Supply,", "C003,Water Supply,", 1)
    # Change the C003 department reference to the retired D01 alias.
    lines = text.splitlines()
    header = lines[0].split(",")
    dept_col = header.index("responsible_department_id")
    cells = lines[1].split(",")
    cells[dept_col] = "D01"
    lines[1] = ",".join(cells)
    category_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sla_path = copied / "department_slas.csv"
    sla_path.write_text(sla_path.read_text(encoding="utf-8-sig").replace("D002,Water Supply Department,3,,", "D01,Water Supply Department,3,,", 1), encoding="utf-8")
    monkeypatch.setattr(agentic, "DATA", str(copied))
    store = agentic.Store(); store.load()
    assert store.cats["C003"]["dept_id"] == "D002"
    assert store.cats["C003"]["sla"] == 3.0
