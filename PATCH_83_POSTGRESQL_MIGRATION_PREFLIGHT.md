# Patch 83 — PostgreSQL migration preflight

## Scope

This patch prepares a safe, evidence-based database migration. It does **not** switch the running application to PostgreSQL and does not alter any live database.

## What was added

- `backend/tools/export_sqlite_snapshot.py`: creates a consistent SQLite backup using SQLite's online backup API (so committed WAL content is included), runs `integrity_check` and `foreign_key_check`, records table row counts and schema fingerprints, and writes a SHA-256 manifest.
- `backend/tests/test_sqlite_snapshot_export.py`: tests successful export, manifest contents, private file permissions, source/destination safety, and refusal to overwrite an existing snapshot.
- Snapshot and manifest files are created with restrictive POSIX permissions where supported. The database may contain citizen personal information and must remain private; use an approved encrypted transfer channel and appropriate Windows/Render access controls.

## Verified source-code inventory

The current source declares 28 application tables across two SQLite initialization paths:

- `main.py` (15): `audit`, `auth_sessions`, `citizen_grievance_links`, `citizen_notifications`, `citizen_otps`, `citizen_pending_registration`, `citizen_status_seen`, `citizen_users`, `geocode_cache`, `grievance_idempotency`, `grievances`, `managed_officers`, `notification_outbox`, `supervisor_pending_registration`, `supervisor_users`.
- `agentic.py` (13): `agent_meta`, `agent_trace`, `escalation_recipients`, `incident_members`, `incidents`, `notifications`, `officer_notifications`, `officer_roster`, `rag_vectors`, `recurrence_alerts`, `sla_alerts`, `webhook_log`, `webhook_outbox`.

The code is not currently PostgreSQL-compatible by changing only `DATABASE_URL`. The inspected code contains SQLite-specific schema introspection (`PRAGMA table_info`), DDL (`AUTOINCREMENT`), conflict syntax (`INSERT OR IGNORE` / `INSERT OR REPLACE`), row-ID retrieval (`last_insert_rowid()` / `lastrowid`), transaction locking (`BEGIN IMMEDIATE`), SQLite exception handling, and `sqlite3.Row` access patterns. There are also two independent database connection/context-manager implementations and schema creation/migration logic split across `main.py` and `agentic.py`.

## Snapshot procedure (only after an authorised database export)

From the backend directory, after placing the approved SQLite database file in a private local folder:

```bash
python tools/export_sqlite_snapshot.py --source /private/path/grievance.db --output /private/path/civicresolve-pre-migration.db
```

The command prints only a summary (table count, total rows, hash and integrity status), not citizen records. It creates:

- `civicresolve-pre-migration.db` — private database snapshot.
- `civicresolve-pre-migration.db.manifest.json` — schema/table counts and SHA-256 evidence.

Do not commit either file to GitHub, upload it to a public issue, or paste its contents into chat. Keep an untouched original backup as well.

## Required next migration stages

1. Obtain an authorised, encrypted snapshot of the actual Render database and its manifest; confirm the actual DB path/storage and whether a persistent disk is attached before export.
2. Inspect the real schema and compare it with this source inventory; identify tables/indexes absent from or newer than this checkout.
3. Define PostgreSQL-native schema and versioned Alembic migrations, including identity/sequence strategy, constraints, indexes, JSON/BLOB handling, and timestamp semantics.
4. Refactor both database access paths behind one tested repository/transaction layer; replace SQLite-only SQL and locking semantics with PostgreSQL-safe, concurrency-tested operations.
5. Build a repeatable importer with per-table row-count and deterministic data checks, then rehearse on a non-production PostgreSQL database.
6. Run the full backend suite against both supported test database modes, plus concurrency tests for idempotency, notification/webhook outboxes, sessions, and queue claiming.
7. Rehearse backup restoration and rollback. Only then propose a controlled production cutover for explicit approval.

## Validation

- Snapshot exporter tests: 3 passed.
- Full backend regression suite: 251 passed (run in two non-overlapping batches: 175 + 76).
- This patch makes no live changes and is not a PostgreSQL migration. Production readiness must continue to report the PostgreSQL gate as blocked.

## Patch 84 — schema inspection tool

Added `backend/tools/inspect_sqlite_schema.py`, a read-only structural inspector. It reports table/column declarations, primary-key positions, defaults, indexes, foreign keys, views, triggers, AUTOINCREMENT usage, and a schema fingerprint. It deliberately never selects application rows or emits citizen data. Output files are created exclusively and use restrictive permissions where supported.

Focused inspector tests: 3 passed. This is still migration preparation only; the real Render snapshot must be inspected before a PostgreSQL schema is authored.
