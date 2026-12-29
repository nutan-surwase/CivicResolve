from postgresql_migration import inspect_postgresql_url


def test_missing_url_is_not_configured():
    result = inspect_postgresql_url(None)
    assert not result.configured
    assert not result.valid
    assert result.driver_url is None


def test_postgres_scheme_is_normalized_for_psycopg():
    result = inspect_postgresql_url("postgres://user:secret@db.example:5432/civicresolve")
    assert result.configured and result.valid
    assert result.driver_url.startswith("postgresql+psycopg://")
    assert "secret" not in result.reason


def test_postgresql_scheme_is_normalized():
    result = inspect_postgresql_url("postgresql://user:secret@db.example/civicresolve")
    assert result.valid
    assert result.driver_url.startswith("postgresql+psycopg://")


def test_sqlite_url_is_rejected_without_echoing_secret():
    result = inspect_postgresql_url("sqlite:///private.db")
    assert result.configured and not result.valid
    assert result.driver_url is None
    assert "private.db" not in result.reason


def test_incomplete_postgresql_url_is_rejected():
    result = inspect_postgresql_url("postgresql://user@db.example/")
    assert not result.valid
    assert result.driver_url is None


def test_malformed_url_is_rejected_safely():
    result = inspect_postgresql_url("postgresql://user:secret@[broken/civicresolve")
    assert not result.valid
    assert result.driver_url is None
    assert "secret" not in result.reason
