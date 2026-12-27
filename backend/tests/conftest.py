"""Isolate import-time application database initialization from the demo database."""
import os
import tempfile
from pathlib import Path

_fd, _test_db_path = tempfile.mkstemp(prefix="civicresolve-pytest-", suffix=".db")
os.close(_fd)
os.environ["CIVICRESOLVE_DB_PATH"] = _test_db_path


def pytest_sessionfinish(session, exitstatus):
    try:
        Path(_test_db_path).unlink(missing_ok=True)
    except OSError:
        pass


import pytest

@pytest.fixture(autouse=True)
def isolate_auth_rate_limit_buckets():
    # TestClient shares one loopback IP across all test cases; reset only between
    # tests so rate-limit behaviour remains testable within each individual case.
    import main
    main._AUTH_RATE_BUCKETS.clear()
    yield
    main._AUTH_RATE_BUCKETS.clear()
