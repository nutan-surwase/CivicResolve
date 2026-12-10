import unittest
from unittest.mock import patch
import agentic

class CsvSchemaTests(unittest.TestCase):
    def test_official_department_id_schema(self):
        dept_rows = [{"department_id":"D01", "department_name":"Water Department", "taluka":"Demo Taluka"}]
        cat_rows = [{"category_id":"WATER", "category_name":"Water Supply", "responsible_department_id":"D01",
                     "sla_days":"3", "sensitive":"false", "identity_hiding":"false"}]
        history_rows = [{"grievance_id":"H1", "complaint_text":"Water not supplied", "category_id":"WATER",
                         "location":"Ward 1", "resolution_days":"2", "resolution_text":"Supply restored"}]
        def fake_read(name):
            return {"department_directory.csv":dept_rows,
                    "grievance_category_master.csv":cat_rows,
                    "mock_grievance_history.csv":history_rows}.get(name, [])
        store = agentic.Store()
        with patch.object(agentic, "_read", side_effect=fake_read):
            store.load()
        self.assertEqual(store.cats["WATER"]["dept"], "Water Department")
        self.assertEqual(store.cats["WATER"]["dept_id"], "D01")
        self.assertEqual(store.cats["WATER"]["sla"], 3.0)
        self.assertEqual(store.history[0]["days"], 2.0)

class PolicySafetyTests(unittest.TestCase):
    def test_sensitive_category_never_auto_resolves(self):
        cat = {"id":"SAFE", "name":"Safety", "sensitive":True, "identity_hiding":False, "auto":True, "dept":"Review"}
        result = agentic.policy_gate(cat, {"sensitive":False}, 0.99, [], "routine words")
        self.assertEqual(result["decision"], "HUMAN_REVIEW")
        self.assertEqual(result["rule"], "R-SENSITIVE-NEVER-AUTOCLOSE")

    def test_identity_hiding_category_never_auto_resolves(self):
        cat = {"id":"SAFE", "name":"Safety", "sensitive":False, "identity_hiding":True, "auto":True, "dept":"Review"}
        result = agentic.policy_gate(cat, {"sensitive":False}, 0.99, [], "routine words")
        self.assertEqual(result["decision"], "HUMAN_REVIEW")

    def test_low_confidence_routes_to_human(self):
        cat = {"id":"WATER", "name":"Water", "sensitive":False, "identity_hiding":False, "auto":True, "dept":"Water"}
        result = agentic.policy_gate(cat, {"sensitive":False}, 0.01, [], "water issue")
        self.assertEqual(result["decision"], "HUMAN_REVIEW")
        self.assertEqual(result["rule"], "R-LOW-CONFIDENCE")

if __name__ == "__main__":
    unittest.main()
