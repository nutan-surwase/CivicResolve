from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from database import Base
from models import AuditEvent, Grievance

EXPECTED_TABLES = {
    "grievances", "audit", "geocode_cache", "managed_officers", "auth_sessions",
    "citizen_users", "citizen_pending_registration", "supervisor_users",
    "supervisor_pending_registration", "citizen_otps", "citizen_grievance_links",
    "grievance_idempotency", "citizen_status_seen", "citizen_notifications",
    "notification_outbox", "agent_meta", "agent_trace", "webhook_log", "notifications",
    "webhook_outbox", "sla_alerts", "officer_notifications", "escalation_recipients",
    "recurrence_alerts", "incidents", "officer_roster", "rag_vectors", "incident_members",
}


def test_all_inventoried_models_are_registered():
    assert set(Base.metadata.tables) == EXPECTED_TABLES
    assert len(Base.metadata.tables) == 28


def test_models_create_and_round_trip_sqlite():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES
    with Session(engine) as session:
        session.add(Grievance(id="GR-TEST", description="test", disputed=0))
        session.add(AuditEvent(grievance_id="GR-TEST", action="created"))
        session.commit()
        assert session.get(Grievance, "GR-TEST").description == "test"
        assert session.query(AuditEvent).filter_by(grievance_id="GR-TEST").count() == 1
    engine.dispose()


def test_outbox_and_rag_composite_constraints_are_mapped():
    assert "event_key" in Base.metadata.tables["notification_outbox"].columns
    assert "lease_token" in Base.metadata.tables["webhook_outbox"].columns
    assert len(Base.metadata.tables["rag_vectors"].primary_key.columns) == 4


def test_core_models_do_not_enable_live_runtime_switch():
    from pathlib import Path
    source = Path(__file__).parents[1].joinpath("main.py").read_text(encoding="utf-8")
    assert "import models" not in source
    assert "from database import" not in source
