# Patch 66 — Webhook Execution

## What changed
- Builds per-department webhook authentication headers from environment variables; credentials are never stored in the SQLite outbox or delivery log.
- Supports optional bearer authentication using `DEPARTMENT_WEBHOOK_D001_TOKEN` through `DEPARTMENT_WEBHOOK_D020_TOKEN`.
- Supports optional HMAC-SHA256 request signing using `DEPARTMENT_WEBHOOK_D001_SECRET` through `DEPARTMENT_WEBHOOK_D020_SECRET`.
- Adds stable `X-Idempotency-Key`, `X-CivicResolve-Event`, `Content-Type`, and `User-Agent` headers to every work-order delivery.
- Keeps HTTPS-only endpoint validation and rejects `.invalid` demo endpoints and URLs containing embedded credentials.
- Retry scheduling retains exponential backoff and respects numeric `Retry-After` responses up to one hour.
- Supervisor department-delivery reporting now includes delivery counts (sent, pending, retrying, failed), authentication configuration state, and mode without exposing URLs or secrets.

## Configure an authorised endpoint

Set the department URL and any credentials supplied by its endpoint owner in the backend deployment environment or a local untracked `.env` file:

```env
DEPARTMENT_WEBHOOK_D001=https://authorised-department.example.gov/work-orders
DEPARTMENT_WEBHOOK_D001_TOKEN=issued-bearer-token
DEPARTMENT_WEBHOOK_D001_SECRET=issued-hmac-secret
```

The token and HMAC secret are optional individually. If both are supplied, both authentication methods are sent. Repeat for each department that provides an authorised integration. Do not commit real values to source control.

## Delivery and retry semantics
- A 2xx response means the remote endpoint accepted the HTTP request; it does not prove that a staff member read or acted on the work order.
- `X-Idempotency-Key` is stable for the same event and work-order ID. The receiving service should persist and deduplicate this key.
- HMAC receivers should validate `X-CivicResolve-Signature` against the exact raw request body using the shared secret.
- Network errors and non-2xx responses are retried up to the outbox maximum (five attempts by default). Delay is exponential (30, 60, 120, 240 seconds...) and honours a numeric `Retry-After` value, capped at one hour.
- The supervisor endpoint `/api/supervisor/department-delivery` exposes aggregate delivery counts and whether authentication is configured, without returning endpoint URLs or credentials.

## Verification boundary
Automated tests use mocked HTTP responses and test credentials. No authorised government endpoint or credential was included in Patch 65, so live delivery to an actual department cannot be claimed as verified. Live verification requires the endpoint owner to provide the production URL, credentials, accepted payload schema, and preferably an acknowledgement contract.
