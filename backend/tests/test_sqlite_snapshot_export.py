import json
import sqlite3
from pathlib import Path

import pytest

from tools.export_sqlite_snapshot import export_snapshot


def make_db(path: Path):
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE citizens(id INTEGER PRIMARY KEY, full_name TEXT NOT NULL)")
        conn.execute("INSERT INTO citizens(full_name) VALUES (?)", ("Private Test Citizen",))
        conn.execute("CREATE TABLE grievances(id TEXT PRIMARY KEY, description TEXT)")
        conn.execute("INSERT INTO grievances VALUES (?, ?)", ("CR-TEST-1", "Test complaint"))


def test_export_creates_consistent_private_snapshot_and_manifest(tmp_path):
    source = tmp_path / "source.db"
    destination = tmp_path / "backup" / "snapshot.db"
    make_db(source)

    manifest = export_snapshot(source, destination)

    assert destination.exists()
    assert manifest["integrity_check"] == "ok"
    assert manifest["foreign_key_violations"] == 0
    assert manifest["tables"]["citizens"]["row_count"] == 1
    assert manifest["tables"]["grievances"]["row_count"] == 1
    assert len(manifest["snapshot_sha256"]) == 64
    assert destination.stat().st_mode & 0o077 == 0
    saved_manifest = json.loads(destination.with_suffix(".db.manifest.json").read_text())
    assert saved_manifest["schema_sha256"] == manifest["schema_sha256"]
    with sqlite3.connect(destination) as conn:
        assert conn.execute("SELECT full_name FROM citizens").fetchone()[0] == "Private Test Citizen"


def test_export_refuses_to_overwrite_existing_snapshot(tmp_path):
    source = tmp_path / "source.db"
    destination = tmp_path / "snapshot.db"
    make_db(source)
    destination.write_bytes(b"keep me")
    with pytest.raises(FileExistsError):
        export_snapshot(source, destination)
    assert destination.read_bytes() == b"keep me"


def test_export_refuses_source_as_destination(tmp_path):
    source = tmp_path / "source.db"
    make_db(source)
    with pytest.raises(ValueError):
        export_snapshot(source, source)
