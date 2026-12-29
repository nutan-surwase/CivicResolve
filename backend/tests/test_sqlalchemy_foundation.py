import pytest
from sqlalchemy import text

from database import (
    Base,
    build_engine,
    build_session_factory,
    configured_database_url,
    database_connectivity_check,
    normalize_database_url,
    session_scope,
)


def test_postgres_urls_normalize_to_psycopg_without_mutating_credentials():
    result = normalize_database_url("postgres://user:secret@localhost:5432/civicresolve")
    assert result.startswith("postgresql+psycopg://user:secret@localhost:5432/")


def test_rejects_unsupported_or_incomplete_database_url_without_echoing_secret():
    with pytest.raises(ValueError) as error:
        normalize_database_url("mysql://user:secret@localhost/db")
    assert "secret" not in str(error.value)
    with pytest.raises(ValueError):
        normalize_database_url("postgresql://user@localhost/")


def test_sqlite_engine_connectivity_and_session_scope():
    engine = build_engine("sqlite:///:memory:")
    factory = build_session_factory(engine)
    with session_scope(factory) as session:
        assert session.execute(text("SELECT 42")).scalar_one() == 42
    assert database_connectivity_check(engine)["ok"] is True
    engine.dispose()


def test_session_scope_rolls_back_on_exception():
    engine = build_engine("sqlite:///:memory:")
    factory = build_session_factory(engine)
    with pytest.raises(RuntimeError):
        with session_scope(factory):
            raise RuntimeError("rollback test")
    engine.dispose()


def test_configured_url_prefers_explicit_sqlalchemy_setting():
    result = configured_database_url({
        "CIVICRESOLVE_SQLALCHEMY_DATABASE_URL": "sqlite:///:memory:",
        "DATABASE_URL": "postgresql://user:secret@localhost/db",
    })
    assert result == "sqlite:///:memory:"


def test_metadata_contains_reviewed_complete_legacy_table_inventory():
    # Models are opt-in and are not imported by the live runtime.
    import models  # noqa: F401
    assert len(Base.metadata.tables) == 28
    assert "grievances" in Base.metadata.tables
    assert "notification_outbox" in Base.metadata.tables
