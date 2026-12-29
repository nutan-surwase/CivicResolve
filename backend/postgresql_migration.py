"""Safe PostgreSQL configuration preflight; does not change the live SQLite runtime.

Connection URLs are validated without connecting and are never returned or logged.
The application remains on SQLite until a complete SQLAlchemy/Alembic data-layer
migration and verified data cutover have been completed.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class PostgreSQLConfig:
    configured: bool
    valid: bool
    driver_url: str | None
    reason: str


def inspect_postgresql_url(value: str | None) -> PostgreSQLConfig:
    raw = (value or "").strip()
    if not raw:
        return PostgreSQLConfig(False, False, None, "DATABASE_URL is not configured.")

    # Never echo the input: it may contain credentials.
    normalized = raw
    if raw.startswith("postgres://"):
        normalized = "postgresql+psycopg://" + raw[len("postgres://"):]
    elif raw.startswith("postgresql://"):
        normalized = "postgresql+psycopg://" + raw[len("postgresql://"):]

    try:
        parsed = urlsplit(normalized)
        valid = (
            parsed.scheme == "postgresql+psycopg"
            and bool(parsed.hostname)
            and bool(parsed.path.strip("/"))
            and parsed.username is not None
            and parsed.password is not None
        )
    except ValueError:
        valid = False

    if not valid:
        return PostgreSQLConfig(True, False, None, "DATABASE_URL is not a valid PostgreSQL connection URL with credentials and a database name.")
    return PostgreSQLConfig(True, True, normalized, "PostgreSQL URL structure is valid; connectivity and schema compatibility are not verified.")
