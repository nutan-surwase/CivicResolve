from pathlib import Path

root = Path(__file__).resolve().parents[2]
main_path = root / "backend" / "main.py"
source = main_path.read_text(encoding="utf-8")

old_photon = '    district = properties.get("county") or properties.get("district") or ""\n    city = properties.get("city") or properties.get("town") or ""'
new_photon = '''    district_values = [properties.get("district"), properties.get("county")]
    district = next((value for value in district_values if _normalize_place(value) in {"nanded", "nandeddistrict"}), next((value for value in district_values if value), ""))
    city = properties.get("city") or properties.get("town") or ""'''
if old_photon in source:
    source = source.replace(old_photon, new_photon, 1)
elif 'district_values = [properties.get("district"), properties.get("county")]' not in source:
    raise SystemExit("Patch 80.1: Photon district mapping anchor not found")

old_check = '''    district = address.get("state_district") or address.get("district") or address.get("county") or ""
    state = address.get("state") or ""
    country = address.get("country") or ""
    district_ok = _normalize_place(district) in {"nanded", "nandeddistrict"}'''
new_check = '''    district_values = [address.get("state_district"), address.get("district"), address.get("county")]
    district = next((value for value in district_values if _normalize_place(value) in {"nanded", "nandeddistrict"}), next((value for value in district_values if value), ""))
    state = address.get("state") or ""
    country = address.get("country") or ""
    district_ok = any(_normalize_place(value) in {"nanded", "nandeddistrict"} for value in district_values)'''
if old_check in source:
    source = source.replace(old_check, new_check, 1)
elif 'district_values = [address.get("state_district"), address.get("district"), address.get("county")]' not in source:
    raise SystemExit("Patch 80.1: district validation anchor not found")
main_path.write_text(source, encoding="utf-8")

test_path = root / "backend" / "tests" / "test_location_and_taluka_assignment.py"
tests = test_path.read_text(encoding="utf-8")
tests = tests.replace('"name": "Ward 1", "city": "Loha", "county": "Nanded",\n            "state": "Maharashtra", "country": "India"',
                      '"name": "Ward 1", "city": "Loha", "county": "Loha", "district": "Nanded",\n            "state": "Maharashtra", "country": "India"', 1)
test_path.write_text(tests, encoding="utf-8")
print("Patch 80.1 applied: district validation accepts either Nanded district or county field.")
