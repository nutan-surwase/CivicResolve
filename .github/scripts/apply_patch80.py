from pathlib import Path

root = Path(__file__).resolve().parents[2]
main_path = root / "backend" / "main.py"
source = main_path.read_text(encoding="utf-8")

old_import = "import sqlite3, json, re, os, uuid, secrets, hashlib, hmac, time, csv, urllib.request, urllib.parse, threading"
new_import = old_import + ", logging"
if old_import in source:
    source = source.replace(old_import, new_import, 1)
if 'logger = logging.getLogger("civicresolve.geocoding")' not in source:
    source = source.replace("ROOT = os.path.dirname(__file__)", 'logger = logging.getLogger("civicresolve.geocoding")\n\nROOT = os.path.dirname(__file__)', 1)

old = '''def _reverse_geocode_nominatim(latitude, longitude):
    global _NOMINATIM_LAST_REQUEST
    cache_key = f"{latitude:.5f},{longitude:.5f}"
    with db() as c:
        cached = c.execute("SELECT response_json FROM geocode_cache WHERE cache_key=?", (cache_key,)).fetchone()
        if cached:
            return json.loads(cached["response_json"])
    base = os.getenv("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org").rstrip("/")
    query = urllib.parse.urlencode({"lat": latitude, "lon": longitude, "format": "jsonv2", "zoom": 18, "addressdetails": 1})
    req = urllib.request.Request(f"{base}/reverse?{query}", headers={"User-Agent": _NOMINATIM_USER_AGENT, "Accept": "application/json"})
    with _NOMINATIM_LOCK:
        wait = 1.05 - (time.monotonic() - _NOMINATIM_LAST_REQUEST)
        if wait > 0:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=12) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise HTTPException(503, "Location lookup is temporarily unavailable. Please choose your Nanded taluka manually.") from exc
        _NOMINATIM_LAST_REQUEST = time.monotonic()
    address = raw.get("address") or {}
'''
new = '''def _reverse_geocode_photon(latitude, longitude):
    """Return a Nominatim-shaped address using Photon's GeoJSON response."""
    base = os.getenv("PHOTON_BASE_URL", "https://photon.komoot.io").rstrip("/")
    query = urllib.parse.urlencode({"lat": latitude, "lon": longitude, "lang": "en"})
    req = urllib.request.Request(f"{base}/reverse?{query}", headers={"User-Agent": _NOMINATIM_USER_AGENT, "Accept": "application/geo+json, application/json"})
    with urllib.request.urlopen(req, timeout=12) as response:
        payload = json.loads(response.read().decode("utf-8"))
    features = payload.get("features") or []
    if not features:
        raise ValueError("Photon returned no reverse-geocoding features")
    properties = features[0].get("properties") or {}
    district = properties.get("county") or properties.get("district") or ""
    city = properties.get("city") or properties.get("town") or ""
    locality = properties.get("locality") or properties.get("name") or ""
    address = {
        "state_district": district,
        "district": district,
        "state": properties.get("state") or "",
        "country": properties.get("country") or "",
        "county": properties.get("county") or "",
        "city_district": properties.get("district") or "",
        "municipality": properties.get("municipality") or "",
        "town": properties.get("town") or city,
        "village": properties.get("village") or locality,
        "city": city,
        "suburb": properties.get("suburb") or "",
    }
    display_name = ", ".join(str(value) for value in (locality, city, properties.get("county"), properties.get("state"), properties.get("country")) if value)
    return {"address": address, "display_name": display_name}


def _reverse_geocode_nominatim(latitude, longitude):
    global _NOMINATIM_LAST_REQUEST
    cache_key = f"{latitude:.5f},{longitude:.5f}"
    with db() as c:
        cached = c.execute("SELECT response_json FROM geocode_cache WHERE cache_key=?", (cache_key,)).fetchone()
        if cached:
            return json.loads(cached["response_json"])
    base = os.getenv("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org").rstrip("/")
    query = urllib.parse.urlencode({"lat": latitude, "lon": longitude, "format": "jsonv2", "zoom": 18, "addressdetails": 1})
    req = urllib.request.Request(f"{base}/reverse?{query}", headers={"User-Agent": _NOMINATIM_USER_AGENT, "Accept": "application/json"})
    with _NOMINATIM_LOCK:
        wait = 1.05 - (time.monotonic() - _NOMINATIM_LAST_REQUEST)
        if wait > 0:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=12) as response:
                raw = json.loads(response.read().decode("utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("address"), dict):
                raise ValueError("Nominatim returned an invalid reverse-geocoding response")
        except Exception as primary_error:
            logger.warning("Nominatim reverse geocoding failed; error_type=%s; http_status=%s", type(primary_error).__name__, getattr(primary_error, "code", None))
            _NOMINATIM_LAST_REQUEST = time.monotonic()
            wait = 1.05 - (time.monotonic() - _NOMINATIM_LAST_REQUEST)
            if wait > 0:
                time.sleep(wait)
            try:
                raw = _reverse_geocode_photon(latitude, longitude)
            except Exception as fallback_error:
                logger.warning("Photon reverse geocoding fallback failed; error_type=%s; http_status=%s", type(fallback_error).__name__, getattr(fallback_error, "code", None))
                _NOMINATIM_LAST_REQUEST = time.monotonic()
                raise HTTPException(503, "Location lookup is temporarily unavailable. Please choose your Nanded taluka manually.") from fallback_error
        _NOMINATIM_LAST_REQUEST = time.monotonic()
    address = raw.get("address") or {}
'''
if old in source:
    source = source.replace(old, new, 1)
elif "def _reverse_geocode_photon(" not in source:
    raise SystemExit("Patch 80: expected reverse-geocoder function block was not found")
main_path.write_text(source, encoding="utf-8")

test_path = root / "backend" / "tests" / "test_location_and_taluka_assignment.py"
tests = test_path.read_text(encoding="utf-8")
if "test_reverse_geocode_falls_back_to_photon_when_nominatim_is_unavailable" not in tests:
    tests += '''

def test_reverse_geocode_falls_back_to_photon_when_nominatim_is_unavailable(monkeypatch):
    photon = {
        "features": [{"properties": {
            "name": "Ward 1", "city": "Loha", "county": "Nanded",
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
'''
test_path.write_text(tests, encoding="utf-8")

env_path = root / "backend" / ".env.example"
env = env_path.read_text(encoding="utf-8")
if "PHOTON_BASE_URL=" not in env:
    env += '''

# Reverse geocoding: Nominatim primary with Photon fallback. Keep requests occasional.
NOMINATIM_BASE_URL=https://nominatim.openstreetmap.org
PHOTON_BASE_URL=https://photon.komoot.io
NOMINATIM_USER_AGENT=CivicResolve/1.0 (citizen grievance location verification)
'''
    env_path.write_text(env, encoding="utf-8")
print("Patch 80 applied: Nominatim primary, Photon fallback, safe diagnostics, and regression tests.")
