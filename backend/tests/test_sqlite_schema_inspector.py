import json
import sqlite3
from pathlib import Path

import pytest

from tools.inspect_sqlite_schema import inspect_schema


def build_db(path: Path):
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("CREATE TABLE departments(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE)")
        conn.execute("CREATE TABLE grievances(id TEXT PRIMARY KEY, department_id INTEGER REFERENCES departments(id), details TEXT)")
        conn.execute("CREATE INDEX ix_grievances_department ON grievances(department_id)")
        conn.execute("CREATE VIEW grievance_ids AS SELECT id FROM grievances")
        conn.execute("CREATE TRIGGER grievance_insert AFTER INSERT ON grievances BEGIN SELECT 1; END")
        conn.execute("INSERT INTO departments(name) VALUES ('Private Department Name')")
        conn.execute("INSERT INTO grievances(id, department_id, details) VALUES ('G-1', 1, 'Private complaint text')")


def test_schema_inspector_reports_structure_without_record_values(tmp_path):
    db = tmp_path / "source.db"
    build_db(db)
    report = inspect_schema(db)
    assert report["integrity_check"] == "ok"
    assert report["table_count"] == 2
    assert report["view_count"] == 1
    assert report["trigger_count"] == 1
    dept = next(t for t in report["tables"] if t["name"] == "departments")
    assert dept["has_autoincrement"] is True
    grievance = next(t for t in report["tables"] if t["name"] == "grievances")
    assert grievance["foreign_keys"][0]["table"] == "departments"
    assert "Private Department Name" not in json.dumps(report)
    assert "Private complaint text" not in json.dumps(report)


def test_schema_inspector_rejects_missing_database(tmp_path):
    with pytest.raises(FileNotFoundError):
        inspect_schema(tmp_path / "missing.db")


def test_schema_inspector_rejects_corrupt_database(tmp_path):
    db = tmp_path / "corrupt.db"
    db.write_bytes(b"not a sqlite database")
    with pytest.raises(sqlite3.DatabaseError):
        inspect_schema(db)
