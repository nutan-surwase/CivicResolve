#!/usr/bin/env python3
"""Create a consistent, integrity-checked SQLite snapshot for an approved migration.

This utility never prints row contents or credentials. Keep the generated database
and manifest private: the database may contain citizen personal information.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def export_snapshot(source: Path, destination: Path) -> dict[str, Any]:
    source = source.expanduser().resolve()
    destination = destination.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"SQLite source database not found: {source}")
    if source == destination:
        raise ValueError("Snapshot destination must differ from the source database")
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing snapshot: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    fd, temp_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        # SQLite's backup API captures a consistent snapshot, including committed WAL data.
        source_uri = f"file:{source.as_posix()}?mode=ro"
        with sqlite3.connect(source_uri, uri=True, timeout=30) as src:
            with sqlite3.connect(str(temp_path), timeout=30) as dst:
                src.backup(dst, pages=256, sleep=0.05)
                integrity = [row[0] for row in dst.execute("PRAGMA integrity_check").fetchall()]
                if integrity != ["ok"]:
                    raise RuntimeError("SQLite snapshot integrity check failed")
                fk_issues = dst.execute("PRAGMA foreign_key_check").fetchall()
                if fk_issues:
                    raise RuntimeError(f"SQLite snapshot has {len(fk_issues)} foreign-key violation(s)")
                tables = {}
                names = dst.execute(
                    "SELECT name, sql FROM sqlite_master "
                    "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
                for name, create_sql in names:
                    count = dst.execute(f' SELECT COUNT(*) FROM "{name.replace(chr(34), chr(34)*2)}"').fetchone()[0]
                    tables[name] = {"row_count": int(count), "create_sql_sha256": hashlib.sha256((create_sql or "").encode()).hexdigest()}
                schema_rows = dst.execute(
                    "SELECT type, name, tbl_name, COALESCE(sql,'') FROM sqlite_master "
                    "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
                ).fetchall()
                schema_material = "\n".join("\x1f".join(map(str, row)) for row in schema_rows)
                schema_hash = hashlib.sha256(schema_material.encode()).hexdigest()
                sqlite_version = sqlite3.sqlite_version
        os.chmod(temp_path, 0o600)
        os.replace(temp_path, destination)
        manifest = {
            "format_version": 1,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_filename": source.name,
            "snapshot_filename": destination.name,
            "snapshot_sha256": sha256_file(destination),
            "snapshot_size_bytes": destination.stat().st_size,
            "sqlite_version": sqlite_version,
            "integrity_check": "ok",
            "foreign_key_violations": 0,
            "schema_sha256": schema_hash,
            "tables": tables,
            "contains_personal_data": True,
            "handling": "Keep private; transfer only through an approved encrypted channel.",
        }
        manifest_path = destination.with_suffix(destination.suffix + ".manifest.json")
        manifest_temp = manifest_path.with_suffix(manifest_path.suffix + ".tmp")
        manifest_temp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        os.chmod(manifest_temp, 0o600)
        os.replace(manifest_temp, manifest_path)
        return manifest
    finally:
        if temp_path.exists():
            temp_path.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=os.getenv("CIVICRESOLVE_DB_PATH", "grievance.db"))
    parser.add_argument("--output", required=True, help="New snapshot .db path; existing files are never overwritten")
    args = parser.parse_args()
    manifest = export_snapshot(Path(args.source), Path(args.output))
    print(json.dumps({
        "status": "snapshot_created",
        "snapshot": manifest["snapshot_filename"],
        "manifest": Path(args.output).name + ".manifest.json",
        "tables": len(manifest["tables"]),
        "total_rows": sum(t["row_count"] for t in manifest["tables"].values()),
        "sha256": manifest["snapshot_sha256"],
        "integrity_check": manifest["integrity_check"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
