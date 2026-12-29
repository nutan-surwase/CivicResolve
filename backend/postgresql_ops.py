"""Executable PostgreSQL backup/restore rehearsal helpers.

This tool operates only on explicitly supplied PostgreSQL URLs. Restore targets
must be empty and must use a different database name from the source. It never
uses --clean/--if-exists and never drops or truncates target objects.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import hmac
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import inspect, text

from database import build_engine, normalize_database_url
from restore_rehearsal import FORMAT, REQUIRED_CHECKS, validate_restore_evidence


def _database_identity(url: str) -> tuple[str, str, int | None]:
    parsed = urlsplit(normalize_database_url(url))
    return parsed.hostname or "", parsed.path.strip("/"), parsed.port


def _run(command: list[str], *, env: dict[str, str] | None = None) -> None:
    try:
        subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, env=env)
    except FileNotFoundError as exc:
        raise RuntimeError(f"Required PostgreSQL utility not found: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        # Never surface command arguments or stderr because they may contain credentials.
        raise RuntimeError(f"{command[0]} failed with exit code {exc.returncode}.") from exc


def _pg_env(url: str) -> dict[str, str]:
    parsed = urlsplit(normalize_database_url(url))
    env = os.environ.copy()
    if parsed.password is not None:
        env["PGPASSWORD"] = parsed.password
    if parsed.username:
        env["PGUSER"] = parsed.username
    if parsed.hostname:
        env["PGHOST"] = parsed.hostname
    if parsed.port:
        env["PGPORT"] = str(parsed.port)
    if parsed.query:
        # pg_dump/pg_restore receive only supported connection options via libpq env.
        for key, value in __import__("urllib.parse", fromlist=["parse_qsl"]).parse_qsl(parsed.query):
            if key == "sslmode":
                env["PGSSLMODE"] = value
    return env


def _database_name(url: str) -> str:
    return _database_identity(url)[1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _table_counts(engine) -> dict[str, int]:
    inspector = inspect(engine)
    names = inspector.get_table_names(schema="public")
    result: dict[str, int] = {}
    with engine.connect() as conn:
        for name in sorted(names):
            # Table names are obtained from the PostgreSQL catalog and quoted by the dialect.
            quoted = engine.dialect.identifier_preparer.quote(name)
            result[name] = int(conn.execute(text(f"SELECT COUNT(*) FROM public.{quoted}")).scalar_one())
    return result


def create_backup(source_url: str, output: Path) -> dict:
    if shutil.which("pg_dump") is None:
        raise RuntimeError("pg_dump is not installed or not available on PATH.")
    output = output.expanduser().resolve()
    manifest_path = output.with_suffix(output.suffix + ".manifest.json")
    if output.exists() or manifest_path.exists():
        raise RuntimeError("Backup or manifest output already exists; choose a new path to avoid overwriting evidence.")
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        _run(["pg_dump", "--format=custom", "--no-owner", "--no-privileges", "--file", str(output),
              "--dbname", _database_name(source_url)], env=_pg_env(source_url))
        digest = _sha256(output)
        manifest = {"format": "civicresolve-postgresql-backup-v1", "created_at": datetime.now(timezone.utc).isoformat(),
                    "file": output.name, "size_bytes": output.stat().st_size, "sha256": digest}
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except Exception:
        output.unlink(missing_ok=True)
        manifest_path.unlink(missing_ok=True)
        raise
    return {"backup": str(output), "manifest": str(manifest_path), "sha256": digest,
            "size_bytes": output.stat().st_size}


def restore_rehearsal(source_url: str, target_url: str, backup: Path, evidence_path: Path, *,
                      application_smoke_confirmed: bool = False,
                      rollback_disposal_confirmed: bool = False) -> dict:
    if shutil.which("pg_restore") is None:
        raise RuntimeError("pg_restore is not installed or not available on PATH.")
    if _database_identity(source_url) == _database_identity(target_url):
        raise RuntimeError("Source and restore target must be different PostgreSQL databases.")
    backup = backup.expanduser().resolve()
    if not backup.is_file():
        raise RuntimeError("Backup file does not exist.")
    manifest_path = backup.with_suffix(backup.suffix + ".manifest.json")
    if not manifest_path.is_file():
        raise RuntimeError("Backup manifest is missing; create the backup with this tool first.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Backup manifest is unreadable.") from exc
    actual_digest = _sha256(backup)
    if manifest.get("format") != "civicresolve-postgresql-backup-v1" or not hmac.compare_digest(str(manifest.get("sha256", "")), actual_digest):
        raise RuntimeError("Backup manifest does not match the backup file.")
    source_engine = build_engine(source_url)
    target_engine = build_engine(target_url)
    try:
        source_counts = _table_counts(source_engine)
        target_tables = inspect(target_engine).get_table_names(schema="public")
        if target_tables:
            raise RuntimeError("Restore target is not empty; refusing to overwrite existing tables.")
        _run(["pg_restore", "--exit-on-error", "--no-owner", "--no-privileges", "--dbname",
              _database_name(target_url), str(backup)], env=_pg_env(target_url))
        target_counts = _table_counts(target_engine)
        if source_counts != target_counts:
            raise RuntimeError("Source and restored table row counts differ; rehearsal failed.")
        with target_engine.connect() as conn:
            conn.execute(text("SELECT 1")).scalar_one()
            invalid_constraints = conn.execute(text("""SELECT COUNT(*) FROM pg_constraint
                WHERE contype = 'f' AND convalidated = false""")).scalar_one()
            if int(invalid_constraints):
                raise RuntimeError("Restored database contains unvalidated foreign-key constraints.")
        checks = {
            "backup_manifest_verified": True,
            "restore_command_succeeded": True,
            "database_integrity_ok": True,
            "schema_compatibility_ok": set(source_counts) == set(target_counts),
            "row_counts_match": source_counts == target_counts,
            "foreign_key_violations_zero": int(invalid_constraints) == 0,
            "application_smoke_tests_passed": bool(application_smoke_confirmed),
            "rollback_or_disposal_confirmed": bool(rollback_disposal_confirmed),
        }
        record = {"format": FORMAT, "source_environment": _database_identity(source_url)[1],
                  "restore_environment": _database_identity(target_url)[1],
                  "completed_at": datetime.now(timezone.utc).isoformat(), "backup_manifest_sha256": _sha256(backup),
                  "checks": checks,
                  "row_counts": {name: {"source": count, "restored": target_counts[name]}
                                 for name, count in source_counts.items()}}
        evidence_path = evidence_path.expanduser().resolve()
        if evidence_path.exists():
            raise RuntimeError("Evidence output already exists; refusing to overwrite it.")
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        if not all(checks.values()):
            return {"valid": False, "evidence": str(evidence_path), "checks": checks,
                    "note": "Database restore and reconciliation ran, but operator-confirmed application smoke and/or disposal checks remain incomplete."}
        validated = validate_restore_evidence(record)
        return {"valid": True, "evidence": str(evidence_path), **validated}
    finally:
        source_engine.dispose()
        target_engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CivicResolve PostgreSQL backup and isolated restore rehearsal")
    sub = parser.add_subparsers(dest="command", required=True)
    backup = sub.add_parser("backup")
    backup.add_argument("--source-url-env", default="CIVICRESOLVE_POSTGRES_SOURCE_URL")
    backup.add_argument("--output", type=Path, required=True)
    rehearsal = sub.add_parser("restore-rehearsal")
    rehearsal.add_argument("--source-url-env", default="CIVICRESOLVE_POSTGRES_SOURCE_URL")
    rehearsal.add_argument("--target-url-env", default="CIVICRESOLVE_POSTGRES_RESTORE_URL")
    rehearsal.add_argument("--backup", type=Path, required=True)
    rehearsal.add_argument("--evidence", type=Path, required=True)
    rehearsal.add_argument("--confirm-application-smoke-tests", action="store_true",
                           help="confirm that the application was tested against the restored database")
    rehearsal.add_argument("--confirm-rollback-or-disposal", action="store_true",
                           help="confirm that the isolated restore target was safely disposed or retained per policy")
    args = parser.parse_args(argv)
    source_url = os.environ.get(args.source_url_env, "").strip()
    if not source_url:
        parser.error(f"Set environment variable {args.source_url_env}.")
    try:
        if args.command == "backup":
            result = create_backup(source_url, args.output)
        else:
            target_url = os.environ.get(args.target_url_env, "").strip()
            if not target_url:
                parser.error(f"Set environment variable {args.target_url_env}.")
            result = restore_rehearsal(source_url, target_url, args.backup, args.evidence,
                                       application_smoke_confirmed=args.confirm_application_smoke_tests,
                                       rollback_disposal_confirmed=args.confirm_rollback_or_disposal)
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print(f"Operation failed safely: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
