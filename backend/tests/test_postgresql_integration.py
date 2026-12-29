"""Opt-in real PostgreSQL tests; CI supplies an isolated disposable database."""
from __future__ import annotations
import os
import pytest
from sqlalchemy import create_engine, inspect, text

from database import normalize_database_url
from models import Base, Grievance, AuditEvent

URL = os.getenv("CIVICRESOLVE_TEST_POSTGRES_URL", "").strip()
pytestmark = pytest.mark.skipif(not URL, reason="CIVICRESOLVE_TEST_POSTGRES_URL is not configured")


def test_all_28_mapped_tables_create_and_drop_on_postgresql():
    engine = create_engine(normalize_database_url(URL), pool_pre_ping=True)
    try:
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA IF EXISTS civicresolve_test CASCADE"))
            conn.execute(text("CREATE SCHEMA civicresolve_test"))
            conn.execute(text("SET LOCAL search_path TO civicresolve_test"))
            Base.metadata.create_all(conn)
            names = set(inspect(conn).get_table_names(schema="civicresolve_test"))
            assert len(Base.metadata.tables) == 28
            assert names == set(Base.metadata.tables)
            conn.execute(text("INSERT INTO grievances (id, category, status, disputed) VALUES ('pg-smoke-1', 'Water', 'Open', 0)"))
            assert conn.execute(text("SELECT COUNT(*) FROM grievances WHERE id='pg-smoke-1'")).scalar_one() == 1
            conn.execute(text("INSERT INTO audit (grievance_id, actor, action) VALUES ('pg-smoke-1', 'integration-test', 'created')"))
            assert conn.execute(text("SELECT COUNT(*) FROM audit WHERE grievance_id='pg-smoke-1'")).scalar_one() == 1
            Base.metadata.drop_all(conn)
            conn.execute(text("DROP SCHEMA civicresolve_test CASCADE"))
    finally:
        engine.dispose()


def test_postgresql_driver_url_is_normalized_without_exposing_credentials():
    normalized = normalize_database_url(URL)
    assert normalized.startswith("postgresql+psycopg://")
    assert "***" not in normalized
