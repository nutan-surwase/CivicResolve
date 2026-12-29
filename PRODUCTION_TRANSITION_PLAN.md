# CivicResolve Production Transition Plan

The target is a real production service, not a prototype. This document records required work and explicitly distinguishes completed work from blockers.

## Current source baseline (Patch 80 ZIP)
- FastAPI backend and vanilla JavaScript frontend.
- SQLite is used directly by both `backend/main.py` and `backend/agentic.py`.
- The code contains many SQLite-specific statements (`PRAGMA`, `INSERT OR IGNORE`, `INSERT OR REPLACE`, `AUTOINCREMENT`, SQLite connection/row APIs).
- No database file or live production export is included in this ZIP.
- Demo accounts and demo-mode workflows remain present.
- Session storage can use Redis if configured, but SQLite/process-local fallback remains supported.
- CORS retains a wildcard default for backward-compatible local/demo operation.

## Required production transition

### 1. Database migration (not yet completed)
1. Obtain an authorised, encrypted backup/export of the actual Render SQLite database; do not use the synthetic/demo database as a substitute.
2. Inventory every table, index, constraint, trigger, and data type from the live database.
3. Introduce a supported PostgreSQL data layer and versioned migrations (Alembic/SQLAlchemy or a reviewed equivalent).
4. Refactor all SQLite-specific SQL in `main.py` and `agentic.py`; preserve transaction boundaries, idempotency, uniqueness, JSON/BLOB handling and outbox lease semantics.
5. Build and test a repeatable SQLite-to-PostgreSQL migration with row counts, checksums, foreign-key validation and rollback plan.
6. Run integration tests against PostgreSQL, not only SQLite.
7. Configure Render PostgreSQL and `DATABASE_URL`; perform a controlled cutover only after backup and acceptance checks.

### 2. Identity and security (not yet completed)
- Replace demo credentials and demo login paths with verified production identity workflows.
- Require strong OTP pepper and secure secrets; keep secrets in Render environment settings only.
- Configure exact frontend CORS origin(s), not `*`.
- Use shared session and rate-limit storage for multi-worker operation.
- Review PII minimisation, retention, encryption, audit access and incident response.

### 3. Central Agentic AI (Patch 81 first foundation)
- Role-scoped read-only function calling is implemented.
- Next: expand read tools to approved modules after a permission review.
- Then add write/action tools only with server-side policy checks, preview/dry-run, explicit human confirmation, idempotency and immutable audit events.
- Add prompt-injection tests, model timeout/retry budgets, provider quota handling, tool-call tracing and redaction.
- No model may bypass application authorization or execute arbitrary SQL, filesystem, shell, network or deployment actions.

### 4. Release and operations (not yet completed)
- Add PostgreSQL integration CI, migration rehearsal and rollback tests.
- Verify live email, webhook, Gemini and monitoring providers with controlled test accounts.
- Perform browser E2E, accessibility and Marathi/Hindi device testing.
- Add backup restore drills, monitoring alerts and incident runbooks.
- Production deployment requires explicit owner approval.

## Current release gate
Do not call CivicResolve production-ready or migrate the live service until the database, identity, CORS, secrets, provider delivery, browser E2E and restore checks above are complete.

## Patch 82 update
- Added a supervisor-only production readiness preflight at `/api/production/readiness` and the Central AI tool `get_production_readiness`.
- The preflight intentionally remains blocked while the code uses SQLite, demo authentication remains, and live backup/restore evidence is missing.
- Central AI tool-call execution is bounded and restricted to the authenticated role's declared tools.
- The release gate remains closed. Do not set a production flag or deploy until PostgreSQL migration, identity hardening, exact CORS, shared sessions, backup/restore and live E2E checks are complete.

## Patch 86 — Database migration foundation
- SQLAlchemy engine/session helpers and Alembic environment have been added but are not connected to the live FastAPI runtime.
- No ORM models or schema revisions are generated until the complete SQLite schema and data relationships are verified against an authorised backup.
- Do not run `alembic upgrade` against production yet. First complete model mapping, migration rehearsal, parity checks, and rollback rehearsal.


### Patch 88 schema-model milestone

All 28 source-inventoried tables now have opt-in SQLAlchemy mappings and the Alembic chain can create the full inventoried schema in a fresh target DB. This does not mean the application runtime is PostgreSQL-compatible: SQLite-specific query paths and production data migration remain open gates.
