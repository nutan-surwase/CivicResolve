import unittest
from unittest.mock import patch

import main
import agentic
import central_agent


class CentralAgentToolSafetyTests(unittest.TestCase):
    def setUp(self):
        self._db = main.DB
        self._agent_db = agentic.DB
        main.init_db()
        agentic.init_agent_db()

    def test_tool_registry_is_role_scoped_and_read_only(self):
        self.assertEqual(
            {x["name"] for x in central_agent.tools_for_role("citizen")},
            {"list_my_grievances", "get_my_grievance"},
        )
        self.assertEqual(
            {x["name"] for x in central_agent.tools_for_role("officer")},
            {"list_department_queue", "get_department_grievance"},
        )
        supervisor_tools = {x["name"] for x in central_agent.tools_for_role("supervisor")}
        self.assertIn("get_system_overview", supervisor_tools)
        self.assertIn("get_production_readiness", supervisor_tools)
        for role in ("citizen", "officer", "supervisor"):
            for tool in central_agent.tools_for_role(role):
                self.assertNotRegex(tool["name"], r"submit|update|delete|assign|resolve|close|send")

    def test_citizen_can_only_read_linked_grievances(self):
        with main.db() as conn:
            gid = main.add_grievance(
                conn, "Central Agent Test", "English", "WATER",
                "Water supply stopped in Ward 81", "Ward 81", "Medium", seed=True,
            )
            conn.execute(
                "INSERT INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)",
                (gid, 111),
            )
        own = central_agent.execute_tool(
            "get_my_grievance", {"grievance_id": gid}, {"role": "citizen", "citizen_id": 111}
        )
        other = central_agent.execute_tool(
            "get_my_grievance", {"grievance_id": gid}, {"role": "citizen", "citizen_id": 222}
        )
        self.assertIn("grievance", own)
        self.assertIn("error", other)

    def test_officer_cannot_read_out_of_department_grievance(self):
        with main.db() as conn:
            gid = main.add_grievance(
                conn, "Central Agent Scope Test", "English", "ELECTRICITY",
                "Street light outage in Ward 82", "Ward 82", "Medium", seed=True,
            )
            row = conn.execute("SELECT department FROM grievances WHERE id=?", (gid,)).fetchone()
        result = central_agent.execute_tool(
            "get_department_grievance", {"grievance_id": gid},
            {"role": "officer", "department": "Water Department", "taluka": ""}
        )
        self.assertIn("error", result)

    def test_wrong_role_cannot_execute_tool(self):
        result = central_agent.execute_tool(
            "get_system_overview", {}, {"role": "officer", "department": "Water Department"}
        )
        self.assertIn("error", result)

    def test_central_chat_endpoint_requires_authenticated_session(self):
        from fastapi.testclient import TestClient
        client = TestClient(main.app)
        response = client.post(
            "/api/agent/central-chat",
            json={"message": "Show my grievances", "language": "English"},
        )
        self.assertEqual(response.status_code, 401)

    def test_production_readiness_tool_is_supervisor_only_and_sanitized(self):
        citizen = central_agent.execute_tool("get_production_readiness", {}, {"role": "citizen"})
        self.assertIn("error", citizen)
        result = central_agent.execute_tool("get_production_readiness", {}, {"role": "supervisor"})
        self.assertIn("overall_ready", result)
        self.assertFalse(result["overall_ready"])
        serialized = str(result)
        self.assertNotIn("GEMINI_API_KEY=", serialized)
        self.assertNotIn("DATABASE_URL=", serialized)

    def test_production_readiness_requires_real_production_controls(self):
        from production_readiness import evaluate_readiness
        result = evaluate_readiness({
            "CIVICRESOLVE_CORS_ORIGINS": "https://example.org",
            "SESSION_REDIS_URL": "redis://example.invalid/0",
            "CIVICRESOLVE_OTP_PEPPER": "x" * 40,
            "GEMINI_API_KEY": "g" * 30,
            "DATABASE_URL": "postgresql://user:secret@example.invalid/db",
        })
        checks = {item["id"]: item for item in result["checks"]}
        self.assertTrue(checks["exact_https_cors_allowlist"]["ready"])
        self.assertTrue(checks["shared_session_store"]["ready"])
        self.assertTrue(checks["otp_pepper"]["ready"])
        self.assertTrue(checks["gemini_configuration"]["ready"])
        self.assertFalse(checks["postgresql_data_layer"]["ready"])
        self.assertFalse(checks["demo_authentication_removed"]["ready"])
        self.assertFalse(result["overall_ready"])
        self.assertTrue(result["database_url_configured"])
        self.assertNotIn("secret", str(result))

    def test_production_readiness_endpoint_is_supervisor_only(self):
        from fastapi.testclient import TestClient
        import secrets
        client = TestClient(main.app)
        unauthenticated = client.get("/api/production/readiness")
        self.assertEqual(unauthenticated.status_code, 401)
        citizen_token = secrets.token_urlsafe(32)
        main._store_auth_session(citizen_token, {"role": "citizen", "citizen_id": 111,
            "identifier": "citizen-test@example.org", "department": "", "anonymous": False,
            "expires": __import__("time").time() + 600})
        forbidden = client.get("/api/production/readiness", headers={"Authorization": "Bearer " + citizen_token})
        self.assertEqual(forbidden.status_code, 403)
        supervisor_token = secrets.token_urlsafe(32)
        main._store_auth_session(supervisor_token, {"role": "supervisor", "supervisor_id": 1,
            "identifier": "supervisor-test@example.org", "department": "", "anonymous": False,
            "expires": __import__("time").time() + 600})
        allowed = client.get("/api/production/readiness", headers={"Authorization": "Bearer " + supervisor_token})
        self.assertEqual(allowed.status_code, 200)
        self.assertIn("overall_ready", allowed.json())

    def test_function_call_loop_does_not_execute_undeclared_tool(self):
        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload
            def raise_for_status(self):
                return None
            def json(self):
                return self._payload
        responses = [
            FakeResponse({"candidates":[{"content":{"role":"model","parts":[
                {"functionCall":{"name":"delete_all_records", "args":{}}}
            ]}}]}),
            FakeResponse({"candidates":[{"content":{"parts":[{"text":"I cannot perform that operation."}]}}]})
        ]
        with patch.object(central_agent, "API_KEY", "test-key-123456789"), \
             patch.object(central_agent.httpx, "post", side_effect=responses), \
             patch.object(central_agent, "execute_tool") as execute:
            result = central_agent.run_central_agent(
                "Delete all records", "English", {"role":"supervisor"}
            )
        execute.assert_not_called()
        self.assertEqual(result["tools_used"], [])
        self.assertEqual(result["answer"], "I cannot perform that operation.")

    def test_function_call_loop_uses_only_declared_read_tool(self):
        import central_agent
        from unittest.mock import patch
        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload
            def raise_for_status(self):
                return None
            def json(self):
                return self._payload
        responses = [
            FakeResponse({"candidates":[{"content":{"role":"model","parts":[
                {"functionCall":{"name":"get_system_overview","args":{}}}
            ]}}]}),
            FakeResponse({"candidates":[{"content":{"parts":[{"text":"There are no recorded grievances yet."}]}}]})
        ]
        with patch.object(central_agent, "API_KEY", "test-key-123456789"), \
             patch.object(central_agent.httpx, "post", side_effect=responses) as post, \
             patch.object(central_agent, "execute_tool", return_value={"statuses": [], "departments": []}) as execute:
            result = central_agent.run_central_agent(
                "Summarise the system", "English", {"role":"supervisor"}
            )
        self.assertEqual(result["answer"], "There are no recorded grievances yet.")
        self.assertEqual(result["tools_used"], ["get_system_overview"])
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(post.call_count, 2)
