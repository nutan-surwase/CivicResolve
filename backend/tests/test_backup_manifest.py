import json
import pytest
from backup_manifest import BackupManifestError, create_manifest, verify_manifest


def test_create_and_verify_manifest(tmp_path):
    backup = tmp_path / "db.dump"
    backup.write_bytes(b"postgres backup sample")
    manifest = tmp_path / "backup.sha256.json"
    result = create_manifest([backup], manifest)
    assert result["format"] == "civicresolve-backup-manifest-v1"
    assert verify_manifest(manifest)["verified_artifacts"] == ["db.dump"]


def test_manifest_refuses_overwrite(tmp_path):
    backup = tmp_path / "db.dump"
    backup.write_bytes(b"x")
    manifest = tmp_path / "manifest.json"
    create_manifest([backup], manifest)
    with pytest.raises(BackupManifestError):
        create_manifest([backup], manifest)


def test_detects_tampering(tmp_path):
    backup = tmp_path / "db.dump"
    backup.write_bytes(b"original")
    manifest = tmp_path / "manifest.json"
    create_manifest([backup], manifest)
    backup.write_bytes(b"modified")
    with pytest.raises(BackupManifestError, match="integrity"):
        verify_manifest(manifest)


def test_rejects_path_traversal(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"format":"civicresolve-backup-manifest-v1", "artifacts":[{"file":"../secret", "size_bytes":0, "sha256":"0"*64}]}))
    with pytest.raises(BackupManifestError, match="unsafe"):
        verify_manifest(manifest)


def test_rejects_empty_backup_list(tmp_path):
    with pytest.raises(BackupManifestError, match="At least one"):
        create_manifest([], tmp_path / "manifest.json")


def test_rejects_missing_artifact(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"format":"civicresolve-backup-manifest-v1", "artifacts":[{"file":"missing.dump", "size_bytes":0, "sha256":"0"*64}]}))
    with pytest.raises(BackupManifestError, match="missing"):
        verify_manifest(manifest)
