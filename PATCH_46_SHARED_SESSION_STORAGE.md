# Patch 46 — Persistent Shared Session Storage

## Changes
- Replaced the process-local dictionary as the authoritative bearer-session store with persistent storage.
- Added `auth_sessions` SQLite table with expiry and last-seen timestamps.
- Stores only SHA-256 hashes of bearer tokens; raw tokens remain with the client.
- Login and citizen OTP verification session issuance now persist through the common session helper.
- Session resolution reads the shared store, enforces expiry, and updates last-seen time.
- Logout revokes the persistent session so other workers stop accepting it.
- Added optional Redis backend via `SESSION_REDIS_URL` for deployments spanning multiple hosts/workers. When Redis is configured but unavailable, authentication fails closed.
- Retained the in-process dictionary only as a compatibility cache for existing unit tests and local helpers; it is not authoritative when Redis is configured.
- Added regression tests for worker-cache loss, token hashing, logout revocation and expiry.

## Deployment
- Single host / shared durable volume: SQLite-backed sessions work when every worker uses the exact same `CIVICRESOLVE_DB_PATH` file on reliable shared storage.
- Multiple hosts: configure `SESSION_REDIS_URL` with a private, authenticated Redis service. Add the URL as a deployment secret; never commit it.
- Keep `SESSION_TTL_SECONDS` aligned with the desired login lifetime.
- This does not turn demo credentials into production identity management. Use a proper identity provider and strong password hashing before real public deployment.

## Verification
- Backend Python compilation: passed.
- Backend tests: 158 passed.
