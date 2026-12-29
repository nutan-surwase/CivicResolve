# Patch 92 — PostgreSQL Backup Integrity & Recovery Runbook

## Scope and safety

This patch adds a local SHA-256 manifest helper and an operator runbook. It does **not** connect to Render, create a production backup, run `pg_dump`, restore a database, change the live SQLite runtime, or perform a PostgreSQL cutover. Never paste database URLs, passwords, backup contents, or encryption keys into chat or source control.

## Required production backup design

1. Use the managed PostgreSQL provider's supported automated backups and point-in-time recovery (PITR), where available. Confirm retention, recovery window, region, encryption-at-rest, and restore permissions from the provider console.
2. Before migration, create an on-demand logical backup using the provider-supported `pg_dump` client in custom format. Keep the artifact outside the application repository and encrypt it using an approved KMS-managed key or provider-managed encryption.
3. Store a separate SHA-256 manifest. Keep the manifest and backup in access-controlled storage; protect the manifest against replacement independently of the backup.
4. Run `pg_restore --list` as a structural archive check. This does not prove that the archive can be restored.
5. Restore into an isolated, empty PostgreSQL instance with matching major-version compatibility. Do not restore over production during rehearsal.
6. Verify schema objects, table row counts, primary keys, foreign-key constraints, sequences/identity values, indexes, and application-level invariants. Compare source/target counts and deterministic per-table digests from the migration engine.
7. Run backend tests and authenticated browser smoke tests against the isolated restored database. Record duration, errors, and measured recovery point/time objectives.
8. Keep the old database unchanged until cutover validation and an explicitly approved rollback window have completed.

## Operator command outline (not executed by this patch)

Run from a secured operator environment with secrets injected by the secret manager; do not put credentials in shell history. Use placeholders only in documentation:

```bash
umask 077
pg_dump --format=custom --no-owner --no-acl --file=civicresolve-precutover.dump "$DATABASE_URL"
pg_restore --list civicresolve-precutover.dump > civicresolve-precutover.contents.txt
python -m backend.backup_manifest --help  # helper is currently a Python module API; see below
```

The current helper is a library API, not a CLI. Example from a trusted Python operator session:

```python
from backend.backup_manifest import create_manifest, verify_manifest
create_manifest(["civicresolve-precutover.dump"], "civicresolve-precutover.manifest.json")
verify_manifest("civicresolve-precutover.manifest.json")
```

A successful manifest check confirms only file size and SHA-256 equality. It is not a restore test and does not validate database semantics.

## Restore rehearsal record

For each rehearsal record: backup timestamp and source database identity (non-secret identifier), PostgreSQL major version, artifact size, manifest verification result, restore target identifier, restore duration, schema validation result, row-count/digest results, FK check result, application smoke-test result, observed RPO/RTO, operator, and approval reference. Do not record credentials.

## Rollback principles

- Stop writes or use a controlled maintenance/read-only window during cutover.
- Preserve an immutable pre-cutover backup and the original database.
- Do not point the application at PostgreSQL until migration verification is complete.
- If validation fails, route the application back to the unchanged original database using the approved deployment/configuration procedure; reconcile any writes made after cutover before reopening writes.
- Never perform destructive rollback or drop the original database automatically.

## Exit criteria before production cutover

- Provider backup/PITR configuration confirmed and documented.
- A fresh backup has a verified manifest and valid `pg_restore --list` output.
- An isolated restore has completed successfully at least once.
- All 28 inventoried tables and relevant constraints are reconciled; no unexplained count/digest differences.
- Backend and browser tests pass against the restored PostgreSQL instance.
- Rollback owner, maintenance window, RPO/RTO, and explicit change approval are recorded.
