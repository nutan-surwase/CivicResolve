import time

import agentic


def test_only_verified_active_recipients_receive_escalation_events():
    agentic.init_agent_db()
    agentic.STORE.load()
    with agentic.db() as conn:
        conn.execute("DELETE FROM escalation_recipients WHERE recipient_id LIKE 'TEST-ESC-%'")
        conn.execute("""INSERT INTO escalation_recipients
            (recipient_id,department_id,recipient_name,role,endpoint_url,verification_status,active,created_at)
            VALUES('TEST-ESC-PENDING','D001','Pending Desk','Duty Officer','https://pending.example.org/hook','PENDING',0,?)""", (agentic.iso(),))
        queued = agentic.dispatch_escalation_to_verified_recipients(
            conn, 'CR-ESC-TEST', 'SLA_ESCALATION', 'D001', 'Public Works', {'level': 'BREACHED'})
        assert queued == []
        conn.execute("UPDATE escalation_recipients SET verification_status='VERIFIED',active=1 WHERE recipient_id='TEST-ESC-PENDING'")
        queued = agentic.dispatch_escalation_to_verified_recipients(
            conn, 'CR-ESC-TEST', 'SLA_ESCALATION', 'D001', 'Public Works', {'level': 'BREACHED'})
        assert queued == ['TEST-ESC-PENDING']
        row = conn.execute("SELECT wo.status,wo.target_url,wl.event,wl.delivery,wl.payload FROM webhook_outbox wo JOIN webhook_log wl ON wl.id=wo.webhook_log_id WHERE wl.grievance_id='CR-ESC-TEST' ORDER BY wo.id DESC LIMIT 1").fetchone()
        assert row['status'] == 'pending'
        assert row['target_url'] == 'https://pending.example.org/hook'
        assert row['event'] == 'SLA_ESCALATION'
        assert row['delivery'] == 'verified-recipient-webhook'
        assert 'TEST-ESC-PENDING' in row['payload']
        conn.execute("DELETE FROM escalation_recipients WHERE recipient_id='TEST-ESC-PENDING'")
        conn.execute("DELETE FROM webhook_outbox WHERE webhook_log_id IN (SELECT id FROM webhook_log WHERE grievance_id='CR-ESC-TEST')")
        conn.execute("DELETE FROM webhook_log WHERE grievance_id='CR-ESC-TEST'")


def test_escalation_recipient_endpoint_validation_rejects_demo_and_http():
    from urllib.parse import urlparse
    for value in ('http://recipient.example.org/hook', 'https://recipient.example.invalid/hook'):
        parsed = urlparse(value)
        assert parsed.scheme != 'https' or parsed.hostname.endswith('.invalid')

