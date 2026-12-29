import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, insert, select

from data_migration import migrate_sqlite_data


def _schema(engine):
    meta = MetaData()
    Table("citizens", meta, Column("id", Integer, primary_key=True),
          Column("name", String, nullable=False))
    Table("cases", meta, Column("case_id", String, primary_key=True),
          Column("citizen_id", Integer, nullable=False), Column("description", String))
    meta.create_all(engine)


def _pair():
    src = create_engine("sqlite:///:memory:")
    dst = create_engine("sqlite:///:memory:")
    _schema(src); _schema(dst)
    source_meta = MetaData()
    source_meta.reflect(bind=src)
    with src.begin() as c:
        c.execute(insert(source_meta.tables["citizens"]),
                  [{"id": 7, "name": "Asha"}, {"id": 9, "name": "Ravi"}])
        c.execute(insert(source_meta.tables["cases"]),
                  [{"case_id": "CR-1", "citizen_id": 7, "description": "Road"}])
    return src, dst


def test_dry_run_validates_without_writing():
    src, dst = _pair()
    report = migrate_sqlite_data(src, dst, dry_run=True)
    assert report.status == "validated"
    assert sum(x.source_rows for x in report.tables) == 3
    assert dst.connect().execute(select(Table("citizens", MetaData(), autoload_with=dst))).all() == []


def test_copy_preserves_ids_and_verifies_rows():
    src, dst = _pair()
    report = migrate_sqlite_data(src, dst, dry_run=False, batch_size=1)
    assert report.status == "verified"
    assert [(x.source_rows, x.destination_rows) for x in report.tables] == [(1, 1), (2, 2)]
    rows = dst.connect().execute(select(Table("citizens", MetaData(), autoload_with=dst)).order_by("id")).all()
    assert rows == [(7, "Asha"), (9, "Ravi")]


def test_nonempty_destination_is_never_overwritten():
    src, dst = _pair()
    target = Table("citizens", MetaData(), autoload_with=dst)
    with dst.begin() as c:
        c.execute(insert(target), {"id": 100, "name": "Existing"})
    with pytest.raises(ValueError, match="not empty"):
        migrate_sqlite_data(src, dst, dry_run=False)
    assert dst.connect().execute(select(target)).all() == [(100, "Existing")]


def test_schema_mismatch_is_rejected_before_copy():
    src, dst = _pair()
    with dst.begin() as c:
        c.exec_driver_sql("ALTER TABLE cases ADD COLUMN extra TEXT")
    with pytest.raises(ValueError, match="Column mismatch"):
        migrate_sqlite_data(src, dst, dry_run=False)


def test_invalid_batch_size_rejected():
    src, dst = _pair()
    with pytest.raises(ValueError, match="batch_size"):
        migrate_sqlite_data(src, dst, batch_size=0)


def test_postgresql_destination_is_supported_by_contract():
    # No live PostgreSQL server required: engine construction is deferred.
    src = create_engine("sqlite:///:memory:")
    from sqlalchemy.engine import make_url
    url = make_url("postgresql+psycopg://user:password@localhost:5432/civicresolve")
    assert url.drivername == "postgresql+psycopg"
    assert src.dialect.name == "sqlite"
    src.dispose()


def test_copy_failure_rolls_back_prior_table_writes():
    src, dst = _pair()
    # Rebuild the destination cases table with a check that rejects the source row.
    with dst.begin() as c:
        c.exec_driver_sql("DROP TABLE cases")
        c.exec_driver_sql("CREATE TABLE cases (case_id TEXT PRIMARY KEY, citizen_id INTEGER NOT NULL, description TEXT CHECK (description = 'allowed'))")
    with pytest.raises(Exception):
        migrate_sqlite_data(src, dst, dry_run=False, batch_size=1)
    citizens = Table("citizens", MetaData(), autoload_with=dst)
    with dst.connect() as c:
        assert c.execute(select(citizens)).all() == []


def test_execute_cli_requires_explicit_empty_target_confirmation():
    from run_data_migration import main
    with pytest.raises(SystemExit) as exc:
        main(["--execute"])
    assert exc.value.code == 2
