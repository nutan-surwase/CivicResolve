import sqlite3
import agentic


def _db():
    c = sqlite3.connect(':memory:')
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE officer_roster(officer_id TEXT PRIMARY KEY, department_id TEXT, department_name TEXT, display_name TEXT, availability TEXT, max_open_cases INTEGER, is_demo INTEGER, verification_status TEXT DEFAULT 'DEMO', verification_reference TEXT DEFAULT '')")
    c.execute('CREATE TABLE grievances(id TEXT, assigned_to TEXT, status TEXT)')
    c.executemany("INSERT INTO officer_roster(officer_id,department_id,department_name,display_name,availability,max_open_cases,is_demo) VALUES(?,?,?,?,?,?,1)", [
        ('OFF-D002-001','D002','Water Supply Department','Officer 1','AVAILABLE',10),
        ('OFF-D002-002','D002','Water Supply Department','Officer 2','AVAILABLE',10),
        ('OFF-D002-003','D002','Water Supply Department','Officer 3','ON_LEAVE',10),
    ])
    return c


def test_assigns_to_available_officer_with_lowest_workload_ratio():
    c = _db()
    c.executemany('INSERT INTO grievances VALUES(?,?,?)', [
        ('G1','OFF-D002-001','Assigned'), ('G2','OFF-D002-001','In Progress'),
        ('G3','OFF-D002-002','Assigned'),
    ])
    assignee, meta = agentic.select_workload_assignee(c, 'D002', 'Water Supply Department', 'OFF-D002-001')
    assert assignee == 'OFF-D002-002'
    assert meta['strategy'] == 'lowest_pending_workload_ratio'
    assert meta['pending_cases'] == 1


def test_resolved_cases_do_not_count_toward_workload():
    c = _db()
    c.executemany('INSERT INTO grievances VALUES(?,?,?)', [
        ('G1','OFF-D002-001','Resolved'), ('G2','OFF-D002-001','Closed'),
    ])
    assignee, meta = agentic.select_workload_assignee(c, 'D002', 'Water Supply Department', 'OFF-D002-001')
    assert assignee == 'OFF-D002-001'
    assert meta['pending_cases'] == 0


def test_falls_back_to_department_queue_when_all_officers_unavailable_or_full():
    c = _db()
    c.execute("UPDATE officer_roster SET availability='ON_LEAVE'")
    assignee, meta = agentic.select_workload_assignee(c, 'D002', 'Water Supply Department', 'OFF-D002-001')
    assert assignee == 'OFF-D002-001'
    assert meta['strategy'] == 'department_queue_fallback'
    assert meta['availability'] == 'NO_AVAILABLE_OFFICER'


def test_unverified_non_demo_officers_are_not_auto_assigned():
    c = _db()
    c.execute("INSERT INTO officer_roster(officer_id,department_id,department_name,display_name,availability,max_open_cases,is_demo,verification_status,verification_reference) VALUES(?,?,?,?,?,?,?,?,?)", ('REAL-PENDING-01','D002','Water Supply Department','Pending real officer','AVAILABLE',10,0,'PENDING','HR-REF-001'))
    assignee, meta = agentic.select_workload_assignee(c, 'D002', 'Water Supply Department', 'OFF-D002-001')
    assert assignee == 'OFF-D002-001'
    assert meta['is_demo'] == 1


def test_verified_non_demo_officer_can_receive_workload_assignment():
    c = _db()
    c.execute("INSERT INTO officer_roster(officer_id,department_id,department_name,display_name,availability,max_open_cases,is_demo,verification_status,verification_reference) VALUES(?,?,?,?,?,?,?,?,?)", ('REAL-VERIFIED-01','D002','Water Supply Department','Verified officer','AVAILABLE',10,0,'VERIFIED','HR-REF-002'))
    c.execute("UPDATE officer_roster SET availability='ON_LEAVE' WHERE is_demo=1")
    assignee, meta = agentic.select_workload_assignee(c, 'D002', 'Water Supply Department', 'DEPT-QUEUE-D002')
    assert assignee == 'REAL-VERIFIED-01'
    assert meta['is_demo'] == 0
