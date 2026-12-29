# Patch 85 — PostgreSQL Configuration Preflight

## Scope

This patch adds a safe PostgreSQL connection-URL preflight as a migration foundation. It does **not** switch CivicResolve's live database runtime from SQLite to PostgreSQL.

## Changes

- Added `backend/postgresql_migration.py` to validate PostgreSQL URL structure and normalize legacy `postgres://` / `postgresql://` URLs to the SQLAlchemy `postgresql+psycopg://` dialect form.
- The preflight never returns or logs credentials, hostnames, database names, or the supplied URL.
- Production readiness now reports whether `DATABASE_URL` is configured and structurally valid, separately from the PostgreSQL data-layer gate. The data-layer gate remains blocked because application queries still use SQLite.
- Added SQLAlchemy 2.x, Alembic 1.x, and psycopg 3.x dependencies as migration groundwork. They are not wired into the running application yet.
- Added focused tests for missing, malformed, incomplete, SQLite, and valid PostgreSQL URLs.

## Verification

- Focused regression group: 22 passed (PostgreSQL preflight, Central Agent, SQLite schema inspector and snapshot exporter).
- Full suite was attempted with `PYTHONPATH=.`; it progressed beyond 83% but exceeded the execution time limit. It is therefore **not** reported as a full-suite pass.
- A plain `pytest -q` from this nested extracted folder failed collection because the archive retains a nested project root and pytest did not add `backend/` to `sys.path`; rerunning with `PYTHONPATH=.` resolved collection.
- Live PostgreSQL connectivity, Alembic migrations, data conversion, backup restore, and production cutover are not verified or performed.

## Safety

The existing SQLite runtime and all existing application routes remain unchanged. Do not deploy or set `DATABASE_URL` expecting the application to use PostgreSQL yet.
