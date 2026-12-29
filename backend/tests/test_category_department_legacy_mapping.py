import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'

def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def test_category_master_has_no_legacy_department_ids():
    rows = read_csv(DATA / 'grievance_category_master.csv')
    ids = {r['responsible_department_id'].strip() for r in rows}
    assert 'D01' not in ids
    assert 'D04' not in ids
    assert len(rows) == 38

def test_legacy_category_department_aliases_resolve_to_canonical_ids():
    aliases = {r['legacy_department_id']: r['canonical_department_id']
               for r in read_csv(DATA / 'department_id_aliases.csv')}
    assert aliases['D01'] == 'D002'
    assert aliases['D04'] == 'D001'
    departments = {r['department_id'] for r in read_csv(DATA / 'department_directory.csv')}
    assert aliases['D01'] in departments
    assert aliases['D04'] in departments

def test_category_department_references_are_valid():
    rows = read_csv(DATA / 'grievance_category_master.csv')
    departments = {r['department_id'] for r in read_csv(DATA / 'department_directory.csv')}
    for row in rows:
        dept_id = row['responsible_department_id'].strip()
        if dept_id:
            assert dept_id in departments, (row['category_id'], dept_id)
