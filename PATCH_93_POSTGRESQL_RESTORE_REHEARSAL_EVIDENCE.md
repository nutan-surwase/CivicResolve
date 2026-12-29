# Patch 93 — PostgreSQL Restore Rehearsal Evidence Gate

## What changed
- Added `backend/restore_rehearsal.py` to validate an operator-produced JSON record for an isolated PostgreSQL restore rehearsal.
- Requires distinct source and restore environments, timezone-aware completion time, a lowercase SHA-256 backup-manifest digest, all eight required checks, and matching non-negative integer row counts for at least one table.
- Added `validate_restore_evidence()` and `validate_restore_evidence_file()` plus focused tests.

## Safety and limitations
- This is an evidence-format validator only. It does not connect to PostgreSQL, execute `pg_dump` or `pg_restore`, inspect a database, or independently verify operator assertions.
- Do not create or submit fabricated evidence. Populate a record only after a real isolated restore rehearsal and its checks have been completed.
- No production backup, restore, database migration, Render change, deployment, or GitHub push was performed.
- PostgreSQL cutover remains blocked until a real restore rehearsal, verified reconciliation, runtime dialect migration, and all production gates are complete.
