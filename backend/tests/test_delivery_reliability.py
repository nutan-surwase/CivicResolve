import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
import agentic


class DeliveryReliabilityTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.main_patch = patch.object(main, 'DB', self.path)
        self.agent_patch = patch.object(agentic, 'DB', self.path)
        self.main_patch.start(); self.agent_patch.start()
        main.init_db(); agentic.init_agent_db()
        main._AUTH_RATE_BUCKETS.clear()
        self.client = TestClient(main.app)
        self.supervisor_token = 'delivery-supervisor-token'
        main.AUTH_SESSIONS[self.supervisor_token] = {
            'role': 'supervisor', 'identifier': 'supervisor@test',
            'department': 'District Oversight', 'expires': 9999999999,
        }
        self.headers = {'Authorization': 'Bearer ' + self.supervisor_token}

    def tearDown(self):
        main.AUTH_SESSIONS.pop(self.supervisor_token, None)
        self.main_patch.stop(); self.agent_patch.stop()
        try: os.remove(self.path)
        except OSError: pass

    def _citizen_event(self):
        with main.db() as c:
            cur = c.execute("INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                            ('Delivery Citizen', 'delivery@example.test', '9123456789', 1, 0, '2026-12-14T00:00:00'))
            citizen = dict(c.execute('SELECT * FROM citizen_users WHERE id=?', (cur.lastrowid,)).fetchone())
            gid = main.add_grievance(c, 'Delivery Citizen', 'English', 'WATER', 'Water supply stopped in Ward 88', 'Ward 88', 'High', seed=True)
            c.execute('INSERT INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)', (gid, citizen['id']))
            c.execute('INSERT INTO citizen_notifications(citizen_id,grievance_id,message,created_at) VALUES(?,?,?,?)',
                      (citizen['id'], gid, f'Your grievance {gid} status changed.', '2026-12-14T00:00:00'))
        return citizen, gid

    def test_email_status_outbox_retries_then_marks_sent(self):
        citizen, gid = self._citizen_event()
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', side_effect=[(False, 'provider_unavailable'), (True, 'sent')]) as sender:
            first = main._send_status_notification(citizen, gid, 'In Progress', 'Water Department')
            self.assertEqual(first, [])
            with main.db() as c:
                row = c.execute('SELECT * FROM notification_outbox WHERE grievance_id=?', (gid,)).fetchone()
                self.assertEqual(row['status'], 'retry')
                self.assertEqual(row['attempts'], 1)
                c.execute('UPDATE notification_outbox SET next_attempt_at=0 WHERE id=?', (row['id'],))
            second = main.process_notification_outbox()
            self.assertEqual(second['sent'], 1)
            with main.db() as c:
                row = c.execute('SELECT * FROM notification_outbox WHERE grievance_id=?', (gid,)).fetchone()
            self.assertEqual(row['status'], 'sent')
            self.assertEqual(row['attempts'], 2)
            self.assertEqual(sender.call_count, 2)

    def test_submission_email_has_success_confirmation_and_tracking_id(self):
        citizen, gid = self._citizen_event()
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', return_value=(True, 'sent')) as sender:
            delivered = main._send_status_notification(citizen, gid, 'Submitted', 'Water Department')
        self.assertEqual(delivered, ['email'])
        args = sender.call_args.args
        self.assertIn('successfully submitted', args[3])
        self.assertIn(gid, args[3])
        self.assertIn('status changes', args[3])
        self.assertIn('was submitted', args[2])

    def test_email_worker_recovers_expired_lease_and_fences_old_worker(self):
        citizen, gid = self._citizen_event()
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}):
            main._send_status_notification(citizen, gid, 'In Progress', 'Water Department')
        with main.db() as c:
            row = c.execute('SELECT id FROM notification_outbox WHERE grievance_id=?', (gid,)).fetchone()
            c.execute("UPDATE notification_outbox SET status='processing',lease_until=0,lease_token='expired-worker' WHERE id=?", (row['id'],))
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', return_value=(True, 'sent')) as sender:
            result = main.process_notification_outbox()
        self.assertEqual(result['sent'], 1)
        self.assertEqual(sender.call_count, 1)
        with main.db() as c:
            row = c.execute('SELECT status,lease_token FROM notification_outbox WHERE grievance_id=?', (gid,)).fetchone()
        self.assertEqual(row['status'], 'sent')
        self.assertIsNone(row['lease_token'])

    def test_email_worker_does_not_persist_provider_exception_secrets(self):
        citizen, gid = self._citizen_event()
        secret = 'https://provider.test/?api-key=do-not-store-this'
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', side_effect=RuntimeError(secret)):
            main._send_status_notification(citizen, gid, 'In Progress', 'Water Department')
        with main.db() as c:
            row = c.execute('SELECT status,last_error FROM notification_outbox WHERE grievance_id=?', (gid,)).fetchone()
        self.assertEqual(row['status'], 'retry')
        self.assertEqual(row['last_error'], 'delivery_error_RuntimeError')
        self.assertNotIn('do-not-store-this', row['last_error'])

    def test_webhook_worker_recovers_expired_lease(self):
        with patch.object(agentic, 'WEBHOOK_URL', 'https://example.test/hook'):
            with agentic.db() as c:
                agentic.dispatch(c, 'CR-LEASE-RECOVER', 'CASE_CREATED', 'Water Department', None, {'test': True})
                c.execute("UPDATE webhook_outbox SET status='processing',lease_until=0,lease_token='expired-worker'")
            class GoodResponse:
                def raise_for_status(self): return None
            with patch('agentic.httpx.post', return_value=GoodResponse()) as sender:
                result = agentic.process_webhook_outbox()
        self.assertEqual(result['sent'], 1)
        self.assertEqual(sender.call_count, 1)
        with agentic.db() as c:
            row = c.execute('SELECT status,lease_token FROM webhook_outbox').fetchone()
        self.assertEqual(row['status'], 'sent')
        self.assertIsNone(row['lease_token'])

    def test_status_email_queue_is_idempotent_for_same_event(self):
        citizen, gid = self._citizen_event()
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', return_value=(True, 'sent')):
            main._send_status_notification(citizen, gid, 'In Progress', 'Water Department')
            main._send_status_notification(citizen, gid, 'In Progress', 'Water Department')
        with main.db() as c:
            count = c.execute('SELECT COUNT(*) n FROM notification_outbox WHERE grievance_id=?', (gid,)).fetchone()['n']
        self.assertEqual(count, 1)

    def test_webhook_outbox_retries_and_updates_audit_log(self):
        with patch.object(agentic, 'WEBHOOK_URL', 'https://example.test/hook'):
            with agentic.db() as c:
                action = agentic.dispatch(c, 'CR-RETRY01', 'CASE_CREATED', 'Water Department', None, {'test': True})
                self.assertEqual(action['status'], 'queued')
            with agentic.db() as c:
                row = c.execute('SELECT * FROM webhook_outbox').fetchone()
                c.execute('UPDATE webhook_outbox SET next_attempt_at=0 WHERE id=?', (row['id'],))
            with patch('agentic.httpx.post', side_effect=[RuntimeError('temporary network error')]):
                first = agentic.process_webhook_outbox()
            self.assertEqual(first['retrying'], 1)
            with agentic.db() as c:
                row = c.execute('SELECT * FROM webhook_outbox').fetchone()
                self.assertEqual(row['status'], 'retry')
                c.execute('UPDATE webhook_outbox SET next_attempt_at=0 WHERE id=?', (row['id'],))
            class GoodResponse:
                def raise_for_status(self): return None
            with patch('agentic.httpx.post', return_value=GoodResponse()):
                second = agentic.process_webhook_outbox()
            self.assertEqual(second['sent'], 1)
            with agentic.db() as c:
                row = c.execute('SELECT * FROM webhook_outbox').fetchone()
                log = c.execute('SELECT status FROM webhook_log WHERE id=?', (row['webhook_log_id'],)).fetchone()
            self.assertEqual(row['status'], 'sent')
            self.assertEqual(log['status'], 'endpoint_accepted')
            self.assertEqual(row['attempts'], 2)

    def test_sla_breach_creates_citizen_notice_and_status_email_outbox(self):
        citizen, gid = self._citizen_event()
        with main.db() as c:
            c.execute("UPDATE grievances SET created_at='2026-11-01T00:00:00', due_at='2026-11-02T00:00:00' WHERE id=?", (gid,))
            c.execute("INSERT OR IGNORE INTO agent_meta(grievance_id) VALUES(?)", (gid,))
        agentic.STORE.load()
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', return_value=(False, 'provider_unavailable')):
            results = agentic.sla_scan()
        self.assertTrue(any(x['id'] == gid and x['level'] == 'BREACHED' for x in results))
        with main.db() as c:
            status = c.execute('SELECT status FROM grievances WHERE id=?', (gid,)).fetchone()['status']
            notices = c.execute("SELECT COUNT(*) n FROM citizen_notifications WHERE grievance_id=? AND message LIKE '%Escalated%'", (gid,)).fetchone()['n']
            queued = c.execute("SELECT COUNT(*) n FROM notification_outbox WHERE grievance_id=?", (gid,)).fetchone()['n']
        self.assertEqual(status, 'Escalated')
        self.assertEqual(notices, 1)
        self.assertEqual(queued, 1)

    def test_otp_challenge_is_stored_before_email_send_and_removed_on_failure(self):
        email, phone = 'otp-order@example.test', '9123456786'
        def inspect_then_send(*args):
            with main.db() as c:
                challenge = c.execute("SELECT purpose FROM citizen_otps WHERE email=? AND phone=?", (email, phone)).fetchone()
                pending = c.execute("SELECT full_name FROM citizen_pending_registration WHERE email=? AND phone=?", (email, phone)).fetchone()
            self.assertIsNotNone(challenge)
            self.assertEqual(challenge['purpose'], 'register')
            self.assertEqual(pending['full_name'], 'OTP Order Citizen')
            return ['email']
        with patch('main._send_otp_to_available_channels', side_effect=inspect_then_send):
            response = self.client.post('/api/auth/citizen/register/start', json={
                'full_name':'OTP Order Citizen','email':email,'phone':phone
            })
        self.assertEqual(response.status_code, 200, response.text)
        failed_email, failed_phone = 'otp-fail@example.test', '9123456785'
        with patch('main._send_otp_to_available_channels', side_effect=main.HTTPException(502, 'provider failed')):
            failed = self.client.post('/api/auth/citizen/register/start', json={
                'full_name':'OTP Failure Citizen','email':failed_email,'phone':failed_phone
            })
        self.assertEqual(failed.status_code, 502)
        with main.db() as c:
            challenge_count = c.execute('SELECT COUNT(*) n FROM citizen_otps WHERE email=?', (failed_email,)).fetchone()['n']
            pending_count = c.execute('SELECT COUNT(*) n FROM citizen_pending_registration WHERE email=?', (failed_email,)).fetchone()['n']
        self.assertEqual(challenge_count, 0)
        self.assertEqual(pending_count, 0)

    def test_pending_registration_cannot_reserve_same_email_with_another_phone(self):
        with main.db() as c:
            c.execute("INSERT INTO citizen_pending_registration(email,phone,full_name,created_at) VALUES(?,?,?,?)",
                      ('pending-conflict@example.test','9123456784','Pending Citizen','2026-12-14T00:00:00'))
        with patch('main._send_otp_to_available_channels', return_value=['email']):
            response = self.client.post('/api/auth/citizen/register/start', json={
                'full_name':'Pending Citizen','email':'pending-conflict@example.test','phone':'9123456783'
            })
        self.assertEqual(response.status_code, 409)

    def test_registration_otp_wrong_attempts_are_persisted_and_locked(self):
        email, phone = 'otp-lock@example.test', '9123456789'
        now = __import__('datetime').datetime.now(__import__('datetime').timezone.utc).timestamp()
        with main.db() as c:
            c.execute("INSERT INTO citizen_pending_registration(email,phone,full_name,created_at) VALUES(?,?,?,?)",
                      (email, phone, 'OTP Lock Citizen', '2026-12-14T00:00:00'))
            c.execute("INSERT INTO citizen_otps(email,phone,otp_hash,purpose,expires_at,attempts,created_at) VALUES(?,?,?,?,?,?,?)",
                      (email, phone, main._otp_hash(email, phone, '123456'), 'register', now + 300, 0, now))
        payload = {'email': email, 'phone': phone, 'otp': '000000'}
        for _ in range(5):
            self.assertEqual(self.client.post('/api/auth/citizen/verify-registration', json=payload).status_code, 400)
        with main.db() as c:
            attempts = c.execute('SELECT attempts FROM citizen_otps WHERE email=?', (email,)).fetchone()['attempts']
        self.assertEqual(attempts, 5)
        locked = self.client.post('/api/auth/citizen/verify-registration', json=payload)
        self.assertEqual(locked.status_code, 429)

    def test_agent_submit_links_ticket_to_verified_citizen(self):
        with main.db() as c:
            cur = c.execute("INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                            ('Agent Citizen', 'agent-citizen@example.test', '9123456788', 1, 0, '2026-12-14T00:00:00'))
            citizen_id = cur.lastrowid
        token = 'agent-citizen-token'
        main.AUTH_SESSIONS[token] = {'role':'citizen','citizen_id':citizen_id,'full_name':'Agent Citizen',
                                     'identifier':'agent-citizen@example.test','anonymous':False,'expires':9999999999}
        try:
            response = self.client.post('/api/agent/submit', headers={'Authorization':'Bearer '+token}, json={
                'name':'Agent Citizen','language':'English','text':'Water supply stopped in Ward 97 for three days',
                'category_id':'WATER','location':'Ward 97','urgency':'High','affected_count':2,'confirmed':True
            })
            self.assertEqual(response.status_code, 200, response.text)
            gid = response.json()['grievance_id']
            self.assertTrue(response.json()['citizen_owned'])
            tracked = self.client.get(f'/api/agent/track/{gid}', headers={'Authorization':'Bearer '+token})
            self.assertEqual(tracked.status_code, 200)
            with main.db() as c:
                link = c.execute('SELECT citizen_id FROM citizen_grievance_links WHERE grievance_id=?', (gid,)).fetchone()
                notice = c.execute('SELECT COUNT(*) n FROM citizen_notifications WHERE grievance_id=?', (gid,)).fetchone()['n']
            self.assertEqual(link['citizen_id'], citizen_id)
            self.assertEqual(notice, 1)
        finally:
            main.AUTH_SESSIONS.pop(token, None)

    def test_citizen_cannot_confirm_resolution_before_case_is_resolved(self):
        citizen, gid = self._citizen_event()
        token = 'confirm-before-resolved-token'
        main.AUTH_SESSIONS[token] = {'role':'citizen','citizen_id':citizen['id'],'identifier':citizen['email'],'expires':9999999999}
        try:
            denied = self.client.post(f'/api/agent/grievances/{gid}/confirm', headers={'Authorization':'Bearer '+token}, json={})
            self.assertEqual(denied.status_code, 409)
            with main.db() as c:
                c.execute("UPDATE grievances SET status='Resolved' WHERE id=?", (gid,))
            allowed = self.client.post(f'/api/agent/grievances/{gid}/confirm', headers={'Authorization':'Bearer '+token}, json={})
            self.assertEqual(allowed.status_code, 200, allowed.text)
        finally:
            main.AUTH_SESSIONS.pop(token, None)

    def test_sensitive_category_master_change_masks_identity_in_officer_portal(self):
        with main.db() as c:
            gid = main.add_grievance(c, 'Private Citizen Name', 'English', 'WATER',
                                     'Water supply stopped in Ward 92', 'Ward 92', 'High', seed=True)
        original = agentic.STORE.cats['WATER'].copy()
        try:
            agentic.STORE.cats['WATER']['sensitive'] = True
            response = self.client.get('/api/officer/portal', headers=self.headers)
            self.assertEqual(response.status_code, 200)
            item = next(t for root in response.json()['roots'] for t in root['tickets'] if t['id'] == gid)
            self.assertNotEqual(item['name'], 'Private Citizen Name')
            self.assertTrue(item['sensitive'])
            self.assertTrue(any(x['id'] == gid for x in response.json()['review_queue']))
        finally:
            agentic.STORE.cats['WATER'] = original

    def test_shared_demo_officer_account_can_choose_a_department_scope(self):
        selected = self.client.post('/api/auth/login', json={
            'role':'officer','identifier':'officer@demo.gov','password':'Officer@123','department':'Electricity Department'
        })
        self.assertEqual(selected.status_code, 200, selected.text)
        self.assertEqual(selected.json()['department'], 'Electricity Department')
        allowed = self.client.post('/api/auth/login', json={
            'role':'officer','identifier':'officer@demo.gov','password':'Officer@123','department':'Water Department'
        })
        self.assertEqual(allowed.status_code, 200, allowed.text)

    def test_configured_officer_account_is_bound_to_its_department(self):
        accounts = {'electricity.officer@demo.gov': {'password':'UniqueElectricityPass@2026','department':'Electricity Department'}}
        with patch.dict(os.environ, {'DEMO_OFFICER_ACCOUNTS_JSON': __import__('json').dumps(accounts)}):
            allowed = self.client.post('/api/auth/login', json={
                'role':'officer','identifier':'electricity.officer@demo.gov','password':'UniqueElectricityPass@2026','department':'Electricity Department'
            })
            denied = self.client.post('/api/auth/login', json={
                'role':'officer','identifier':'electricity.officer@demo.gov','password':'UniqueElectricityPass@2026','department':'Water Department'
            })
        self.assertEqual(allowed.status_code, 200, allowed.text)
        self.assertEqual(allowed.json()['department'], 'Electricity Department')
        self.assertEqual(denied.status_code, 401)

    def test_officer_portal_is_department_scoped_in_database_query(self):
        with main.db() as c:
            water_gid = main.add_grievance(c, 'Water Citizen', 'English', 'WATER',
                                           'Water supply stopped in Ward 95', 'Ward 95', 'High', seed=True)
            electricity_gid = main.add_grievance(c, 'Electricity Citizen', 'English', 'ELECTRICITY',
                                                 'Street lights are off in Ward 96', 'Ward 96', 'Medium', seed=True)
        token = 'portal-water-officer'
        main.AUTH_SESSIONS[token] = {'role':'officer','identifier':'water@test','department':'Water Department','expires':9999999999}
        try:
            response = self.client.get('/api/officer/portal', headers={'Authorization':'Bearer '+token})
            self.assertEqual(response.status_code, 200, response.text)
            ids = {ticket['id'] for root in response.json()['roots'] for ticket in root['tickets']}
            self.assertIn(water_gid, ids)
            self.assertNotIn(electricity_gid, ids)
        finally:
            main.AUTH_SESSIONS.pop(token, None)

    def test_department_officer_cannot_reroute_case_to_another_department(self):
        with main.db() as c:
            gid = main.add_grievance(c, 'Water Citizen', 'English', 'WATER',
                                     'Water supply stopped in Ward 98', 'Ward 98', 'High', seed=True)
        token = 'water-officer-reroute-test'
        main.AUTH_SESSIONS[token] = {'role':'officer','identifier':'water@test','department':'Water Department','expires':9999999999}
        try:
            response = self.client.post(f'/api/officer/tickets/{gid}/review', headers={'Authorization':'Bearer '+token},
                                        json={'action':'override_category','category_id':'ELECTRICITY'})
            self.assertEqual(response.status_code, 403)
            with main.db() as c:
                row = c.execute('SELECT category_id,department FROM grievances WHERE id=?', (gid,)).fetchone()
            self.assertEqual(row['category_id'], 'WATER')
            self.assertEqual(row['department'], 'Water Department')
        finally:
            main.AUTH_SESSIONS.pop(token, None)

    def test_officer_review_cannot_mutate_terminal_case(self):
        with main.db() as c:
            gid = main.add_grievance(c, 'Terminal Citizen', 'English', 'WATER',
                                     'Water supply stopped in Ward 93', 'Ward 93', 'High', seed=True)
            c.execute("UPDATE grievances SET status='Resolved' WHERE id=?", (gid,))
        response = self.client.post(f'/api/officer/tickets/{gid}/review', headers=self.headers,
                                     json={'action':'override_category','category_id':'ELECTRICITY'})
        self.assertEqual(response.status_code, 409)
        with main.db() as c:
            row = c.execute('SELECT status,category_id FROM grievances WHERE id=?', (gid,)).fetchone()
        self.assertEqual(row['status'], 'Resolved')
        self.assertEqual(row['category_id'], 'WATER')

    def test_status_notification_accepts_sqlite_row_from_main_intake_flow(self):
        citizen, gid = self._citizen_event()
        with main.db() as c:
            row = c.execute('SELECT * FROM citizen_users WHERE id=?', (citizen['id'],)).fetchone()
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', return_value=(True, 'sent')) as sender:
            delivered = main._send_status_notification(row, gid, 'In Progress', 'Water Department')
        self.assertEqual(delivered, ['email'])
        sender.assert_called_once()

    def test_sensitive_category_override_keeps_human_review(self):
        with main.db() as c:
            gid = main.add_grievance(c, 'Protected Citizen', 'English', 'SAFETY',
                                     'I am facing harassment and threats in Ward 94', 'Ward 94', 'High', seed=True)
        with main.db() as c:
            row = c.execute('SELECT status,sensitive FROM grievances WHERE id=?', (gid,)).fetchone()
        self.assertEqual(row['status'], 'Human Review')
        response = self.client.post(f'/api/officer/tickets/{gid}/review', headers=self.headers,
                                    json={'action':'override_category','category_id':'WATER'})
        self.assertEqual(response.status_code, 200, response.text)
        with main.db() as c:
            row = c.execute('SELECT status,sensitive,category_id FROM grievances WHERE id=?', (gid,)).fetchone()
        self.assertEqual(row['status'], 'Human Review')
        self.assertEqual(row['sensitive'], 1)
        self.assertEqual(row['category_id'], 'WATER')

    def test_transcription_rejects_invalid_mime_and_base64(self):
        with patch.object(agentic, 'GEMINI_ON', True):
            bad_mime = self.client.post('/api/agent/transcribe', headers=self.headers,
                                        json={'audio_base64':'YQ==','mime_type':'text/plain','language':'Marathi'})
            self.assertEqual(bad_mime.status_code, 415)
            bad_base64 = self.client.post('/api/agent/transcribe', headers=self.headers,
                                          json={'audio_base64':'not base64!','mime_type':'audio/webm','language':'Marathi'})
            self.assertEqual(bad_base64.status_code, 400)

    def test_status_email_waits_for_brevo_configuration_without_losing_event(self):
        citizen, gid = self._citizen_event()
        with patch('main._provider_settings', return_value={'brevo_key':'', 'brevo_sender':'', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email') as sender:
            self.assertEqual(main._send_status_notification(citizen, gid, 'In Progress', 'Water Department'), [])
            sender.assert_not_called()
        with main.db() as c:
            row = c.execute('SELECT status,attempts FROM notification_outbox WHERE grievance_id=?', (gid,)).fetchone()
        self.assertEqual(row['status'], 'pending')
        self.assertEqual(row['attempts'], 0)
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', return_value=(True, 'sent')):
            result = main.process_notification_outbox()
        self.assertEqual(result['sent'], 1)

    def test_email_worker_lease_prevents_nested_duplicate_delivery(self):
        citizen, gid = self._citizen_event()
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}):
            main._send_status_notification(citizen, gid, 'In Progress', 'Water Department')
            with main.db() as c:
                c.execute("UPDATE notification_outbox SET status='pending',attempts=0,next_attempt_at=0,sent_at=NULL WHERE grievance_id=?", (gid,))
        nested = []
        def send_once(*args):
            nested.append(main.process_notification_outbox())
            return True, 'sent'
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', side_effect=send_once) as sender:
            result = main.process_notification_outbox()
        self.assertEqual(result['sent'], 1)
        self.assertEqual(nested[0]['sent'], 0)
        self.assertEqual(sender.call_count, 1)

    def test_email_delivery_stops_after_five_failed_attempts(self):
        citizen, gid = self._citizen_event()
        with patch('main._provider_settings', return_value={'brevo_key':'configured-key-long-enough', 'brevo_sender':'verified@example.test', 'brevo_name':'CivicResolve'}), \
             patch('main._send_email', return_value=(False, 'provider_unavailable')):
            main._send_status_notification(citizen, gid, 'In Progress', 'Water Department')
            for _ in range(4):
                with main.db() as c:
                    c.execute("UPDATE notification_outbox SET next_attempt_at=0 WHERE grievance_id=?", (gid,))
                main.process_notification_outbox()
        with main.db() as c:
            row = c.execute('SELECT status,attempts FROM notification_outbox WHERE grievance_id=?', (gid,)).fetchone()
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(row['attempts'], 5)

    def test_webhook_delivery_stops_after_five_failed_attempts(self):
        with patch.object(agentic, 'WEBHOOK_URL', 'https://example.test/hook?token=private-secret'):
            with agentic.db() as c:
                agentic.dispatch(c, 'CR-FAIL05', 'CASE_CREATED', 'Water Department', None, {'test': True})
            with patch('agentic.httpx.post', side_effect=RuntimeError('failed URL https://example.test/hook?token=private-secret')):
                for _ in range(5):
                    with agentic.db() as c:
                        c.execute("UPDATE webhook_outbox SET next_attempt_at=0")
                    agentic.process_webhook_outbox()
        with agentic.db() as c:
            row = c.execute('SELECT status,attempts,webhook_log_id FROM webhook_outbox').fetchone()
            log = c.execute('SELECT status FROM webhook_log WHERE id=?', (row['webhook_log_id'],)).fetchone()
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(row['attempts'], 5)
        self.assertTrue(log['status'].startswith('failed:'))
        self.assertNotIn('private-secret', log['status'])

    def test_webhook_worker_lease_prevents_nested_duplicate_delivery(self):
        with patch.object(agentic, 'WEBHOOK_URL', 'https://example.test/hook'):
            with agentic.db() as c:
                agentic.dispatch(c, 'CR-LEASE01', 'CASE_CREATED', 'Water Department', None, {'test': True})
            with agentic.db() as c:
                c.execute("UPDATE webhook_outbox SET next_attempt_at=0")
        nested = []
        class GoodResponse:
            def raise_for_status(self): return None
        def post_once(*args, **kwargs):
            nested.append(agentic.process_webhook_outbox())
            return GoodResponse()
        with patch('agentic.httpx.post', side_effect=post_once) as sender:
            result = agentic.process_webhook_outbox()
        self.assertEqual(result['sent'], 1)
        self.assertEqual(nested[0]['sent'], 0)
        self.assertEqual(sender.call_count, 1)

    def test_login_otp_wrong_attempts_are_persisted_and_locked(self):
        email, phone = 'otp-login-lock@example.test', '9123456787'
        now = __import__('datetime').datetime.now(__import__('datetime').timezone.utc).timestamp()
        with main.db() as c:
            c.execute("INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                      ('OTP Login Citizen', email, phone, 1, 0, '2026-12-14T00:00:00'))
            c.execute("INSERT INTO citizen_otps(email,phone,otp_hash,purpose,expires_at,attempts,created_at) VALUES(?,?,?,?,?,?,?)",
                      (email, phone, main._otp_hash(email, phone, '123456'), 'login', now + 300, 0, now))
        payload = {'email': email, 'phone': phone, 'otp': '000000'}
        for _ in range(5):
            self.assertEqual(self.client.post('/api/auth/citizen/otp-login/verify', json=payload).status_code, 400)
        locked = self.client.post('/api/auth/citizen/otp-login/verify', json=payload)
        self.assertEqual(locked.status_code, 429)

    def test_agent_analysis_rejects_oversized_text(self):
        response = self.client.post('/api/agent/analyze', headers=self.headers,
                                    json={'text':'x' * 10001,'language':'English','location':'Ward 5'})
        self.assertEqual(response.status_code, 422)

    def test_outbox_schema_migrates_older_tables_without_lease_columns(self):
        with main.db() as c:
            c.execute('DROP TABLE notification_outbox')
            c.execute("""CREATE TABLE notification_outbox(
                id INTEGER PRIMARY KEY AUTOINCREMENT,event_key TEXT UNIQUE,grievance_id TEXT,citizen_id INTEGER,
                channel TEXT,recipient TEXT,recipient_name TEXT,subject TEXT,body TEXT,status TEXT,
                attempts INTEGER,max_attempts INTEGER,next_attempt_at REAL,last_error TEXT,created_at TEXT,sent_at TEXT)""")
        with agentic.db() as c:
            c.execute('DROP TABLE webhook_outbox')
            c.execute("""CREATE TABLE webhook_outbox(
                id INTEGER PRIMARY KEY AUTOINCREMENT,webhook_log_id INTEGER,target_url TEXT,payload TEXT,status TEXT,
                attempts INTEGER,max_attempts INTEGER,next_attempt_at REAL,last_error TEXT,created_at TEXT)""")
        main.init_db(); agentic.init_agent_db()
        with main.db() as c:
            email_columns = {r['name'] for r in c.execute('PRAGMA table_info(notification_outbox)').fetchall()}
        with agentic.db() as c:
            webhook_columns = {r['name'] for r in c.execute('PRAGMA table_info(webhook_outbox)').fetchall()}
        self.assertTrue({'lease_until','lease_token'}.issubset(email_columns))
        self.assertTrue({'lease_until','lease_token'}.issubset(webhook_columns))

    def test_staff_delivery_logs_show_email_state_without_exposing_recipient(self):
        citizen, gid = self._citizen_event()
        main._send_status_notification(citizen, gid, 'In Progress', 'Water Department')
        response = self.client.get('/api/agent/webhooks', headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(response.json()['email_deliveries']), 1)
        delivery = response.json()['email_deliveries'][0]
        self.assertEqual(delivery['status'], 'pending')
        self.assertNotIn('recipient', delivery)
        self.assertNotIn('recipient_name', delivery)

    def test_langfuse_http_error_is_recorded_not_reported_as_success(self):
        class FailedResponse:
            def raise_for_status(self): raise RuntimeError('HTTP 503 from test collector')
        class InlineThread:
            def __init__(self, target, daemon=True): self.target = target
            def start(self): self.target()
        trace = agentic.Trace('test-trace', {'safe':'input'})
        with patch.object(agentic, 'LANGFUSE_ON', True), patch.object(agentic, 'LF_HOST', 'https://langfuse.example.test'), \
             patch.object(agentic, 'LF_PK', 'public-key-long-enough'), patch.object(agentic, 'LF_SK', 'secret-key-long-enough'), \
             patch('agentic.httpx.post', return_value=FailedResponse()) as sender, patch('agentic.threading.Thread', InlineThread), patch('agentic.time.sleep'):
            trace.flush()
        self.assertIn('503', agentic.STATE.get('lf_error', ''))
        self.assertEqual(sender.call_count, 3)

    def test_otp_request_rate_limit_applies_per_client_ip(self):
        with patch('main._send_otp_to_available_channels', return_value=['email']):
            for index in range(5):
                response = self.client.post('/api/auth/citizen/register/start', json={
                    'full_name': f'Rate Limit {index}', 'email': f'rate-{index}@example.test',
                    'phone': f'91234567{index:02d}'
                })
                self.assertEqual(response.status_code, 200, response.text)
            blocked = self.client.post('/api/auth/citizen/register/start', json={
                'full_name':'Rate Limit Blocked','email':'rate-blocked@example.test','phone':'9123456799'
            })
        self.assertEqual(blocked.status_code, 429)

    def test_demo_age_rejects_unbounded_or_invalid_values(self):
        with main.db() as c:
            gid = main.add_grievance(c, 'Demo', 'English', 'WATER', 'Water supply stopped in Ward 90', 'Ward 90', 'High', seed=True)
        for days in ('-1', '0', '366', 'nan', 'inf'):
            response = self.client.post(f'/api/agent/demo/age/{gid}?days={days}', headers=self.headers)
            self.assertEqual(response.status_code, 400, (days, response.text))
        with main.db() as c:
            count = c.execute("SELECT COUNT(*) n FROM audit WHERE grievance_id=? AND action='DEMO_TIME_SHIFT'", (gid,)).fetchone()['n']
        self.assertEqual(count, 0)

    def test_demo_age_records_supervisor_as_actor(self):
        with main.db() as c:
            gid = main.add_grievance(c, 'Demo', 'English', 'WATER', 'Water supply stopped in Ward 91', 'Ward 91', 'High', seed=True)
        response = self.client.post(f'/api/agent/demo/age/{gid}?days=1', headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        with main.db() as c:
            row = c.execute("SELECT actor FROM audit WHERE grievance_id=? AND action='DEMO_TIME_SHIFT' ORDER BY id DESC LIMIT 1", (gid,)).fetchone()
        self.assertEqual(row['actor'], 'HUMAN_SUPERVISOR')


if __name__ == '__main__':
    unittest.main()
