"""Create and verify SHA-256 manifests for database backup artifacts.

This module never opens database connections, invokes pg_dump/pg_restore, or
prints backup contents. It is an integrity helper, not a backup engine.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Iterable


class BackupManifestError(ValueError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_manifest(backup_paths: Iterable[str | Path], manifest_path: str | Path) -> dict:
    target = Path(manifest_path)
    if target.exists():
        raise BackupManifestError("Manifest destination already exists; refusing to overwrite.")
    entries = []
    for raw in backup_paths:
        path = Path(raw)
        if not path.is_file() or path.is_symlink():
            raise BackupManifestError("Every backup artifact must be a regular, non-symlink file.")
        entries.append({"file": path.name, "size_bytes": path.stat().st_size, "sha256": _sha256(path)})
    if not entries:
        raise BackupManifestError("At least one backup artifact is required.")
    if len({item["file"] for item in entries}) != len(entries):
        raise BackupManifestError("Backup artifact filenames must be unique.")
    payload = {"format": "civicresolve-backup-manifest-v1", "artifacts": entries}
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return payload


def verify_manifest(manifest_path: str | Path, backup_directory: str | Path | None = None) -> dict:
    manifest = Path(manifest_path)
    root = Path(backup_directory) if backup_directory is not None else manifest.parent
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BackupManifestError("Backup manifest cannot be read as valid JSON.") from exc
    if payload.get("format") != "civicresolve-backup-manifest-v1" or not isinstance(payload.get("artifacts"), list):
        raise BackupManifestError("Unsupported backup manifest format.")
    if not payload["artifacts"]:
        raise BackupManifestError("Backup manifest contains no artifacts.")
    checked = []
    seen = set()
    for entry in payload["artifacts"]:
        name = entry.get("file") if isinstance(entry, dict) else None
        expected_hash = entry.get("sha256") if isinstance(entry, dict) else None
        expected_size = entry.get("size_bytes") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name or Path(name).name != name or name in {".", ".."}:
            raise BackupManifestError("Manifest contains an unsafe artifact filename.")
        if name in seen:
            raise BackupManifestError("Manifest contains duplicate artifact filenames.")
        seen.add(name)
        if not isinstance(expected_hash, str) or len(expected_hash) != 64 or any(c not in "0123456789abcdef" for c in expected_hash):
            raise BackupManifestError("Manifest contains an invalid SHA-256 digest.")
        if not isinstance(expected_size, int) or expected_size < 0:
            raise BackupManifestError("Manifest contains an invalid artifact size.")
        path = root / name
        if not path.is_file() or path.is_symlink():
            raise BackupManifestError("A declared backup artifact is missing or is not a regular file.")
        actual_size = path.stat().st_size
        actual_hash = _sha256(path)
        if actual_size != expected_size or actual_hash != expected_hash:
            raise BackupManifestError("Backup artifact integrity verification failed.")
        checked.append(name)
    return {"valid": True, "verified_artifacts": checked, "count": len(checked)}
