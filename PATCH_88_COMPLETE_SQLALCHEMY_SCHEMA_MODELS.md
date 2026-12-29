# Patch 88 — Complete Inventoried SQLAlchemy Schema Models

## Scope

Patch 88 maps the complete 28-table inventory discovered in the existing SQLite schema initializers. It adds ORM models for authentication/session data, citizen and supervisor accounts, officer data, notifications and outboxes, agent traces, incidents, RAG vectors, geocoding cache, and idempotency records. It adds Alembic revision `20261229_02` after the Patch 87 core revision.

## Compatibility and safety

- Existing `main.py` and `agentic.py` continue using their existing SQLite runtime.
- No live DB connection, data copy, deployment, or GitHub operation is performed.
- No foreign keys are invented: legacy SQLite CREATE TABLE statements do not define them. Existing uniqueness and primary-key semantics are mapped.
- SQLite integer flags remain integer fields to preserve legacy representations.
- This revision creates a schema for a new target database; it is not the production data migration or cutover script.
- Legacy `PRAGMA` calls, `INSERT OR IGNORE`/`REPLACE`, locking semantics, and raw SQL paths still need a dedicated dialect compatibility refactor before runtime switching.

## Validation

- Model metadata includes exactly 28 inventoried tables.
- SQLite metadata create/inspect and core ORM round-trip tests are included.
- Alembic upgrade/downgrade must be tested against a disposable database before production use.
- PostgreSQL integration and a verified production snapshot are still required.

## Test results (Patch 88 build)

- Focused SQLAlchemy/database preflight suite: **16 passed**.
- Alembic `upgrade head` and `downgrade base` against a disposable SQLite database: passed.
- Full backend suite was attempted but exceeded the 120-second execution limit at approximately 53% progress; no full-suite pass is claimed.
- Python compilation: passed.
