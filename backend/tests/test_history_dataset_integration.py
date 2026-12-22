import unittest
from unittest.mock import patch

import agentic


class HistoricalDatasetIntegrationTests(unittest.TestCase):
    def test_uploaded_historical_dataset_is_loaded_as_case_memory(self):
        self.assertEqual(len(agentic.STORE.history), 800)
        first = agentic.STORE.history[0]
        self.assertTrue(first["id"].startswith("GRV-"))
        self.assertTrue(first["text"])
        self.assertTrue(first["taluka"])
        self.assertTrue(first["locality"])
        self.assertIn(",", first["loc"])
        self.assertIn(first["cat"], agentic.STORE.cats)
        self.assertEqual(first["data_origin"], "SYNTHETIC_DEMO")

    def test_uploaded_history_contains_all_16_talukas_and_30_categories(self):
        self.assertEqual(len({h["taluka"] for h in agentic.STORE.history if h.get("taluka")}), 16)
        self.assertEqual(len({h["cat"] for h in agentic.STORE.history if h.get("cat")}), 30)

    def test_sensitive_history_is_never_marked_ai_auto_closed(self):
        protected = [h for h in agentic.STORE.history if h.get("sensitive") or h.get("identity_hiding")]
        self.assertEqual(len(protected), 127)
        self.assertTrue(all(not h.get("ai_auto_closed") for h in protected))

    def test_loader_preserves_history_status_and_policy_metadata(self):
        rows = [{
            "grievance_id": "H-1", "complaint_text": "Child safety concern",
            "category_id": "C018", "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad", "submission_date": "2026-01-01",
            "resolution_date": "", "status": "In Progress", "priority": "CRITICAL",
            "sla_days": "1", "sensitive": "true", "identity_hiding": "true",
            "resolution_actor": "NOT_RESOLVED", "ai_auto_closed": "false",
            "data_origin": "SYNTHETIC_DEMO"
        }]
        def fake_read(name):
            if name == "grievance_category_master.csv":
                return [{"category_id":"C018","category_name":"Women and Child Welfare","sla_days":"1",
                         "sensitive":"true","identity_hiding":"true","auto_resolution":"false"}]
            if name == "mock_grievance_history.csv":
                return rows
            return []
        store = agentic.Store()
        with patch.object(agentic, "_read", side_effect=fake_read):
            store.load()
        self.assertEqual(store.history[0]["loc"], "Vazirabad, Nanded")
        self.assertEqual(store.history[0]["status"], "In Progress")
        self.assertEqual(store.history[0]["priority"], "CRITICAL")
        self.assertTrue(store.history[0]["sensitive"])
        self.assertFalse(store.history[0]["ai_auto_closed"])


if __name__ == "__main__":
    unittest.main()
