"""Opt-in SQLAlchemy database infrastructure for CivicResolve.

This module is intentionally not wired into the existing FastAPI runtime yet.
The production application continues using its established SQLite layer until
all legacy SQL has been migrated and a verified data cutover is approved.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    """Base for models added after the live schema has been fully inventoried."""


def normalize_database_url(value: str) -> str:
    """Normalize supported database URLs without logging or exposing credentials."""
    raw = (value or "").strip()
    if not raw:
        raise ValueError("A database URL is required.")
    if raw.startswith("postgres://"):
        raw = "postgresql+psycopg://" + raw[len("postgres://"):]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]
    try:
        url = make_url(raw)
    except Exception as exc:
        raise ValueError("Database URL is malformed.") from exc
    if url.drivername not in {"sqlite", "sqlite+pysqlite", "postgresql+psycopg"}:
        raise ValueError("Only SQLite and PostgreSQL (psycopg) URLs are supported.")
    if url.drivername == "postgresql+psycopg":
        if not url.host or not url.database or url.username is None or url.password is None:
            raise ValueError("PostgreSQL URL must include host, database, username and password.")
    return url.render_as_string(hide_password=False)


def build_engine(database_url: str, *, echo: bool = False) -> Engine:
    """Build an engine lazily; this function does not connect to the database."""
    normalized = normalize_database_url(database_url)
    options: dict = {"pool_pre_ping": True, "echo": bool(echo), "future": True}
    if normalized in {"sqlite://", "sqlite:///:memory:", "sqlite+pysqlite:///:memory:"}:
        options.update({"connect_args": {"check_same_thread": False}, "poolclass": StaticPool})
    elif normalized.startswith("sqlite:"):
        options.update({"connect_args": {"check_same_thread": False, "timeout": 30}})
    else:
        options.update({"pool_size": 5, "max_overflow": 5, "pool_recycle": 1800})
    return create_engine(normalized, **options)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, class_=Session, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Commit on success; rollback on any exception; always close the session."""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def database_connectivity_check(engine: Engine) -> dict[str, object]:
    """Return a sanitized connectivity result; never return URL or driver errors."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"ok": True, "detail": "Database connection and SELECT 1 succeeded."}
    except Exception:
        return {"ok": False, "detail": "Database connection check failed; inspect server-side logs securely."}


def configured_database_url(env: dict[str, str] | None = None) -> str:
    values = os.environ if env is None else env
    value = values.get("CIVICRESOLVE_SQLALCHEMY_DATABASE_URL") or values.get("DATABASE_URL")
    if not value:
        raise ValueError("Set CIVICRESOLVE_SQLALCHEMY_DATABASE_URL or DATABASE_URL.")
    return normalize_database_url(value)
