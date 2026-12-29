from pathlib import Path
from postgresql_runtime_audit import audit_runtime


def test_live_runtime_audit_reports_sqlite_only_constructs():
    root = Path(__file__).resolve().parents[1]
    report = audit_runtime([root / "main.py", root / "agentic.py"])
    kinds = {item["kind"] for item in report["findings"]}
    assert not report["compatible"]
    assert "sqlite_module" in kinds
    assert "pragma_sql" in kinds
