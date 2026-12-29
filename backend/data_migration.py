"""Guarded, transactional SQLite-to-SQLAlchemy data copy for CivicResolve.

The tool never drops or truncates destination data. It requires an empty target
for every selected table, validates schema compatibility, copies inside one
 destination transaction, and verifies counts plus order-independent row digests.
It is deliberately not wired into the live FastAPI runtime.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Iterable

from sqlalchemy import MetaData, Table, and_, func, inspect, select
from sqlalchemy.engine import Engine


@dataclass(frozen=True)
class TableMigrationResult:
    table: str
    source_rows: int
    destination_rows: int
    checksum: str


@dataclass(frozen=True)
class MigrationReport:
    status: str
    dry_run: bool
    tables: tuple[TableMigrationResult, ...]
    message: str


def _canonical(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "isoformat"):
        return {"__datetime__": value.isoformat()}
    return str(value)


def _row_digest(row: dict[str, Any]) -> bytes:
    payload = json.dumps({k: _canonical(v) for k, v in sorted(row.items())},
                         ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).digest()


def _new_checksum_state() -> list[int]:
    return [0, 0, 0]  # count, modular sum, xor


def _add_checksum_row(state: list[int], row: dict[str, Any]) -> None:
    value = int.from_bytes(_row_digest(row), "big")
    state[0] += 1
    state[1] = (state[1] + value) % (1 << 256)
    state[2] ^= value


def _finish_checksum(state: list[int]) -> tuple[int, str]:
    count, total, xor_value = state
    aggregate = hashlib.sha256(
        count.to_bytes(8, "big") + total.to_bytes(32, "big") + xor_value.to_bytes(32, "big")
    ).hexdigest()
    return count, aggregate


def _table_checksum(rows: Iterable[dict[str, Any]]) -> tuple[int, str]:
    state = _new_checksum_state()
    for row in rows:
        _add_checksum_row(state, row)
    return _finish_checksum(state)


def _read_rows(connection, table: Table, batch_size: int):
    result = connection.execute(select(table))
    try:
        while batch := result.fetchmany(batch_size):
            for row in batch:
                yield dict(row._mapping)
    finally:
        result.close()


def migrate_sqlite_data(
    source: Engine,
    destination: Engine,
    *,
    table_names: Iterable[str] | None = None,
    batch_size: int = 500,
    dry_run: bool = True,
) -> MigrationReport:
    """Copy selected tables from source to an empty destination safely.

    All selected destination tables must already exist and have matching column
    names. A non-empty target is rejected before any write. Real copies run in a
    single destination transaction, so a failed copy rolls back all table writes.
    """
    if source.dialect.name != "sqlite":
        raise ValueError("Source database must be SQLite.")
    if destination.dialect.name not in {"postgresql", "sqlite"}:
        raise ValueError("Destination database must be PostgreSQL or SQLite for tests.")
    if source is destination:
        raise ValueError("Source and destination must be different engines.")
    if not isinstance(batch_size, int) or not 1 <= batch_size <= 10000:
        raise ValueError("batch_size must be between 1 and 10000.")

    source_inspector = inspect(source)
    destination_inspector = inspect(destination)
    available = set(source_inspector.get_table_names())
    selected = tuple(sorted(set(table_names) if table_names is not None else available))
    if not selected:
        return MigrationReport("no_tables", dry_run, (), "No tables selected.")
    missing_source = set(selected) - available
    missing_destination = set(selected) - set(destination_inspector.get_table_names())
    if missing_source or missing_destination:
        raise ValueError("Selected tables are missing from source or destination schema.")

    source_meta = MetaData()
    destination_meta = MetaData()
    source_meta.reflect(bind=source, only=list(selected))
    destination_meta.reflect(bind=destination, only=list(selected))
    table_pairs: list[tuple[Table, Table]] = []
    for name in selected:
        src_table = source_meta.tables[name]
        dst_table = destination_meta.tables[name]
        src_cols = tuple(c.name for c in src_table.columns)
        dst_cols = tuple(c.name for c in dst_table.columns)
        if set(src_cols) != set(dst_cols):
            raise ValueError(f"Column mismatch for table '{name}'.")
        src_pk = tuple(c.name for c in src_table.primary_key.columns)
        dst_pk = tuple(c.name for c in dst_table.primary_key.columns)
        if src_pk != dst_pk:
            raise ValueError(f"Primary-key mismatch for table '{name}'.")
        table_pairs.append((src_table, dst_table))

    with source.connect() as src_conn:
        # Pin a SQLite read snapshot so checksum and copied values cannot diverge
        # if application writes happen while a long migration is running.
        src_conn.exec_driver_sql("BEGIN")
        for _, dst_table in table_pairs:
            with destination.connect() as dst_conn:
                count = dst_conn.scalar(select(func.count()).select_from(dst_table))
            if count:
                raise ValueError(f"Destination table '{dst_table.name}' is not empty; refusing to overwrite data.")

        results: list[TableMigrationResult] = []
        if dry_run:
            for src_table, _ in table_pairs:
                count, checksum = _table_checksum(_read_rows(src_conn, src_table, batch_size))
                results.append(TableMigrationResult(src_table.name, count, 0, checksum))
            return MigrationReport("validated", True, tuple(results),
                                   "Schema and empty-target checks passed; no destination data was written.")

        verified: list[TableMigrationResult] = []
        with destination.begin() as dst_conn:
            for src_table, dst_table in table_pairs:
                state = _new_checksum_state()
                result = src_conn.execute(select(src_table))
                try:
                    while batch := result.fetchmany(batch_size):
                        payload = [dict(row._mapping) for row in batch]
                        for row in payload:
                            _add_checksum_row(state, row)
                        if payload:
                            dst_conn.execute(dst_table.insert(), payload)
                finally:
                    result.close()
                source_count, source_checksum = _finish_checksum(state)
                dest_count, dest_checksum = _table_checksum(_read_rows(dst_conn, dst_table, batch_size))
                if dest_count != source_count or dest_checksum != source_checksum:
                    raise RuntimeError(f"Data verification failed for table '{src_table.name}'.")
                verified.append(TableMigrationResult(src_table.name, source_count,
                                                     dest_count, dest_checksum))
        return MigrationReport("verified", False, tuple(verified),
                               "All selected tables copied and verified in one destination transaction.")

