import unittest
from fastapi.testclient import TestClient
import main

class RoleAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)

    def login(self, role):
        if role == "citizen":
            payload = {"role": "citizen", "identifier": "citizen@demo.gov", "password": "Citizen@123"}
        else:
            payload = {"role": "officer", "identifier": "officer@demo.gov", "password": "Officer@123", "department": "Water Department"}
        response = self.client.post("/api/auth/login", json=payload)
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def test_dashboard_requires_login(self):
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)

    def test_citizen_cannot_access_officer_dashboard(self):
        self.assertEqual(self.client.get("/api/dashboard", headers=self.login("citizen")).status_code, 403)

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
        headers = {"Authorization": "Bearer " + verify.json()["access_token"]}
        tracking = self.client.get("/api/citizen/my-grievances", headers=headers)
        self.assertEqual(tracking.status_code, 200)
        self.assertEqual(tracking.json()["grievances"], [])

if __name__ == "__main__":
    unittest.main()
