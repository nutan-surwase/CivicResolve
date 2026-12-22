import main
from fastapi.testclient import TestClient

client = TestClient(main.app)


def _supervisor_headers():
    response = client.post('/api/auth/login', json={
        'identifier': main.DEMO_SUPERVISOR_ID,
        'password': main.DEMO_SUPERVISOR_PASSWORD,
        'role': 'supervisor'
    })
    assert response.status_code == 200, response.text
    token = response.json().get('token') or response.json().get('access_token')
    return {'Authorization': f'Bearer {token}'}


def test_officer_management_requires_supervisor():
    assert client.get('/api/supervisor/officers').status_code == 401


def test_supervisor_can_create_update_and_list_demo_officer():
    headers = _supervisor_headers()
    officer_id = 'TEST-OFFICER-001'
    created = client.post('/api/supervisor/officers', headers=headers, json={
        'officer_id': officer_id, 'department': 'Water Supply Department',
        'display_name': 'Test Officer (Demo)', 'max_open_cases': 7
    })
    assert created.status_code == 200, created.text
    updated = client.patch(f'/api/supervisor/officers/{officer_id}', headers=headers,
                           json={'availability': 'BUSY', 'max_open_cases': 9})
    assert updated.status_code == 200, updated.text
    listed = client.get('/api/supervisor/officers', headers=headers)
    officer = next(x for x in listed.json()['officers'] if x['officer_id'] == officer_id)
    assert officer['availability'] == 'BUSY'
    assert officer['max_open_cases'] == 9
    assert officer['is_demo'] == 1
    # Supervisor-managed officer changes must immediately affect automatic assignment.
    with main.db() as conn:
        roster = conn.execute('SELECT department_id, availability, max_open_cases FROM officer_roster WHERE officer_id=?', (officer_id,)).fetchone()
    assert roster is not None
    assert roster['department_id'] == 'D002'
    assert roster['availability'] == 'BUSY'
    assert roster['max_open_cases'] == 9


def test_non_demo_officer_requires_reference_and_verification_before_routing():
    headers = _supervisor_headers()
    missing_ref = client.post('/api/supervisor/officers', headers=headers, json={
        'officer_id': 'REAL-PENDING-001', 'department': 'Water Supply Department',
        'display_name': 'Verified Staff Record', 'is_demo': False
    })
    assert missing_ref.status_code == 400
    created = client.post('/api/supervisor/officers', headers=headers, json={
        'officer_id': 'REAL-PENDING-001', 'department': 'Water Supply Department',
        'display_name': 'Verified Staff Record', 'is_demo': False,
        'verification_reference': 'HR-REGISTER-REF-001'
    })
    assert created.status_code == 200, created.text
    assert created.json()['verification_status'] == 'PENDING'
    with main.db() as conn:
        row = conn.execute("SELECT is_demo,verification_status FROM officer_roster WHERE officer_id='REAL-PENDING-001'").fetchone()
        assert row['is_demo'] == 0 and row['verification_status'] == 'PENDING'
    verified = client.patch('/api/supervisor/officers/REAL-PENDING-001', headers=headers,
                            json={'verification_status': 'VERIFIED'})
    assert verified.status_code == 200, verified.text
    with main.db() as conn:
        row = conn.execute("SELECT is_demo,verification_status FROM officer_roster WHERE officer_id='REAL-PENDING-001'").fetchone()
        assert row['is_demo'] == 0 and row['verification_status'] == 'VERIFIED'
