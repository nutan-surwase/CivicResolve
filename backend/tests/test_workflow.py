import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
import agentic


class GrievanceWorkflowTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.main_db_patch = patch.object(main, 'DB', self.path)
        self.agent_db_patch = patch.object(agentic, 'DB', self.path)
        self.main_db_patch.start()
        self.agent_db_patch.start()
        main.init_db()
        agentic.init_agent_db()
        self.client = TestClient(main.app)
        self.officer_token = 'workflow-officer-token'
        self.citizen_token = 'workflow-citizen-token'
        main.AUTH_SESSIONS[self.officer_token] = {
            'role': 'officer', 'identifier': 'officer@test', 'department': 'Water Department',
            'expires': 9999999999,
        }
        with main.db() as conn:
            cur = conn.execute(
                "INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                ('Workflow Citizen', 'workflow@example.test', '9123456789', 1, 0, '2026-12-14T00:00:00'),
            )
            self.citizen_id = cur.lastrowid
            self.gid = main.add_grievance(conn, 'Workflow Citizen', 'English', 'WATER',
                                          'Water supply stopped in Ward 88', 'Ward 88', 'High', seed=True)
            conn.execute('INSERT INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)',
                         (self.gid, self.citizen_id))
        main.AUTH_SESSIONS[self.citizen_token] = {
            'role': 'citizen', 'citizen_id': self.citizen_id, 'identifier': 'workflow@example.test',
            'expires': 9999999999,
        }
        self.officer_headers = {'Authorization': 'Bearer ' + self.officer_token}
        self.supervisor_token = 'workflow-supervisor-token'
        main.AUTH_SESSIONS[self.supervisor_token] = {'role':'supervisor','identifier':'supervisor@test','department':'District Oversight','expires':9999999999}
        self.supervisor_headers = {'Authorization':'Bearer '+self.supervisor_token}
        self.citizen_headers = {'Authorization': 'Bearer ' + self.citizen_token}

    def tearDown(self):
        main.AUTH_SESSIONS.pop(self.officer_token, None)
        main.AUTH_SESSIONS.pop(self.supervisor_token, None)
        main.AUTH_SESSIONS.pop(self.citizen_token, None)
        self.main_db_patch.stop()
        self.agent_db_patch.stop()
        try:
            os.remove(self.path)
        except OSError:
            pass


    def test_browser_preflight_allows_submission_idempotency_header(self):
        response = self.client.options('/api/grievances', headers={
            'Origin': 'http://localhost:5500',
            'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'authorization,content-type,idempotency-key',
        })
        self.assertEqual(response.status_code, 200, response.text)
        allowed = response.headers.get('access-control-allow-headers', '').lower()
        self.assertIn('idempotency-key', allowed)

    def test_grievance_submission_idempotency_returns_same_ticket_on_retry(self):
        payload = {
            'name': 'Workflow Citizen', 'language': 'English',
            'description': 'Water supply stopped in Ward 91 for three days',
            'location': 'Ward 91', 'taluka_id': 'T001', 'urgency': 'High', 'confirmed': True,
        }
        headers = {**self.citizen_headers, 'Idempotency-Key':'workflow-retry-key-0001'}
        first = self.client.post('/api/grievances', headers=headers, json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        second = self.client.post('/api/grievances', headers=headers, json=payload)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(first.json()['grievance']['id'], second.json()['grievance']['id'])
        with main.db() as conn:
            count = conn.execute("SELECT COUNT(*) n FROM grievances WHERE description=?", (payload['description'],)).fetchone()['n']
        self.assertEqual(count, 1)

    def test_idempotency_retry_recovers_ticket_when_response_cache_is_missing(self):
        payload = {
            'name': 'Workflow Citizen', 'language': 'English',
            'description': 'Water supply stopped in Ward 96 for three days',
            'location': 'Ward 96', 'taluka_id': 'T001', 'urgency': 'High', 'confirmed': True,
        }
        headers = {**self.citizen_headers, 'Idempotency-Key':'workflow-recovery-key-0001'}
        first = self.client.post('/api/grievances', headers=headers, json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        gid = first.json()['grievance']['id']
        with main.db() as conn:
            saved = conn.execute("SELECT grievance_id FROM grievance_idempotency WHERE idempotency_key=?",
                                 ('workflow-recovery-key-0001',)).fetchone()
            self.assertEqual(saved['grievance_id'], gid)
            conn.execute("UPDATE grievance_idempotency SET response_json=NULL WHERE idempotency_key=?",
                         ('workflow-recovery-key-0001',))
        recovered = self.client.post('/api/grievances', headers=headers, json=payload)
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(recovered.json()['grievance']['id'], gid)
        self.assertIn('recovered', recovered.json()['message'].lower())
        with main.db() as conn:
            count = conn.execute("SELECT COUNT(*) n FROM grievances WHERE id=?", (gid,)).fetchone()['n']
        self.assertEqual(count, 1)
        # Recovery must also repair the citizen ownership link so the saved
        # grievance is visible in the same My Grievances table.
        with main.db() as conn:
            conn.execute("DELETE FROM citizen_grievance_links WHERE grievance_id=?", (gid,))
        repaired = self.client.post('/api/grievances', headers=headers, json=payload)
        self.assertEqual(repaired.status_code, 200, repaired.text)
        visible = self.client.get('/api/citizen/my-grievances', headers=self.citizen_headers)
        self.assertEqual(visible.status_code, 200, visible.text)
        self.assertIn(gid, [row['id'] for row in visible.json()['grievances']])

    def test_idempotency_recovery_rejects_missing_checkpoint_target(self):
        import hashlib, json
        payload = {
            'name': 'Workflow Citizen', 'language': 'English',
            'description': 'Water supply stopped in Ward 95 for three days',
            'location': 'Ward 95', 'taluka_id': 'T001', 'urgency': 'High', 'confirmed': True,
        }
        model = main.ComplaintIn(**payload)
        payload_data = model.model_dump() if hasattr(model, 'model_dump') else model.dict()
        digest = hashlib.sha256(json.dumps(payload_data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
        key = 'workflow-missing-target-0001'
        with main.db() as conn:
            conn.execute("INSERT INTO grievance_idempotency(scope,idempotency_key,payload_hash,response_json,created_at,grievance_id) VALUES(?,?,?,?,?,?)",
                         (str(self.citizen_id),key,digest,None,'2026-12-14T00:00:00','MISSING-GRIEVANCE'))
        response = self.client.post('/api/grievances', headers={**self.citizen_headers,'Idempotency-Key':key}, json=payload)
        self.assertEqual(response.status_code, 409)
        with main.db() as conn:
            count = conn.execute("SELECT COUNT(*) n FROM grievances WHERE description=?", (payload['description'],)).fetchone()['n']
        self.assertEqual(count, 0)

    def test_idempotency_schema_has_recovery_checkpoint_column(self):
        with main.db() as conn:
            columns = {row['name'] for row in conn.execute('PRAGMA table_info(grievance_idempotency)').fetchall()}
        self.assertIn('grievance_id', columns)

    def test_grievance_idempotency_key_cannot_be_reused_for_different_payload(self):
        payload = {
            'name': 'Workflow Citizen', 'language': 'English',
            'description': 'Water supply stopped in Ward 92 for three days',
            'location': 'Ward 92', 'taluka_id': 'T001', 'urgency': 'High', 'confirmed': True,
        }
        headers = {**self.citizen_headers, 'Idempotency-Key':'workflow-conflict-key-0001'}
        first = self.client.post('/api/grievances', headers=headers, json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        payload['description'] = 'Electricity outage in Ward 92 since yesterday'
        second = self.client.post('/api/grievances', headers=headers, json=payload)
        self.assertEqual(second.status_code, 409)


    def test_grievance_submission_requires_idempotency_key(self):
        payload = {'name':'Workflow Citizen','language':'English','description':'Water supply stopped in Ward 93 for three days','location':'Ward 93','taluka_id':'T001','urgency':'High','confirmed':True}
        response = self.client.post('/api/grievances', headers=self.citizen_headers, json=payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn('Idempotency-Key', response.text)

    def test_in_progress_idempotency_key_rejects_concurrent_retry(self):
        payload = {'name':'Workflow Citizen','language':'English','description':'Water supply stopped in Ward 94 for three days','location':'Ward 94','taluka_id':'T001','urgency':'High','confirmed':True}
        key = 'workflow-pending-key-0001'
        with main.db() as conn:
            conn.execute("INSERT INTO grievance_idempotency(scope,idempotency_key,payload_hash,response_json,created_at) VALUES(?,?,?,?,?)",
                         (str(self.citizen_id),key,'a'*64,None,'2026-12-14T00:00:00'))
        response = self.client.post('/api/grievances', headers={**self.citizen_headers,'Idempotency-Key':key}, json=payload)
        self.assertEqual(response.status_code, 409)

    def test_confirmed_citizen_intake_creates_owned_ticket_and_agent_records(self):
        payload = {
            'name': 'Workflow Citizen', 'language': 'English',
            'description': 'Water supply stopped in Ward 88 for three days',
            'location': 'Ward 88', 'taluka_id': 'T001', 'urgency': 'High', 'confirmed': False,
        }
        unconfirmed = self.client.post('/api/grievances', headers=self.citizen_headers, json=payload)
        self.assertEqual(unconfirmed.status_code, 400)
        payload['confirmed'] = True
        created = self.client.post('/api/grievances', headers={**self.citizen_headers, 'Idempotency-Key':'workflow-submit-key-0001'}, json=payload)
        self.assertEqual(created.status_code, 200, created.text)
        gid = created.json()['grievance']['id']
        tracked = self.client.get(f'/api/agent/track/{gid}', headers=self.citizen_headers)
        self.assertEqual(tracked.status_code, 200)
        self.assertEqual(tracked.json()['id'], gid)
        with main.db() as conn:
            owner = conn.execute('SELECT citizen_id FROM citizen_grievance_links WHERE grievance_id=?', (gid,)).fetchone()
            audit = conn.execute("SELECT COUNT(*) n FROM audit WHERE grievance_id=? AND actor='AI_SYSTEM'", (gid,)).fetchone()['n']
            hook = conn.execute('SELECT COUNT(*) n FROM webhook_log WHERE grievance_id=?', (gid,)).fetchone()['n']
            notice = conn.execute('SELECT COUNT(*) n FROM citizen_notifications WHERE grievance_id=?', (gid,)).fetchone()['n']
        self.assertEqual(owner['citizen_id'], self.citizen_id)
        # A successful citizen submission appears in the same persistent
        # citizen grievance register immediately after the POST completes.
        visible = self.client.get('/api/citizen/my-grievances', headers=self.citizen_headers)
        self.assertEqual(visible.status_code, 200, visible.text)
        self.assertIn(gid, [row['id'] for row in visible.json()['grievances']])
        self.assertGreaterEqual(audit, 3)
        self.assertEqual(hook, 1)
        self.assertEqual(notice, 1)

    def test_valid_officer_progression_and_terminal_state_guard(self):
        first = self.client.post(f'/api/grievances/{self.gid}/status', headers=self.officer_headers,
                                 json={'status': 'In Progress'})
        self.assertEqual(first.status_code, 200)
        backwards = self.client.post(f'/api/grievances/{self.gid}/status', headers=self.officer_headers,
                                     json={'status': 'Assigned'})
        self.assertEqual(backwards.status_code, 409)
        resolved = self.client.post(f'/api/grievances/{self.gid}/status', headers=self.officer_headers,
                                    json={'status': 'Resolved'})
        self.assertEqual(resolved.status_code, 200)
        reopen_bypass = self.client.post(f'/api/grievances/{self.gid}/status', headers=self.officer_headers,
                                         json={'status': 'In Progress'})
        self.assertEqual(reopen_bypass.status_code, 409)
        with main.db() as conn:
            row = conn.execute('SELECT status FROM grievances WHERE id=?', (self.gid,)).fetchone()
        self.assertEqual(row['status'], 'Resolved')


    def test_officer_cannot_update_case_outside_selected_department(self):
        with main.db() as conn:
            other_gid = main.add_grievance(conn, 'Other Department Citizen', 'English', 'ELECTRICITY',
                                           'Street lights are not working in Ward 99', 'Ward 99', 'Medium', seed=True)
        response = self.client.post(f'/api/grievances/{other_gid}/status', headers=self.officer_headers,
                                    json={'status':'In Progress'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(f'/api/grievances/{other_gid}', headers=self.officer_headers).status_code, 403)
        self.assertEqual(self.client.get(f'/api/grievances/{other_gid}/trace', headers=self.officer_headers).status_code, 403)
        self.assertEqual(self.client.get(f'/api/agent/trace/{other_gid}', headers=self.officer_headers).status_code, 403)
        self.assertEqual(self.client.get(f'/api/agent/grievances/{other_gid}/explain', headers=self.officer_headers).status_code, 403)
        with main.db() as conn:
            row = conn.execute('SELECT status FROM grievances WHERE id=?', (other_gid,)).fetchone()
        self.assertEqual(row['status'], 'Assigned')


    def test_supervisor_can_update_other_department_case_and_audit_role(self):
        with main.db() as conn:
            other_gid = main.add_grievance(conn, 'Other Department Citizen', 'English', 'ELECTRICITY',
                                           'Street lights are not working in Ward 101', 'Ward 101', 'Medium', seed=True)
        response = self.client.post(f'/api/grievances/{other_gid}/status', headers=self.supervisor_headers,
                                    json={'status':'In Progress'})
        self.assertEqual(response.status_code, 200, response.text)
        with main.db() as conn:
            audit = conn.execute("SELECT actor FROM audit WHERE grievance_id=? AND action='STATUS_UPDATED' ORDER BY id DESC LIMIT 1", (other_gid,)).fetchone()
        self.assertEqual(audit['actor'], 'HUMAN_SUPERVISOR')

    def test_human_review_cannot_be_resolved_without_review_note(self):
        with main.db() as conn:
            conn.execute("UPDATE grievances SET status='Human Review' WHERE id=?", (self.gid,))
        response = self.client.post(f'/api/grievances/{self.gid}/status', headers=self.officer_headers,
                                    json={'status': 'Resolved'})
        self.assertEqual(response.status_code, 409)
        with main.db() as conn:
            row = conn.execute('SELECT status FROM grievances WHERE id=?', (self.gid,)).fetchone()
        self.assertEqual(row['status'], 'Human Review')

    def test_citizen_dispute_is_the_supported_reopen_path(self):
        with main.db() as conn:
            conn.execute("UPDATE grievances SET status='Resolved' WHERE id=?", (self.gid,))
        response = self.client.post(f'/api/grievances/{self.gid}/dispute', headers=self.citizen_headers,
                                    json={'reason': 'Issue is still unresolved'})
        self.assertEqual(response.status_code, 200)
        with main.db() as conn:
            row = conn.execute('SELECT status, disputed FROM grievances WHERE id=?', (self.gid,)).fetchone()
            audit = conn.execute("SELECT action FROM audit WHERE grievance_id=? ORDER BY id DESC LIMIT 1", (self.gid,)).fetchone()
            hook = conn.execute("SELECT event,department FROM webhook_log WHERE grievance_id=? ORDER BY id DESC LIMIT 1", (self.gid,)).fetchone()
            notice = conn.execute("SELECT message FROM notifications WHERE grievance_id=? ORDER BY id DESC LIMIT 1", (self.gid,)).fetchone()
        self.assertEqual(row['status'], 'Human Review')
        self.assertEqual(row['disputed'], 1)
        self.assertEqual(audit['action'], 'DISPUTE_REOPENED')
        self.assertEqual(hook['event'], 'DISPUTE_REOPENED')
        self.assertEqual(hook['department'], 'Grievance Redressal Officer')
        self.assertIn('human officer will review', notice['message'])


if __name__ == '__main__':
    unittest.main()
