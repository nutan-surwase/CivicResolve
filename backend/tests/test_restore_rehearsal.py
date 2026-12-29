import json

import pytest

from backend.restore_rehearsal import (
    FORMAT, RestoreEvidenceError, validate_restore_evidence,
    validate_restore_evidence_file,
)


def evidence():
    return {
        "format": FORMAT,
        "source_environment": "production-backup",
        "restore_environment": "isolated-restore-test",
        "completed_at": "2026-12-29T10:30:00+05:30",
        "backup_manifest_sha256": "a" * 64,
        "checks": {
            "backup_manifest_verified": True,
            "restore_command_succeeded": True,
            "database_integrity_ok": True,
            "schema_compatibility_ok": True,
            "row_counts_match": True,
            "foreign_key_violations_zero": True,
            "application_smoke_tests_passed": True,
            "rollback_or_disposal_confirmed": True,
        },
        "row_counts": {"grievances": {"source": 12, "restored": 12}},
    }


def test_valid_evidence_returns_summary():
    result = validate_restore_evidence(evidence())
    assert result["valid"] is True
    assert result["tables_reconciled"] == 1
    assert result["checks_passed"] == 8
    assert result["completed_at_utc"] == "2026-12-29T05:00:00Z"


def test_same_environment_is_rejected():
    item = evidence(); item["restore_environment"] = item["source_environment"]
    with pytest.raises(RestoreEvidenceError): validate_restore_evidence(item)


def test_failed_check_is_rejected():
    item = evidence(); item["checks"]["database_integrity_ok"] = False
    with pytest.raises(RestoreEvidenceError): validate_restore_evidence(item)


def test_row_count_mismatch_is_rejected():
    item = evidence(); item["row_counts"]["grievances"]["restored"] = 11
    with pytest.raises(RestoreEvidenceError): validate_restore_evidence(item)


def test_boolean_row_count_is_rejected():
    item = evidence(); item["row_counts"]["grievances"]["source"] = True
    with pytest.raises(RestoreEvidenceError): validate_restore_evidence(item)


def test_naive_timestamp_is_rejected():
    item = evidence(); item["completed_at"] = "2026-12-29T10:30:00"
    with pytest.raises(RestoreEvidenceError): validate_restore_evidence(item)


def test_bad_digest_is_rejected():
    item = evidence(); item["backup_manifest_sha256"] = "A" * 64
    with pytest.raises(RestoreEvidenceError): validate_restore_evidence(item)


def test_invalid_json_file_is_rejected(tmp_path):
    path = tmp_path / "evidence.json"; path.write_text("{bad", encoding="utf-8")
    with pytest.raises(RestoreEvidenceError): validate_restore_evidence_file(path)


def test_valid_json_file_is_accepted(tmp_path):
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(evidence()), encoding="utf-8")
    assert validate_restore_evidence_file(path)["valid"] is True


def test_empty_row_counts_are_rejected():
    item = evidence(); item["row_counts"] = {}
    with pytest.raises(RestoreEvidenceError): validate_restore_evidence(item)
