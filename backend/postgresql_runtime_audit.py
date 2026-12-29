"""Static audit of SQLite-only constructs in the live application runtime."""
from __future__ import annotations
import re
from pathlib import Path

PATTERNS = {
    "sqlite_module": re.compile(r"\bsqlite3\b"),
    "pragma_sql": re.compile(r"\bPRAGMA\s+", re.IGNORECASE),
    "insert_or_replace": re.compile(r"\bINSERT\s+OR\s+REPLACE\b", re.IGNORECASE),
    "insert_or_ignore": re.compile(r"\bINSERT\s+OR\s+IGNORE\b", re.IGNORECASE),
    "question_mark_bind": re.compile(r"\?"),
    "begin_immediate": re.compile(r"\bBEGIN\s+IMMEDIATE\b", re.IGNORECASE),
}


def audit_runtime(paths: list[str | Path]) -> dict:
    findings = []
    for raw in paths:
        path = Path(raw)
        for line_no, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith(("#", "\"\"\"", "'''")):
                continue
            for name, pattern in PATTERNS.items():
                if pattern.search(line):
                    findings.append({"file": path.name, "line": line_no, "kind": name})
    return {"compatible": not findings, "findings": findings,
            "note": "Static scan only; a clean result is not a substitute for PostgreSQL integration tests."}


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    report = audit_runtime([root / "main.py", root / "agentic.py"])
    print(f"compatible={report['compatible']} findings={len(report['findings'])}")
    for item in report["findings"]:
        print(f"{item['file']}:{item['line']} {item['kind']}")
