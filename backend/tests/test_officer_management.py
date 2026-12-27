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
    token = response.json().get('access_token')
    return {'Authorization': f'Bearer {token}'}


def test_officer_management_requires_supervisor():
    assert client.get('/api/supervisor/officers').status_code == 401


def test_department_taluka_list_is_scoped_to_selected_department():
    headers = _supervisor_headers()
    response = client.get('/api/supervisor/departments/D002/talukas', headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()['talukas']
    assert all(item['taluka_id'].startswith('T') for item in response.json()['talukas'])


def test_supervisor_creates_department_based_officer_credentials_and_login():
    headers = _supervisor_headers()
    created = client.post('/api/supervisor/officers', headers=headers, json={
        'department': 'Water Supply Department',
        'display_name': 'Test Officer Account',
        'max_open_cases': 7,
        'taluka_id': 'T001'
    })
    assert created.status_code == 200, created.text
    result = created.json()
    officer_id = result['officer_id']
    assert officer_id.startswith('D002-OFF-')
    assert result['initial_password'] == officer_id
    assert result['department_id'] == 'D002'
    assert result['taluka'] == 'Nanded'
    assert result['must_change_password'] is False

    with main.db() as conn:
        row = conn.execute('SELECT * FROM managed_officers WHERE officer_id=?', (officer_id,)).fetchone()
        assert row is not None
        assert row['password_hash'] != officer_id
        assert main._verify_officer_password(officer_id, row['password_hash'])
        assert row['department_id'] == 'D002'
        assert row['taluka_id'] == 'T001'
        assert row['taluka_name'] == 'Nanded'
        roster = conn.execute('SELECT department_id, availability, max_open_cases FROM officer_roster WHERE officer_id=?', (officer_id,)).fetchone()
        assert roster is not None
        assert roster['department_id'] == 'D002'
        assert roster['max_open_cases'] == 7

    login = client.post('/api/auth/login', json={
        'identifier': officer_id,
        'password': officer_id,
        'role': 'officer',
        'department': 'Water Supply Department'
    })
    assert login.status_code == 200, login.text
    assert login.json()['department'] == 'Water Supply Department'
    assert login.json()['user']['taluka'] == 'Nanded'
    assert login.json()['user']['must_change_password'] is False

    bad_login = client.post('/api/auth/login', json={
        'identifier': officer_id,
        'password': 'wrong-password',
        'role': 'officer',
        'department': 'Water Supply Department'
    })
    assert bad_login.status_code == 401


def test_officer_ids_are_unique_and_auto_increment_per_department():
    headers = _supervisor_headers()
    payload = {'department': 'Water Supply Department', 'display_name': 'Another Officer', 'max_open_cases': 5, 'taluka_id': 'T002'}
    first = client.post('/api/supervisor/officers', headers=headers, json=payload)
    second = client.post('/api/supervisor/officers', headers=headers, json=payload)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()['officer_id'] != second.json()['officer_id']


def test_invalid_taluka_for_department_is_rejected():
    headers = _supervisor_headers()
    response = client.post('/api/supervisor/officers', headers=headers, json={
        'department': 'Water Supply Department', 'display_name': 'Wrong Taluka',
        'max_open_cases': 5, 'taluka_id': 'T999'
    })
    assert response.status_code == 400
