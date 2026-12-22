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
