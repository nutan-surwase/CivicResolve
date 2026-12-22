# Patch 65 — Department Work-Order Execution

## What changed
- Work orders now carry a stable `WO-<grievance_id>` identifier and canonical department ID.
- Department-specific HTTPS endpoints can be configured with `DEPARTMENT_WEBHOOK_D001` through `DEPARTMENT_WEBHOOK_D020`.
- The legacy `WEBHOOK_URL` remains a fallback for explicitly configured test/integration deployments.
- Demo `.invalid` URLs are never called; HTTP endpoints are rejected.
- Delivery attempts are stored in the persistent outbox with retry/backoff, HTTP response status, attempt count, and successful endpoint-acceptance timestamp.
- Supervisor endpoint `GET /api/supervisor/department-delivery` reports per-department configuration and latest delivery state without exposing endpoint URLs or credentials.

## Delivery semantics
A successful HTTP 2xx response means the configured endpoint accepted the request. It does **not** prove that a department employee received, read, or acted on the work order. A department-side acknowledgement/callback would be required to verify downstream receipt and execution.

## Configuration
Set the relevant environment variable only after receiving an authorised endpoint from the department, for example:

`DEPARTMENT_WEBHOOK_D002=https://authorised-department.example.gov/work-orders`

Use HTTPS and keep credentials in deployment secrets, not CSV files or source control. No real department endpoint is supplied with this demo project; without configuration, work orders are retained locally and clearly marked `not_configured`.

## Validation
Automated tests cover department-specific endpoint selection, rejection of HTTP and `.invalid` URLs, local-only fallback, retry behavior, and recording of endpoint HTTP acceptance. Live delivery to an actual government endpoint remains unverified until an authorised endpoint and credentials are supplied and a real acknowledgement is received.
