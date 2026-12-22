import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import agentic
import main


class DepartmentWorkloadDashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="civic-workload-dashboard-")
        self.db_path = os.path.join(self.tmp, "test.db")
        self.data_path = os.path.join(self.tmp, "data")
        shutil.copytree(agentic.DATA, self.data_path)
        self.p_main_db = patch.object(main, "DB", self.db_path)
        self.p_agent_db = patch.object(agentic, "DB", self.db_path)
        self.p_data = patch.object(agentic, "DATA", self.data_path)
        self.p_main_db.start(); self.p_agent_db.start(); self.p_data.start()
        main.init_db(); agentic.init_agent_db(); agentic.STORE.load()
        with main.db() as conn:
            conn.execute("DELETE FROM grievances")

    def tearDown(self):
        self.p_data.stop(); self.p_agent_db.stop(); self.p_main_db.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_pending_overdue_resolved_and_closed_counts(self):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        records = [
            ("PENDING", "Water Department", "Assigned", now, now + timedelta(days=3)),
            ("OVERDUE", "Water Department", "In Progress", now - timedelta(days=8), now - timedelta(days=2)),
            ("RESOLVED", "Water Department", "Resolved", now - timedelta(days=5), now - timedelta(days=1)),
            ("CLOSED", "Water Department", "Closed", now - timedelta(days=6), now - timedelta(days=2)),
            ("OTHER", "Electricity Department", "Assigned", now, now + timedelta(days=2)),
        ]
        with main.db() as conn:
            for gid, department, status, created, due in records:
                conn.execute("""INSERT INTO grievances
                    (id,name,language,category_id,category,description,location,urgency,status,department,
                     sensitive,duplicate_group,created_at,due_at,confidence,resolution,disputed,assigned_to)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (gid,"Demo Citizen","en","WATER","Water","Dashboard test","Demo Area","Medium",
                     status,department,0,None,created.isoformat(),due.isoformat(),0.9,"",0,""))
        result = agentic.officer_portal({"role": "supervisor"})
        water = next(x for x in result["department_workload"] if x["department"] == "Water Department")
        self.assertEqual(water["total"], 4)
        self.assertEqual(water["pending"], 2)
        self.assertEqual(water["overdue"], 1)
        self.assertEqual(water["resolved"], 1)
        self.assertEqual(water["closed"], 1)
        overdue_alerts = [a for a in result.get("department_alerts", [])
                          if a["department"] == "Water Department" and a["alert_type"] == "OVERDUE_BACKLOG"]
        self.assertEqual(len(overdue_alerts), 1)
        self.assertEqual(overdue_alerts[0]["severity"], "CRITICAL")
        self.assertIn("past their configured due date", overdue_alerts[0]["message"])

    def test_officer_workload_is_department_scoped(self):
        result = agentic.officer_portal({"role": "officer", "department": "Water Department"})
        self.assertTrue(all(x["department"] == "Water Department" for x in result["department_workload"]))
