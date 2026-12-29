# Patch 87 — SQLAlchemy Core Models and Alembic Revision

## Scope

Patch 87 adds the first reviewed SQLAlchemy ORM mappings for the `grievances` and `audit` tables and connects Alembic to `Base.metadata`. It adds an initial Alembic revision for those two tables and focused SQLite round-trip tests.

## Safety boundary

- The existing FastAPI runtime remains on its current SQLite implementation.
- `main.py` and `agentic.py` are not switched to SQLAlchemy.
- The migration revision is intentionally partial: it creates only `grievances` and `audit`.
- Do not point this partial migration at the live production database or treat it as a complete CivicResolve schema.
- Remaining legacy tables, constraints, indexes, data types, and SQLite-specific query paths must be mapped and reviewed before a full migration.
- No live database, Render service, or GitHub repository was changed.

## Validation

- `tests/test_sqlalchemy_models.py` and `tests/test_postgresql_migration_preflight.py`: 9 passed.
- Alembic offline SQL generation for the initial revision: passed.
- Full backend pytest run was attempted but exceeded the execution time limit; it is not reported as passed.

## Next steps

1. Map the remaining inventoried tables, including authentication, outbox, agent, incident, notification, and RAG tables.
2. Compare model metadata against a verified production SQLite snapshot.
3. Add PostgreSQL-specific integration tests and transaction/locking checks.
4. Rehearse complete data migration, row-count/checksum validation, and rollback before any cutover.
