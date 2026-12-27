# Patch 80 — GPS Reverse-Geocoding Resilience

## What changed
- Kept Nominatim as the primary reverse-geocoding provider.
- Added Photon as a secondary provider when Nominatim fails or returns an invalid response.
- Preserved the existing Nanded district, Maharashtra, India and 16-taluka validation before a location is accepted.
- Hardened district matching to accept Nanded in either the district or county field returned by the provider.
- Added warning logs containing only exception type and HTTP status. GPS coordinates are not written to these diagnostic logs.
- Kept the manual Nanded taluka selection as the final fallback when both providers are unavailable.
- Added optional provider URL and User-Agent overrides to `backend/.env.example`.

## Tests and verification
- Full backend regression suite: 238 passed.
- Python compilation: passed.
- Frontend JavaScript syntax checks: passed for app.js, agent.js, translations.js and audio-reader.js.
- HTML ID check: 171 IDs inspected; no duplicates.
- ZIP integrity check: passed.
- Added regression coverage for successful Photon fallback, district/county field variation, and safe manual fallback when both providers fail.

## External-service limitation
The public Photon demo endpoint is intended for occasional use and does not guarantee availability. Live calls to Nominatim and Photon, browser GPS permission, and a Render deployment were not performed in this offline verification. If both public providers are unavailable, citizens can still select one of the 16 Nanded talukas manually.

## Deployment
No changes were merged to `main`, and no Render deployment was triggered. This ZIP is prepared for review and user-controlled deployment.
