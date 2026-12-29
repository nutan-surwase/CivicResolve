#!/usr/bin/env python3
"""Produce a privacy-safe structural inventory of a SQLite database for migration planning.

No table records or cell values are read or emitted. The report contains schema metadata only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any


def inspect_schema(source: Path) -> dict[str, Any]:
    source = source.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"SQLite source database not found: {source}")
    uri = f"file:{source.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=30) as conn:
        conn.row_factory = sqlite3.Row
        integrity = [row[0] for row in conn.execute("PRAGMA integrity_check").fetchall()]
        if integrity != ["ok"]:
            raise RuntimeError("SQLite integrity_check did not return ok")
        tables: list[dict[str, Any]] = []
        objects = conn.execute(
            "SELECT type, name, tbl_name, COALESCE(sql,'') AS sql "
            "FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' "
            "ORDER BY type, name"
        ).fetchall()
        for obj in objects:
            if obj["type"] != "table":
                continue
            table = obj["name"]
            quoted = '"' + table.replace('"', '""') + '"'
            columns = []
            for col in conn.execute(f"PRAGMA table_xinfo({quoted})").fetchall():
                columns.append({
                    "name": col["name"],
                    "declared_type": col["type"],
                    "not_null": bool(col["notnull"]),
                    "default_sql": col["dflt_value"],
                    "primary_key_position": int(col["pk"]),
                    "hidden": int(col["hidden"]),
                })
            indexes = []
            for idx in conn.execute(f"PRAGMA index_list({quoted})").fetchall():
                idx_name = idx["name"]
                idx_quoted = '"' + idx_name.replace('"', '""') + '"'
                indexes.append({
                    "name": idx_name,
                    "unique": bool(idx["unique"]),
                    "origin": idx["origin"],
                    "partial": bool(idx["partial"]),
                    "columns": [r["name"] for r in conn.execute(f"PRAGMA index_info({idx_quoted})").fetchall()],
                })
            foreign_keys = [dict(row) for row in conn.execute(f"PRAGMA foreign_key_list({quoted})").fetchall()]
            tables.append({
                "name": table,
                "columns": columns,
                "indexes": indexes,
                "foreign_keys": foreign_keys,
                "has_autoincrement": "AUTOINCREMENT" in (obj["sql"] or "").upper(),
                "ddl_sha256": hashlib.sha256((obj["sql"] or "").encode()).hexdigest(),
            })
        schema_material = "\n".join("\x1f".join(str(v) for v in row) for row in objects)
        return {
            "format_version": 1,
            "source_filename": source.name,
            "integrity_check": "ok",
            "table_count": len(tables),
            "view_count": sum(1 for row in objects if row["type"] == "view"),
            "trigger_count": sum(1 for row in objects if row["type"] == "trigger"),
            "index_count": sum(1 for row in objects if row["type"] == "index"),
            "schema_sha256": hashlib.sha256(schema_material.encode()).hexdigest(),
            "tables": tables,
            "privacy": "Schema metadata only; no application records or cell values included.",
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=os.getenv("CIVICRESOLVE_DB_PATH", "grievance.db"))
    parser.add_argument("--output", required=True, help="New JSON report path; existing files are never overwritten")
    args = parser.parse_args()
    output = Path(args.output).expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing report: {output}")
    report = inspect_schema(Path(args.source))
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name(f".{output.name}.tmp")
    try:
        with temp.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.link(temp, output)
    finally:
        if temp.exists():
            temp.unlink()
    print(json.dumps({
        "status": "schema_report_created",
        "report": output.name,
        "tables": report["table_count"],
        "views": report["view_count"],
        "triggers": report["trigger_count"],
        "indexes": report["index_count"],
        "schema_sha256": report["schema_sha256"],
        "contains_records": False,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
