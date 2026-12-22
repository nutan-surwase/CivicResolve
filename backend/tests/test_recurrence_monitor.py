import os
import tempfile
import unittest
from unittest.mock import patch
import main
import agentic


class RecurrenceMonitorTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.main_patch = patch.object(main, "DB", self.path)
        self.agent_patch = patch.object(agentic, "DB", self.path)
        self.main_patch.start(); self.agent_patch.start()
        main.init_db(); agentic.init_agent_db()

    def tearDown(self):
        self.main_patch.stop(); self.agent_patch.stop()
        try: os.remove(self.path)
        except OSError: pass

    def test_repeated_category_and_locality_creates_human_review_alerts(self):
        with main.db() as conn:
            ids = [main.add_grievance(conn, "Demo Citizen", "English", "WATER",
                    f"Water supply interruption report {i}", "Ward 12 Market Road", "High", seed=True)
                   for i in range(3)]
        results = agentic.recurrence_scan(window_days=90, minimum_related=2)
        self.assertEqual(len(results), 3)
        self.assertTrue(all("recurrence_probability" in item for item in results))
        self.assertTrue(all(item["model_version"] in ("civicresolve-recurrence-logistic-v1", "rule-based-fallback") for item in results))
        with agentic.db() as conn:
            rows = conn.execute("SELECT * FROM recurrence_alerts").fetchall()
            self.assertEqual(len(rows), 3)
            self.assertTrue(all("Possible recurring issue" in row["message"] for row in rows))
            # The monitor must not auto-close or reject cases.
            statuses = conn.execute("SELECT status FROM grievances").fetchall()
            self.assertTrue(all(row["status"] not in ("Closed", "Rejected") for row in statuses))
        self.assertEqual(agentic.recurrence_scan(window_days=90, minimum_related=2), [])


if __name__ == "__main__":
    unittest.main()
