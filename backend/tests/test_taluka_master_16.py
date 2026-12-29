import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
EXPECTED = [
    "Nanded", "Ardhapur", "Mudkhed", "Bhokar", "Biloli", "Degloor",
    "Kandhar", "Loha", "Naigaon", "Hadgaon", "Kinwat", "Mahur",
    "Dharmabad", "Umri", "Himayatnagar", "Mukhed",
]

def test_taluka_master_has_all_16_sample_nanded_talukas():
    with (DATA / "talukas.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 16
    assert [row["taluka_name"] for row in rows] == EXPECTED
    assert [row["taluka_id"] for row in rows] == [f"T{i:03d}" for i in range(1, 17)]
    assert {row["district"] for row in rows} == {"Nanded"}
    assert len({row["taluka_name"].casefold() for row in rows}) == 16

def test_department_jurisdiction_mappings_use_the_16_taluka_master():
    with (DATA / "department_directory.csv").open(encoding="utf-8-sig", newline="") as f:
        departments = list(csv.DictReader(f))
    expected_text = "; ".join(EXPECTED)
    for department in departments:
        mapping = department.get("jurisdiction_mapping", "")
        assert all(name in mapping for name in EXPECTED), department["department_id"]
        assert "Demo Taluka" not in mapping
