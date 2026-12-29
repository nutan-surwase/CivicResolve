"""Validate operator-recorded PostgreSQL restore rehearsal evidence.

This module validates evidence only. It does not connect to a database, run
pg_dump/pg_restore, or independently prove that an operator's assertions are true.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


FORMAT = "civicresolve-postgresql-restore-evidence-v1"
REQUIRED_CHECKS = (
    "backup_manifest_verified",
    "restore_command_succeeded",
    "database_integrity_ok",
    "schema_compatibility_ok",
    "row_counts_match",
    "foreign_key_violations_zero",
    "application_smoke_tests_passed",
    "rollback_or_disposal_confirmed",
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class RestoreEvidenceError(ValueError):
    """Raised when restore rehearsal evidence is incomplete or invalid."""


def validate_restore_evidence(record: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(record, Mapping):
        raise RestoreEvidenceError("Evidence must be a JSON object.")
    if record.get("format") != FORMAT:
        raise RestoreEvidenceError("Unsupported restore evidence format.")

    source = record.get("source_environment")
    restored = record.get("restore_environment")
    if not isinstance(source, str) or not source.strip() or not isinstance(restored, str) or not restored.strip():
        raise RestoreEvidenceError("Source and restore environments must be non-empty strings.")
    if source.strip() == restored.strip():
        raise RestoreEvidenceError("Restore environment must be isolated from the source environment.")

    completed = record.get("completed_at")
    if not isinstance(completed, str) or not completed.strip():
        raise RestoreEvidenceError("completed_at must be a timezone-aware ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(completed.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise RestoreEvidenceError("completed_at must be a valid ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise RestoreEvidenceError("completed_at must include a timezone offset.")

    digest = record.get("backup_manifest_sha256")
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise RestoreEvidenceError("backup_manifest_sha256 must be 64 lowercase hexadecimal characters.")

    checks = record.get("checks")
    if not isinstance(checks, Mapping):
        raise RestoreEvidenceError("checks must be an object containing all required checks.")
    failed = [name for name in REQUIRED_CHECKS if checks.get(name) is not True]
    if failed:
        raise RestoreEvidenceError("Required restore checks are missing or not true: " + ", ".join(failed))

    counts = record.get("row_counts")
    if not isinstance(counts, Mapping) or not counts:
        raise RestoreEvidenceError("row_counts must contain at least one table reconciliation.")
    for table, pair in counts.items():
        if not isinstance(table, str) or not table.strip() or not isinstance(pair, Mapping):
            raise RestoreEvidenceError("Each row_counts entry must map a table name to source/restored counts.")
        source_count, restored_count = pair.get("source"), pair.get("restored")
        if (type(source_count) is not int or type(restored_count) is not int
                or source_count < 0 or restored_count < 0):
            raise RestoreEvidenceError("Row counts must be non-negative integers (booleans are not accepted).")
        if source_count != restored_count:
            raise RestoreEvidenceError(f"Row counts do not match for table: {table}.")

    return {
        "valid": True,
        "source_environment": source.strip(),
        "restore_environment": restored.strip(),
        "tables_reconciled": len(counts),
        "checks_passed": len(REQUIRED_CHECKS),
        "completed_at_utc": parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def validate_restore_evidence_file(path: str | Path) -> dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RestoreEvidenceError("Restore evidence file cannot be read as valid JSON.") from exc
    return validate_restore_evidence(payload)
