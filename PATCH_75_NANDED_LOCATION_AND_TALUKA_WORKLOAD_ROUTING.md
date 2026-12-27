# Patch 75 — Nanded Location Verification & Taluka-Aware Officer Assignment

## Citizen location
- Adds a mandatory Nanded taluka selector backed by the existing 16-row `backend/data/talukas.csv` master.
- Adds browser GPS detection and a backend reverse-geocoding proxy using OpenStreetMap Nominatim.
- GPS results are accepted only when reverse geocoding identifies Maharashtra, India, Nanded district, and one of the 16 configured talukas.
- If GPS is unavailable or cannot confidently identify a taluka, citizens can select the taluka manually. The backend validates the submitted `taluka_id` against the master list.
- Reverse-geocode results are cached in SQLite. The proxy uses a configurable base URL and an application-identifying User-Agent, and enforces a minimum one-second gap between upstream requests in a process.
- The UI displays OpenStreetMap attribution.

## Officer assignment
- When department + taluka scoped managed officers exist, assignment considers only officers with that exact department and taluka.
- Selects the officer with the fewest currently open grievances; ties are broken by Officer ID for deterministic behaviour.
- Officers at maximum capacity are excluded. If no eligible officer exists in that exact taluka, the grievance stays in that department queue instead of being assigned to a different taluka.
- Legacy demo-roster assignment remains as a compatibility fallback only when no managed officers exist for that department.

## Nanded taluka master
The existing master list is retained: Nanded, Ardhapur, Mudkhed, Bhokar, Biloli, Degloor, Kandhar, Loha, Naigaon, Hadgaon, Kinwat, Mahur, Dharmabad, Umri, Himayatnagar, and Mukhed.

## Configuration
No API key is required for the public Nominatim endpoint. Optional backend environment variables:
- `NOMINATIM_BASE_URL` (default `https://nominatim.openstreetmap.org`)
- `NOMINATIM_USER_AGENT` (default identifies CivicResolve)

The public Nominatim service is capacity-limited. Keep total application traffic at or below one request per second, retain caching, display attribution, and be prepared to switch providers/base URL. This patch makes end-user-triggered reverse lookups only; it does not use autocomplete or bulk geocoding. See https://operations.osmfoundation.org/policies/nominatim/.

## Not included
Gemini API integration is not part of Patch 75; it remains a separate planned integration. Nominatim does not require a key.
