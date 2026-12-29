"""Explicit operator CLI for the guarded SQLite -> PostgreSQL data copy.

Default mode is dry-run. A real copy requires both --execute and
--confirm-empty-target. No schema creation, deletion, or truncation is performed.
"""
from __future__ import annotations

import argparse
import os
import sys

from database import build_engine
from data_migration import migrate_sqlite_data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Safely copy CivicResolve SQLite data to PostgreSQL.")
    parser.add_argument("--execute", action="store_true", help="perform the data copy; default is dry-run")
    parser.add_argument("--confirm-empty-target", action="store_true",
                        help="explicitly confirm destination tables are expected to be empty")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--tables", nargs="*", default=None)
    args = parser.parse_args(argv)
    if args.execute and not args.confirm_empty_target:
        parser.error("--execute requires --confirm-empty-target")
    if not args.execute and args.confirm_empty_target:
        parser.error("--confirm-empty-target is only valid with --execute")

    source_url = os.environ.get("CIVICRESOLVE_SQLITE_SOURCE_URL", "").strip()
    target_url = os.environ.get("CIVICRESOLVE_POSTGRES_TARGET_URL", "").strip()
    if not source_url or not target_url:
        print("Set CIVICRESOLVE_SQLITE_SOURCE_URL and CIVICRESOLVE_POSTGRES_TARGET_URL.", file=sys.stderr)
        return 2

    source = build_engine(source_url)
    target = build_engine(target_url)
    try:
        report = migrate_sqlite_data(source, target, table_names=args.tables,
                                     batch_size=args.batch_size, dry_run=not args.execute)
        print(f"status={report.status} dry_run={report.dry_run} tables={len(report.tables)}")
        for item in report.tables:
            print(f"table={item.table} source_rows={item.source_rows} "
                  f"destination_rows={item.destination_rows} checksum={item.checksum}")
        print(report.message)
        return 0
    except Exception as exc:
        # Do not print driver exceptions; they may contain connection details.
        print(f"Migration stopped safely: {type(exc).__name__}.", file=sys.stderr)
        return 1
    finally:
        source.dispose()
        target.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
