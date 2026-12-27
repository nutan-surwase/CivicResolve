import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
import agentic

class RoleAuthTests(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.main_db_patch = patch.object(main, "DB", self.db_path)
        self.agent_db_patch = patch.object(agentic, "DB", self.db_path)
        self.main_db_patch.start()
        self.agent_db_patch.start()
        main.init_db()
        agentic.init_agent_db()
        main._AUTH_RATE_BUCKETS.clear()
        self.client = TestClient(main.app)

    def tearDown(self):
        self.main_db_patch.stop()
        self.agent_db_patch.stop()
        try:
            os.remove(self.db_path)
        except OSError:
            pass

    def login(self, role):
        if role == "citizen":
            payload = {"role": "citizen", "identifier": "citizen@demo.gov", "password": "Citizen@123"}
        elif role == "supervisor":
            payload = {"role": "supervisor", "identifier": "supervisor@demo.gov", "password": "Supervisor@123"}
        else:
            payload = {"role": "officer", "identifier": "officer@demo.gov", "password": "Officer@123", "department": "Water Department"}
        from unittest.mock import patch
        with patch.object(main, "DEMO_SUPERVISOR_ID", "supervisor@demo.gov"), patch.object(main, "DEMO_SUPERVISOR_PASSWORD", "Supervisor@123"):
            response = self.client.post("/api/auth/login", json=payload)
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def test_readiness_probe_checks_database(self):
        response = self.client.get("/api/health/ready")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["checks"]["database"], "ok")

    def test_readiness_probe_fails_closed_when_database_is_unavailable(self):
        from unittest.mock import patch
        with patch("main.db", side_effect=RuntimeError("database unavailable")):
            response = self.client.get("/api/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("database unavailable", response.text)

    def test_legacy_status_endpoint_rejects_anonymous_and_citizen_sessions(self):
        with main.db() as conn:
            gid = main.add_grievance(
                conn, "Status Guard Citizen", "English", "WATER",
                "Water supply stopped in Ward 77", "Ward 77", "Medium", seed=True,
            )
        anonymous = self.client.post(f"/api/grievances/{gid}/status", json={"status": "In Progress"})
        self.assertEqual(anonymous.status_code, 401)
        citizen = self.client.post(
            f"/api/grievances/{gid}/status", headers=self.login("citizen"),
            json={"status": "In Progress"},
        )
        self.assertEqual(citizen.status_code, 403)
        with main.db() as conn:
            status = conn.execute("SELECT status FROM grievances WHERE id=?", (gid,)).fetchone()["status"]
        self.assertEqual(status, "Assigned")

    def test_dashboard_requires_login(self):
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)

    def test_citizen_cannot_access_officer_dashboard(self):
        self.assertEqual(self.client.get("/api/dashboard", headers=self.login("citizen")).status_code, 403)


    def test_supervisor_login_and_staff_dashboard_access(self):
        from unittest.mock import patch
        with patch.object(main, "DEMO_SUPERVISOR_ID", "supervisor@demo.gov"), patch.object(main, "DEMO_SUPERVISOR_PASSWORD", "Supervisor@123"):
            response = self.client.post('/api/auth/login', json={
                'role':'supervisor', 'identifier':'supervisor@demo.gov', 'password':'Supervisor@123'
            })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['role'], 'supervisor')
        headers = {'Authorization':'Bearer '+response.json()['access_token']}
        self.assertEqual(self.client.get('/api/dashboard', headers=headers).status_code, 200)

    def test_officer_role_cannot_be_escalated_by_role_field(self):
        response = self.client.post('/api/auth/login', json={
            'role':'supervisor', 'identifier':'officer@demo.gov', 'password':'Officer@123'
        })
        self.assertEqual(response.status_code, 401)


    def test_supervisor_login_is_disabled_until_secret_is_configured(self):
        from unittest.mock import patch
        with patch.object(main, "DEMO_SUPERVISOR_ID", "supervisor@demo.gov"), patch.object(main, "DEMO_SUPERVISOR_PASSWORD", ""):
            response = self.client.post('/api/auth/login', json={
                'role':'supervisor', 'identifier':'supervisor@demo.gov', 'password':'anything'
            })
        self.assertEqual(response.status_code, 401)

    def test_officer_dashboard_and_agent_queue_are_department_scoped(self):
        with main.db() as conn:
            main.add_grievance(conn, 'Scoped Test Citizen', 'English', 'ELECTRICITY',
                               'Street light outage in Ward 123', 'Ward 123', 'Medium', seed=True)
        headers = self.login('officer')
        dashboard = self.client.get('/api/dashboard', headers=headers)
        self.assertEqual(dashboard.status_code, 200)
        self.assertTrue(all(x['department'] == 'Water Department' for x in dashboard.json()['grievances']))
        queue = self.client.get('/api/agent/queue', headers=headers)
        self.assertEqual(queue.status_code, 200)
        self.assertTrue(all(x['department'] == 'Water Department' for x in queue.json()['items']))


    def test_global_sla_scan_requires_supervisor_role(self):
        officer_headers = self.login('officer')
        self.assertEqual(self.client.post('/api/agent/sla/scan', headers=officer_headers).status_code, 403)
        supervisor_headers = self.login('supervisor')
        response = self.client.post('/api/agent/sla/scan', headers=supervisor_headers)
        self.assertEqual(response.status_code, 200, response.text)

    def test_selected_department_scopes_officer_dashboard_and_queue(self):
        with main.db() as conn:
            water_id = main.add_grievance(conn, "Water Citizen", "English", "WATER",
                "Water supply stopped in Ward 11", "Ward 11", "High", seed=True)
            electricity_id = main.add_grievance(conn, "Electricity Citizen", "English", "ELECTRICITY",
                "Street light outage in Ward 12", "Ward 12", "Medium", seed=True)
        login = self.client.post("/api/auth/login", json={
            "role":"officer", "identifier":"officer@demo.gov", "password":"Officer@123",
            "department":"Electricity Department"
        })
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(login.json()["department"], "Electricity Department")
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        dashboard = self.client.get("/api/dashboard", headers=headers)
        self.assertEqual(dashboard.status_code, 200)
        self.assertTrue(all(row["department"] == "Electricity Department" for row in dashboard.json()["grievances"]))
        self.assertIn(electricity_id, [row["id"] for row in dashboard.json()["grievances"]])
        self.assertNotIn(water_id, [row["id"] for row in dashboard.json()["grievances"]])
        queue = self.client.get("/api/agent/queue", headers=headers)
        self.assertEqual(queue.status_code, 200)
        self.assertTrue(all(row["department"] == "Electricity Department" for row in queue.json()["items"]))

    def test_officer_can_access_dashboard(self):
        self.assertEqual(self.client.get("/api/dashboard", headers=self.login("officer")).status_code, 200)

    def test_officer_can_use_shared_agent_desk_intake(self):
        headers = self.login("officer")
        response = self.client.post("/api/agent/analyze", headers=headers,
                                    json={"text": "Water supply has stopped", "language": "English"})
        self.assertEqual(response.status_code, 200)

    def test_citizen_can_use_intake_analysis(self):
        headers = self.login("citizen")
        response = self.client.post("/api/agent/analyze", headers=headers,
                                    json={"text": "Water supply has stopped", "language": "English"})
        self.assertEqual(response.status_code, 200)

    def test_new_citizen_registration_and_tracking(self):
        import uuid
        email = f"citizen-{uuid.uuid4().hex[:10]}@example.test"
        phone = "9" + str(uuid.uuid4().int)[:9]
        from unittest.mock import patch
        with patch("main._send_otp_to_available_channels", return_value=["email"]) as sender:
            start = self.client.post("/api/auth/citizen/register/start", json={
                "full_name": "Registered Citizen", "email": email, "phone": phone
            })
        self.assertEqual(start.status_code, 200)
        self.assertEqual(start.json()["delivery_mode"], "external")
        self.assertNotIn("development_otp", start.json())
        sender.assert_called_once()
        otp = sender.call_args.args[3]
        verify = self.client.post("/api/auth/citizen/verify-registration", json={
            "email": email, "phone": phone, "otp": otp
        })
        self.assertEqual(verify.status_code, 200)
        with main.db() as conn:
            saved = conn.execute("SELECT email_verified, phone_verified FROM citizen_users WHERE email=?", (email,)).fetchone()
        self.assertEqual(saved["email_verified"], 1)
        self.assertEqual(saved["phone_verified"], 0)
        headers = {"Authorization": "Bearer " + verify.json()["access_token"]}
        tracking = self.client.get("/api/citizen/my-grievances", headers=headers)
        self.assertEqual(tracking.status_code, 200)
        self.assertEqual(tracking.json()["grievances"], [])


    def test_demo_citizen_login_has_owner_id_for_my_grievances(self):
        headers = self.login("citizen")
        me = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me.status_code, 200)
        self.assertIsNotNone(me.json().get("citizen_id"))
        with main.db() as conn:
            owner = conn.execute("SELECT id FROM citizen_users WHERE email='citizen@demo.gov'").fetchone()
        self.assertIsNotNone(owner)
        self.assertEqual(owner["id"], me.json()["citizen_id"])
        tracking = self.client.get("/api/citizen/my-grievances", headers=headers)
        self.assertEqual(tracking.status_code, 200)

    def test_demo_citizen_login_backfills_legacy_submission_links(self):
        with main.db() as conn:
            gid = main.add_grievance(conn, "Demo Citizen", "English", "WATER",
                "Water supply stopped in Ward 91", "Ward 91", "Medium", seed=True)
            conn.execute("INSERT INTO grievance_idempotency(scope,idempotency_key,payload_hash,response_json,created_at,grievance_id) VALUES(?,?,?,?,?,?)",
                         ("citizen@demo.gov", "legacy-demo-key-123456", "legacy-hash", "{}", "2026-12-15T00:00:00", gid))
        headers = self.login("citizen")
        tracking = self.client.get("/api/citizen/my-grievances", headers=headers)
        self.assertEqual(tracking.status_code, 200)
        self.assertIn(gid, [row["id"] for row in tracking.json()["grievances"]])

    def test_auth_me_and_logout_revoke_session(self):
        headers = self.login("citizen")
        me = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "citizen")
        logged_out = self.client.post("/api/auth/logout", headers=headers)
        self.assertEqual(logged_out.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=headers).status_code, 401)

    def test_expired_session_is_rejected_and_removed(self):
        import time
        token = "expired-session-test"
        main.AUTH_SESSIONS[token] = {
            "role": "citizen", "identifier": "expired@example.test",
            "department": "", "anonymous": False, "expires": time.time() - 10,
        }
        response = self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + token})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(token, main.AUTH_SESSIONS)

    def test_existing_citizen_can_login_with_email_otp(self):
        import uuid
        email = f"otp-login-{uuid.uuid4().hex[:10]}@example.test"
        phone = "9" + str(uuid.uuid4().int)[:9]
        with main.db() as conn:
            conn.execute(
                "INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                ("OTP Login Citizen", email, phone, 1, 0, "2026-12-14T00:00:00"),
            )
        from unittest.mock import patch
        with patch("main._send_otp_to_available_channels", return_value=["email"]) as sender:
            start = self.client.post("/api/auth/citizen/otp-login/start", json={
                "full_name": "Ignored", "email": email, "phone": phone,
            })
        self.assertEqual(start.status_code, 200, start.text)
        otp = sender.call_args.args[3]
        verify = self.client.post("/api/auth/citizen/otp-login/verify", json={
            "email": email, "phone": phone, "otp": otp,
        })
        self.assertEqual(verify.status_code, 200, verify.text)
        self.assertEqual(verify.json()["role"], "citizen")
        headers = {"Authorization": "Bearer " + verify.json()["access_token"]}
        self.assertEqual(self.client.get("/api/auth/me", headers=headers).status_code, 200)

    def test_otp_login_does_not_disclose_unknown_account(self):
        response = self.client.post("/api/auth/citizen/otp-login/start", json={
            "full_name": "Unknown", "email": "missing@example.test", "phone": "9999999999",
        })
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("development_otp", response.text)

    def test_otp_delivery_is_email_only(self):
        from unittest.mock import patch
        with patch("main._provider_settings", return_value={
            "brevo_key": "test-key", "brevo_sender": "verified@example.test", "brevo_name": "CivicResolve"
        }), patch("main._send_email", return_value=(True, "sent")) as email_sender:
            delivered = main._send_otp_to_available_channels("citizen@example.test", "+919999999999", "Citizen", "123456")
        self.assertEqual(delivered, ["email"])
        email_sender.assert_called_once()


    def test_agent_sensitive_endpoints_require_authentication(self):
        # Aggregated incident locations, mock integration receiver, and paid transcription
        # must not be callable anonymously.
        self.assertEqual(self.client.get("/api/agent/hotspots").status_code, 401)
        self.assertEqual(self.client.post("/api/mock/webhook/D002", json={"event":"test"}).status_code, 401)
        self.assertEqual(self.client.post("/api/agent/transcribe", json={"audio_base64":"", "mime_type":"audio/webm", "language":"Marathi"}).status_code, 401)

    def test_sensitive_agent_endpoints_reject_citizen_for_officer_only_actions(self):
        headers = self.login("citizen")
        self.assertEqual(self.client.get("/api/agent/hotspots", headers=headers).status_code, 403)
        self.assertEqual(self.client.post("/api/mock/webhook/D002", headers=headers, json={"event":"test"}).status_code, 403)

    def test_officer_can_access_agent_hotspots_and_mock_receiver(self):
        headers = self.login("officer")
        self.assertEqual(self.client.get("/api/agent/hotspots", headers=headers).status_code, 200)
        response = self.client.post("/api/mock/webhook/D002", headers=headers, json={"event":"test"})
        self.assertEqual(response.status_code, 403)
        supervisor_headers = self.login("supervisor")
        response = self.client.post("/api/mock/webhook/D002", headers=supervisor_headers, json={"event":"test"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["received"])

    def test_agent_explain_requires_officer_authentication(self):
        response = self.client.get("/api/agent/grievances/CR-NOTREAL/explain")
        self.assertEqual(response.status_code, 401)
        citizen_response = self.client.get("/api/agent/grievances/CR-NOTREAL/explain", headers=self.login("citizen"))
        self.assertEqual(citizen_response.status_code, 403)

    def test_citizen_cannot_track_another_citizens_case(self):
        import uuid
        token = "test-owner-" + uuid.uuid4().hex
        with main.db() as conn:
            cur = conn.execute("INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                               ("Owner Test", token+"@example.test", "8"+str(uuid.uuid4().int)[:9], 1, 0, "2026-12-14T00:00:00"))
            owner_id = cur.lastrowid
            gid = main.add_grievance(conn, "Other Citizen", "English", "WATER", "Water supply stopped", "Ward 5", "High", seed=True)
            conn.execute("INSERT OR REPLACE INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)", (gid, owner_id + 999999))
        main.AUTH_SESSIONS[token] = {"role":"citizen", "citizen_id":owner_id, "identifier":token+"@example.test", "expires":9999999999}
        headers = {"Authorization":"Bearer "+token}
        response = self.client.get(f"/api/agent/track/{gid}", headers=headers)
        self.assertEqual(response.status_code, 403)
        dispute = self.client.post(f"/api/agent/grievances/{gid}/dispute", headers=headers, json={"reason":"not mine"})
        self.assertEqual(dispute.status_code, 403)
        main.AUTH_SESSIONS.pop(token, None)

    def test_auth_rate_limit_bucket_pruning_removes_stale_ip_entries(self):
        main._AUTH_RATE_BUCKETS[('login', 'old-ip')].append(1.0)
        main._AUTH_RATE_BUCKETS[('otp-request', 'active-ip')].append(590.0)
        main._prune_auth_rate_buckets(now=602.0)
        self.assertNotIn(('login', 'old-ip'), main._AUTH_RATE_BUCKETS)
        self.assertIn(('otp-request', 'active-ip'), main._AUTH_RATE_BUCKETS)

    def test_auth_rate_limit_bucket_count_is_bounded(self):
        main._AUTH_RATE_BUCKETS.clear()
        main._AUTH_RATE_BUCKET_MAX_KEYS = 8
        try:
            for i in range(12):
                main._AUTH_RATE_BUCKETS[('login', f'ip-{i}')].append(float(i + 1))
            main._prune_auth_rate_buckets(now=20.0)
            self.assertLessEqual(len(main._AUTH_RATE_BUCKETS), 8)
            self.assertNotIn(('login', 'ip-0'), main._AUTH_RATE_BUCKETS)
        finally:
            main._AUTH_RATE_BUCKET_MAX_KEYS = 4096

if __name__ == "__main__":
    unittest.main()

class AuthSessionMemoryTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from fastapi.testclient import TestClient
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.main_db_patch = patch.object(main, "DB", self.db_path)
        self.agent_db_patch = patch.object(agentic, "DB", self.db_path)
        self.main_db_patch.start()
        self.agent_db_patch.start()
        main.init_db()
        agentic.init_agent_db()
        self.original_sessions = dict(main.AUTH_SESSIONS)
        main.AUTH_SESSIONS.clear()
        self.client = TestClient(main.app)

    def tearDown(self):
        main.AUTH_SESSIONS.clear()
        main.AUTH_SESSIONS.update(self.original_sessions)
        self.main_db_patch.stop()
        self.agent_db_patch.stop()
        try:
            os.remove(self.db_path)
        except OSError:
            pass

    def test_auth_session_pruning_removes_expired_and_malformed_entries(self):
        main.AUTH_SESSIONS.update({
            "expired": {"role": "citizen", "expires": 99},
            "malformed": {"role": "citizen", "expires": "not-a-time"},
            "active": {"role": "officer", "expires": 101},
        })
        main._prune_auth_sessions(now=100)
        self.assertEqual(list(main.AUTH_SESSIONS), ["active"])

    def test_auth_session_store_enforces_configured_memory_cap(self):
        from unittest.mock import patch
        with patch.object(main, "_AUTH_SESSION_MAX_KEYS", 2):
            main._store_auth_session("one", {"expires": 9999999999})
            main._store_auth_session("two", {"expires": 9999999999})
            main._store_auth_session("three", {"expires": 9999999999})
        self.assertEqual(list(main.AUTH_SESSIONS), ["two", "three"])
        self.assertLessEqual(len(main.AUTH_SESSIONS), 2)

    def test_citizen_live_timeline_is_owner_scoped_and_hides_internal_audit_reasoning(self):
        import time
        with main.db() as conn:
            owner_id = conn.execute(
                "INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                ("Timeline Owner", "timeline-owner@example.test", "9333333333", 1, 0, "2026-12-14T00:00:00"),
            ).lastrowid
            gid = main.add_grievance(
                conn, "Timeline Owner", "English", "WATER",
                "Water supply stopped in Ward 123", "Ward 123", "Medium", seed=True,
            )
            conn.execute("INSERT INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)", (gid, owner_id))
            main.audit(conn, gid, "HUMAN_OFFICER", "admin-console", 1.0, "STATUS_UPDATED", "Staff changed status to In Progress. Private internal note.")
        token = "timeline-owner-session"
        main._store_auth_session(token, {"role":"citizen", "identifier":"timeline-owner@example.test", "citizen_id":owner_id, "full_name":"Timeline Owner", "department":"", "anonymous":False, "expires":time.time()+3600})
        owner_headers = {"Authorization":f"Bearer {token}"}
        timeline = self.client.get(f"/api/citizen/my-grievances/{gid}/timeline", headers=owner_headers)
        self.assertEqual(timeline.status_code, 200, timeline.text)
        payload = timeline.json()
        self.assertEqual(payload["current_status"], "Assigned")
        self.assertTrue(any(event["title"] == "Status changed to In Progress" for event in payload["events"]))
        self.assertNotIn("Private internal note", timeline.text)
        denied = self.client.get(f"/api/citizen/my-grievances/{gid}/timeline", headers={"Authorization":"Bearer unknown-citizen-session"})
        self.assertEqual(denied.status_code, 401)

    def test_citizen_tracking_and_dispute_are_isolated_between_accounts(self):
        """A citizen must never see or reopen another citizen's grievance."""
        import time
        with main.db() as conn:
            owner_id = conn.execute(
                "INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                ("Owner Citizen", "owner@example.test", "9111111111", 1, 0, "2026-12-14T00:00:00"),
            ).lastrowid
            other_id = conn.execute(
                "INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                ("Other Citizen", "other@example.test", "9222222222", 1, 0, "2026-12-14T00:00:00"),
            ).lastrowid
            gid = main.add_grievance(
                conn, "Owner Citizen", "English", "WATER",
                "Water supply stopped in Ward 987", "Ward 987", "Medium", seed=True,
            )
            conn.execute("UPDATE grievances SET status='Resolved' WHERE id=?", (gid,))
            conn.execute("INSERT INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)", (gid, owner_id))
        owner_token, other_token = "owner-session", "other-session"
        expiry = time.time() + 3600
        main._store_auth_session(owner_token, {"role":"citizen", "identifier":"owner@example.test", "citizen_id":owner_id, "full_name":"Owner Citizen", "department":"", "anonymous":False, "expires":expiry})
        main._store_auth_session(other_token, {"role":"citizen", "identifier":"other@example.test", "citizen_id":other_id, "full_name":"Other Citizen", "department":"", "anonymous":False, "expires":expiry})
        owner_headers = {"Authorization":f"Bearer {owner_token}"}
        other_headers = {"Authorization":f"Bearer {other_token}"}

        owner_tracking = self.client.get("/api/citizen/my-grievances", headers=owner_headers)
        other_tracking = self.client.get("/api/citizen/my-grievances", headers=other_headers)
        self.assertEqual(owner_tracking.status_code, 200)
        self.assertEqual([g["id"] for g in owner_tracking.json()["grievances"]], [gid])
        self.assertEqual(other_tracking.status_code, 200)
        self.assertEqual(other_tracking.json()["grievances"], [])

        denied = self.client.post(f"/api/grievances/{gid}/dispute", headers=other_headers,
                                  json={"reason":"This is not my case"})
        self.assertEqual(denied.status_code, 403)
        allowed = self.client.post(f"/api/grievances/{gid}/dispute", headers=owner_headers,
                                   json={"reason":"The issue is still present"})
        self.assertEqual(allowed.status_code, 200, allowed.text)
        with main.db() as conn:
            status = conn.execute("SELECT status FROM grievances WHERE id=?", (gid,)).fetchone()["status"]
        self.assertEqual(status, "Human Review")

    def test_citizen_duplicate_preview_suggests_same_category_and_area_without_creating_ticket(self):
        with main.db() as conn:
            existing_id = main.add_grievance(
                conn, "Other Citizen", "English", "ROADS",
                "Large pothole causing damage near the primary school", "School Road Ward 5", "Medium", seed=True,
            )
            before = conn.execute("SELECT COUNT(*) n FROM grievances").fetchone()["n"]
        import time
        token = "duplicate-preview-citizen"
        main._store_auth_session(token, {"role":"citizen", "identifier":"dup@example.test", "citizen_id":1, "full_name":"Test Citizen", "department":"", "anonymous":False, "expires":time.time()+3600})
        response = self.client.post(
            "/api/grievances/duplicate-check", headers={"Authorization":f"Bearer {token}"},
            json={"description": "There is a big pothole near primary school on the road", "location": "School Road Ward 5"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(any(item["id"] == existing_id for item in response.json()["matches"]))
        with main.db() as conn:
            after = conn.execute("SELECT COUNT(*) n FROM grievances").fetchone()["n"]
        self.assertEqual(before, after)

    def test_duplicate_preview_is_citizen_authenticated(self):
        response = self.client.post(
            "/api/grievances/duplicate-check",
            json={"description": "Road pothole near the school", "location": "School Road"},
        )
        self.assertEqual(response.status_code, 401)

class SupervisorOtpAccountTests(unittest.TestCase):
    def setUp(self):
        import tempfile, os
        from unittest.mock import patch
        fd, self.db_path = tempfile.mkstemp(suffix='.db'); os.close(fd)
        self.main_db_patch = patch.object(main, 'DB', self.db_path); self.main_db_patch.start()
        main.init_db(); main._AUTH_RATE_BUCKETS.clear(); self.client = TestClient(main.app)

    def tearDown(self):
        self.main_db_patch.stop()
        try: os.remove(self.db_path)
        except OSError: pass

    def test_supervisor_can_create_first_account_and_login_using_email_otp(self):
        import uuid
        email = f'supervisor-{uuid.uuid4().hex[:8]}@example.test'
        with patch('main._send_otp_to_available_channels', return_value=['email']) as sender:
            start = self.client.post('/api/auth/supervisor/register/start', json={'full_name':'Test Supervisor','email':email})
        self.assertEqual(start.status_code, 200, start.text)
        otp = sender.call_args.args[3]
        verify = self.client.post('/api/auth/supervisor/register/verify', json={'email':email,'otp':otp})
        self.assertEqual(verify.status_code, 200, verify.text)
        self.assertEqual(verify.json()['role'], 'supervisor')
        headers = {'Authorization':'Bearer '+verify.json()['access_token']}
        self.assertEqual(self.client.get('/api/dashboard', headers=headers).status_code, 200)
        with patch('main._send_otp_to_available_channels', return_value=['email']) as login_sender:
            login_start = self.client.post('/api/auth/supervisor/otp-login/start', json={'email':email})
        self.assertEqual(login_start.status_code, 200, login_start.text)
        login_otp = login_sender.call_args.args[3]
        login = self.client.post('/api/auth/supervisor/otp-login/verify', json={'email':email,'otp':login_otp})
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(login.json()['role'], 'supervisor')

    def test_only_one_public_bootstrap_supervisor_account_can_be_created(self):
        import uuid
        first = f'first-{uuid.uuid4().hex[:8]}@example.test'
        second = f'second-{uuid.uuid4().hex[:8]}@example.test'
        with patch('main._send_otp_to_available_channels', return_value=['email']) as sender:
            self.assertEqual(self.client.post('/api/auth/supervisor/register/start', json={'full_name':'First Supervisor','email':first}).status_code, 200)
        otp = sender.call_args.args[3]
        self.assertEqual(self.client.post('/api/auth/supervisor/register/verify', json={'email':first,'otp':otp}).status_code, 200)
        denied = self.client.post('/api/auth/supervisor/register/start', json={'full_name':'Second Supervisor','email':second})
        self.assertEqual(denied.status_code, 409)

    def test_supervisor_registration_rejects_incorrect_otp(self):
        email = 'incorrect-supervisor@example.test'
        with patch('main._send_otp_to_available_channels', return_value=['email']):
            self.assertEqual(self.client.post('/api/auth/supervisor/register/start', json={'full_name':'Wrong OTP','email':email}).status_code, 200)
        bad = self.client.post('/api/auth/supervisor/register/verify', json={'email':email,'otp':'000000'})
        self.assertEqual(bad.status_code, 400)
        with main.db() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) n FROM supervisor_users').fetchone()['n'], 0)
