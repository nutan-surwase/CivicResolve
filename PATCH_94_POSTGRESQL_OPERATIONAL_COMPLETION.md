# Patch 94 — PostgreSQL Operational Completion Toolkit

## Added in this patch

- `backend/postgresql_ops.py`: executable PostgreSQL custom-format backup (`pg_dump`) and isolated restore rehearsal (`pg_restore`).
- Backup manifest with SHA-256 digest, file size and timestamp. Existing output paths are never overwritten.
- Restore refuses source/target identity matches and refuses any target containing public tables. It does not use `--clean`, `--if-exists`, DROP or TRUNCATE against target objects.
- Restore reconciliation compares public table names and row counts, executes a database connectivity smoke query, checks for unvalidated foreign-key constraints, and writes a Patch 93-compatible evidence record.
- Application smoke tests and rollback/disposal remain explicit operator confirmations; the tool does not fabricate those checks.
- `backend/postgresql_runtime_audit.py`: static audit of SQLite-only runtime constructs in `main.py` and `agentic.py`.
- `backend/tests/test_postgresql_integration.py`: opt-in live PostgreSQL test that creates all 28 mapped tables in a disposable schema and tests basic grievance/audit writes.
- GitHub Actions now provisions PostgreSQL 16 and runs the integration test alongside the existing regression suite.
- Production readiness wording now correctly distinguishes schema/operations tooling from actual live-runtime cutover.

## Run the PostgreSQL CI-style integration test locally

Set `CIVICRESOLVE_TEST_POSTGRES_URL` to a disposable PostgreSQL database, then:

```powershell
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The integration test creates and removes a schema named `civicresolve_test`. Use a dedicated disposable test database only.

## Create a PostgreSQL backup

Install PostgreSQL client tools (`pg_dump`, `pg_restore`) and set the source URL in the environment. Do not put credentials in source control.

```powershell
$env:CIVICRESOLVE_POSTGRES_SOURCE_URL = "postgresql://USER:PASSWORD@HOST:5432/DATABASE"
python backend/postgresql_ops.py backup --output .\evidence\civicresolve.backup
```

A matching `.manifest.json` is created beside the backup.

## Run an isolated restore rehearsal

Create a separate, empty restore database first. Never use the source/production database as the target.

```powershell
$env:CIVICRESOLVE_POSTGRES_RESTORE_URL = "postgresql://USER:PASSWORD@HOST:5432/DATABASE_RESTORE"
python backend/postgresql_ops.py restore-rehearsal --backup .\evidence\civicresolve.backup --evidence .\evidence\restore-evidence.json
```

The tool records database-level checks. Then test the application against the restored target and review/dispose or retain the isolated target according to policy. Only after those operator actions, rerun with:

```powershell
python backend/postgresql_ops.py restore-rehearsal --backup .\evidence\civicresolve.backup --evidence .\evidence\restore-evidence-final.json --confirm-application-smoke-tests --confirm-rollback-or-disposal
```

The evidence output path must be new for each run. The confirmation flags are operator attestations, not automatic proof.

## Remaining blockers — intentionally not marked complete

1. **Live runtime dialect migration:** `main.py` and `agentic.py` still use `sqlite3`, SQLite row APIs, PRAGMA and SQLite SQL idioms. The static audit demonstrates these findings. A PostgreSQL URL must not be used to start the current live application.
2. **Full production-data migration:** requires an authorised, current source backup/export and target access. Synthetic CSV/demo data is not a substitute.
3. **Application workflow tests on PostgreSQL:** the new CI test validates the 28 mapped tables and basic writes, not every API route, transaction, outbox worker or AI workflow.
4. **Authentication hardening:** demo login paths remain and must be replaced/configured for the production identity provider.
5. **Production deployment configuration:** exact HTTPS CORS, secret rotation, shared session store, rate limiting and provider credentials require deployment-owner values.
6. **Browser E2E/accessibility:** citizen, officer and supervisor journeys require a deployed or locally running integrated environment and test accounts.
7. **Cutover approval:** requires real restore evidence, full row/checksum reconciliation, runtime compatibility, rollback rehearsal and explicit owner approval.

## Safety statement

Patch 94 adds executable operational tooling and real PostgreSQL CI coverage for the mapped schema. It does **not** claim the current FastAPI runtime is PostgreSQL-ready, does not migrate live data, does not run a production restore, and does not deploy or change external infrastructure.
