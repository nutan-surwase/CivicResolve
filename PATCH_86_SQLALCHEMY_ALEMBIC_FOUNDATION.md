# Patch 86 — SQLAlchemy and Alembic Foundation

## Scope

This patch adds an opt-in SQLAlchemy 2.x engine/session layer and Alembic migration environment. It does **not** switch the running FastAPI application away from SQLite, modify existing routes, create tables, or migrate production data.

## Included

- `backend/database.py`: supported URL normalization, lazy engine construction, session factory, commit/rollback scope, and sanitized connectivity check.
- `backend/migrations/env.py`, `script.py.mako`, and `backend/alembic.ini`: Alembic environment configured through `CIVICRESOLVE_SQLALCHEMY_DATABASE_URL` (preferred) or `DATABASE_URL`.
- Focused tests for URL validation, SQLite engine/session behavior, rollback, and safe empty metadata.

## Safety decision

SQLAlchemy metadata intentionally contains no mapped tables yet. The inspected application has many direct `sqlite3` calls and SQLite-specific SQL in `main.py` and `agentic.py`. Defining guessed ORM models or running `create_all()` before a verified schema mapping could cause data loss or drift. The next migration step must map the inventoried schema, add reversible Alembic revisions, and prove row-count/checksum parity against an authorised backup.

## Runtime status

The existing application runtime remains on SQLite. The new module is not imported by `main.py` or `agentic.py`. No production connection is attempted by tests. No live database, Render service, or GitHub repository was changed.
