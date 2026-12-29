# Patch 89 — Guarded SQLite → PostgreSQL Data Migration Engine

## Scope

Adds an opt-in SQLAlchemy Core data-copy engine and operator CLI. The live FastAPI runtime is not switched, no Render resource is modified, and no data is copied by this patch.

## Safety properties

- SQLite-only source and PostgreSQL destination (SQLite destination is permitted for local automated tests).
- Destination tables must already exist; this tool does not create or alter schema.
- Selected destination tables must be empty; non-empty targets are rejected, never truncated or overwritten.
- Column-name and primary-key shape checks happen before writing.
- Dry-run is the default. A real CLI copy requires both `--execute` and `--confirm-empty-target`.
- All selected table writes run in one destination transaction. A failed insert or verification rolls back the transaction.
- Preserves source primary-key values and verifies row counts plus order-independent row digests.
- Secrets and raw database driver errors are not printed.

## Operator configuration

Set `CIVICRESOLVE_SQLITE_SOURCE_URL` and `CIVICRESOLVE_POSTGRES_TARGET_URL` in a secure environment. Do not paste credentials into chat or commit them to source control.

Dry-run:

```bash
python run_data_migration.py
```

Execute only after a separately verified backup and confirmation that the target tables are empty:

```bash
python run_data_migration.py --execute --confirm-empty-target
```

Optional table selection:

```bash
python run_data_migration.py --tables grievances audit
```

## Limitations / gates

- The engine requires a destination schema that has already been created and whose column and primary-key shapes match the SQLite source.
- No live Render backup, live PostgreSQL connection, production data copy, restore drill, or cutover was performed.
- Foreign-key and application-level semantic validation still require a real authorised snapshot and a PostgreSQL rehearsal.
- This is a migration utility, not approval to switch application traffic.
