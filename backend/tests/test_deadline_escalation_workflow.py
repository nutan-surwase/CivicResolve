import os
import time

import agentic
import main


def setup_module():
    main.init_db()
    agentic.init_agent_db()


def test_officer_deadline_reminder_is_persisted_and_deduplicated():
    agentic.init_agent_db()
    grievance = {"id": "CR-P76-REMINDER", "assigned_to": "D001-OFF-991"}
    with agentic.db() as conn:
        conn.execute("DELETE FROM officer_notifications WHERE grievance_id=?", (grievance["id"],))
        assert agentic._queue_officer_deadline_reminder(conn, grievance, "2030-01-01T00:00:00", 12) is True
        assert agentic._queue_officer_deadline_reminder(conn, grievance, "2030-01-01T00:00:00", 12) is False
        rows = conn.execute("SELECT * FROM officer_notifications WHERE grievance_id=?", (grievance["id"],)).fetchall()
        assert len(rows) == 1
        assert rows[0]["officer_id"] == "D001-OFF-991"
        assert rows[0]["notification_type"] == "DEADLINE_REMINDER"
        conn.execute("DELETE FROM officer_notifications WHERE grievance_id=?", (grievance["id"],))
        conn.execute("DELETE FROM notifications WHERE grievance_id=?", (grievance["id"],))


def test_supervisor_deadline_email_uses_existing_brevo_outbox_and_is_idempotent(monkeypatch):
    main.init_db()
    monkeypatch.setenv("CIVICRESOLVE_SUPERVISOR_EMAIL", "supervisor@example.org")
    grievance = {"id": "CR-P76-BREACH", "department": "Water Department",
                 "assigned_to": "D001-OFF-991", "status": "In Progress"}
    result = agentic._queue_supervisor_deadline_email(grievance, "2026-12-27T00:00:00")
    assert result == "queued"
    result_again = agentic._queue_supervisor_deadline_email(grievance, "2026-12-27T00:00:00")
    assert result_again == "already_queued"
    with main.db() as conn:
        rows = conn.execute("SELECT * FROM notification_outbox WHERE event_key=?", ("supervisor-deadline:CR-P76-BREACH",)).fetchall()
        assert len(rows) == 1
        assert rows[0]["recipient"] == "supervisor@example.org"
        assert "Please review the case" in rows[0]["body"]
        conn.execute("DELETE FROM notification_outbox WHERE event_key=?", ("supervisor-deadline:CR-P76-BREACH",))


def test_supervisor_email_uses_authorized_login_identity_first(monkeypatch):
    monkeypatch.setenv("CIVICRESOLVE_SUPERVISOR_EMAIL", "stale-recipient@example.org")
    monkeypatch.setenv("DEMO_SUPERVISOR_ID", "nutansurawase@gmail.com")
    grievance = {"id": "CR-P76-FALLBACK", "department": "Water", "assigned_to": "OFF-1", "status": "Assigned"}
    assert agentic._queue_supervisor_deadline_email(grievance, "2026-12-27T00:00:00") == "queued"
    with main.db() as conn:
        row = conn.execute("SELECT recipient FROM notification_outbox WHERE event_key=?", ("supervisor-deadline:CR-P76-FALLBACK",)).fetchone()
        assert row["recipient"] == "nutansurawase@gmail.com"
        conn.execute("DELETE FROM notification_outbox WHERE event_key=?", ("supervisor-deadline:CR-P76-FALLBACK",))


def test_supervisor_email_is_not_fabricated_when_not_configured(monkeypatch):
    monkeypatch.delenv("CIVICRESOLVE_SUPERVISOR_EMAIL", raising=False)
    monkeypatch.delenv("DEMO_SUPERVISOR_ID", raising=False)
    assert agentic._queue_supervisor_deadline_email(
        {"id": "CR-P76-NOEMAIL", "department": "Water", "assigned_to": "OFF-1", "status": "Assigned"},
        "2026-12-27T00:00:00") == "not_configured"
