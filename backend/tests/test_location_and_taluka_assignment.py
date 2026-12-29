import io
import json
from types import SimpleNamespace

import agentic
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
    return {'Authorization': f"Bearer {response.json()['access_token']}"}


def test_location_taluka_master_contains_exactly_the_16_nanded_talukas():
    response = client.get('/api/location/talukas')
    assert response.status_code == 200
    data = response.json()
    assert data['district'] == 'Nanded'
    assert len(data['talukas']) == 16
    assert {row['taluka_name'] for row in data['talukas']} >= {'Nanded', 'Loha', 'Degloor', 'Mahur'}


def test_reverse_geocode_accepts_nanded_taluka_and_caches_result(monkeypatch):
    raw = {
        'display_name': 'Ward 1, Loha, Nanded, Maharashtra, India',
        'address': {'village': 'Ward 1', 'county': 'Loha', 'state_district': 'Nanded', 'state': 'Maharashtra', 'country': 'India'}
    }
    calls = []

    def fake_urlopen(request, timeout=12):
        calls.append(request.full_url)
        return io.BytesIO(json.dumps(raw).encode())

    monkeypatch.setattr(main.urllib.request, 'urlopen', fake_urlopen)
    main._NOMINATIM_LAST_REQUEST = 0
    with main.db() as conn:
        conn.execute("DELETE FROM geocode_cache WHERE cache_key=?", ('19.00000,77.00000',))
    first = client.get('/api/location/reverse?latitude=19&longitude=77')
    second = client.get('/api/location/reverse?latitude=19&longitude=77')
    assert first.status_code == 200, first.text
    assert first.json()['valid'] is True
    assert first.json()['taluka'] == 'Loha'
    assert first.json()['taluka_id'] == 'T008'
    assert second.json() == first.json()
    assert len(calls) == 1


def test_reverse_geocode_rejects_location_outside_nanded(monkeypatch):
    raw = {'display_name': 'Pune, Maharashtra, India', 'address': {'city': 'Pune', 'state_district': 'Pune', 'state': 'Maharashtra', 'country': 'India'}}
    monkeypatch.setattr(main.urllib.request, 'urlopen', lambda request, timeout=12: io.BytesIO(json.dumps(raw).encode()))
    main._NOMINATIM_LAST_REQUEST = 0
    with main.db() as conn:
        conn.execute("DELETE FROM geocode_cache WHERE cache_key=?", ('18.00000,73.00000',))
    response = client.get('/api/location/reverse?latitude=18&longitude=73')
    assert response.status_code == 200
    assert response.json()['valid'] is False


def test_grievance_submission_rejects_taluka_outside_master():
    login = client.post('/api/auth/login', json={
        'identifier': main.DEMO_CITIZEN_ID, 'password': main.DEMO_CITIZEN_PASSWORD, 'role': 'citizen'
    })
    assert login.status_code == 200, login.text
    headers = {'Authorization': f"Bearer {login.json()['access_token']}", 'Idempotency-Key': 'invalid-taluka-key-00001'}
    response = client.post('/api/grievances', json={
        'description': 'Water supply problem in the village', 'location': 'Village',
        'taluka_id': 'T999', 'confirmed': True
    }, headers=headers)
    assert response.status_code == 400
    assert '16 Nanded district talukas' in response.text


def test_workload_assignment_uses_least_open_cases_in_exact_department_and_taluka():
    headers = _supervisor_headers()
    payload = {'department': 'Water Supply Department', 'display_name': 'Taluka Assignment A', 'max_open_cases': 20, 'taluka_id': 'T008'}
    first = client.post('/api/supervisor/officers', headers=headers, json=payload)
    payload['display_name'] = 'Taluka Assignment B'
    second = client.post('/api/supervisor/officers', headers=headers, json=payload)
    payload['display_name'] = 'Different Taluka Officer'
    payload['taluka_id'] = 'T001'
    other_taluka = client.post('/api/supervisor/officers', headers=headers, json=payload)
    assert first.status_code == second.status_code == other_taluka.status_code == 200
    first_id, second_id = first.json()['officer_id'], second.json()['officer_id']
    with main.db() as conn:
        conn.execute("INSERT INTO grievances(id,assigned_to,status) VALUES(?,?,?)", ('LOAD-TEST-1', first_id, 'Assigned'))
        chosen, meta = agentic.select_workload_assignee(conn, 'D002', 'Water Supply Department', '', 'Loha')
        assert chosen == second_id
        assert meta['strategy'] == 'least_open_cases_same_department_taluka'
        assert meta['taluka'] == 'Loha'


def test_reverse_geocode_falls_back_to_photon_when_nominatim_is_unavailable(monkeypatch):
    photon = {
        "features": [{"properties": {
            "name": "Ward 1", "city": "Loha", "county": "Loha", "district": "Nanded",
            "state": "Maharashtra", "country": "India"
        }}]
    }
    calls = []

    def fake_urlopen(request, timeout=12):
        calls.append(request.full_url)
        if "nominatim.test" in request.full_url:
            raise OSError("simulated primary provider outage")
        return io.BytesIO(json.dumps(photon).encode())

    monkeypatch.setenv("NOMINATIM_BASE_URL", "https://nominatim.test")
    monkeypatch.setenv("PHOTON_BASE_URL", "https://photon.test")
    monkeypatch.setattr(main.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(main.time, "sleep", lambda _seconds: None)
    main._NOMINATIM_LAST_REQUEST = 0
    with main.db() as conn:
        conn.execute("DELETE FROM geocode_cache WHERE cache_key=?", ("19.12345,77.12345",))

    response = client.get("/api/location/reverse?latitude=19.12345&longitude=77.12345")

    assert response.status_code == 200, response.text
    assert response.json()["valid"] is True
    assert response.json()["taluka"] == "Loha"
    assert response.json()["locality"] == "Ward 1"
    assert len(calls) == 2
    assert "nominatim.test/reverse" in calls[0]
    assert "photon.test/reverse" in calls[1]


def test_reverse_geocode_returns_manual_fallback_when_both_providers_fail(monkeypatch, caplog):
    calls = []

    def failing_urlopen(request, timeout=12):
        calls.append(request.full_url)
        raise OSError("simulated provider outage")

    monkeypatch.setenv("NOMINATIM_BASE_URL", "https://nominatim.test")
    monkeypatch.setenv("PHOTON_BASE_URL", "https://photon.test")
    monkeypatch.setattr(main.urllib.request, "urlopen", failing_urlopen)
    monkeypatch.setattr(main.time, "sleep", lambda _seconds: None)
    main._NOMINATIM_LAST_REQUEST = 0

    response = client.get("/api/location/reverse?latitude=19.23456&longitude=77.23456")

    assert response.status_code == 503
    assert "choose your nanded taluka manually" in response.json()["detail"].lower()
    assert len(calls) == 2
    assert "Nominatim reverse geocoding failed" in caplog.text
    assert "Photon reverse geocoding fallback failed" in caplog.text
    assert "19.23456" not in caplog.text
    assert "77.23456" not in caplog.text
