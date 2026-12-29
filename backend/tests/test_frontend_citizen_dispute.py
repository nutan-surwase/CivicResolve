from pathlib import Path
import unittest


class CitizenDisputeFrontendTests(unittest.TestCase):
    def test_resolved_and_closed_cases_expose_dispute_action_in_tracking(self):
        app_js = (Path(__file__).resolve().parents[2] / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn('["Resolved","Closed"].includes(g.status)', app_js)
        self.assertIn('onclick="disputeGrievance', app_js)

    def test_citizen_submission_refreshes_table_and_returns_to_dashboard(self):
        app_js = (Path(__file__).resolve().parents[2] / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn('await loadCitizenTracking();navigate("citizenDashboard")', app_js)

    def test_dispute_action_validates_reason_and_refreshes_citizen_tracking(self):
        app_js = (Path(__file__).resolve().parents[2] / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn('if(!reason.trim())', app_js)
        self.assertIn('await loadCitizenTracking();', app_js)
        self.assertIn('encodeURIComponent(id)', app_js)


if __name__ == "__main__":
    unittest.main()
