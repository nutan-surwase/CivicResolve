# Patch 67 — Automatic Escalation Notifications

## What changed
- Added a persistent department-scoped escalation-recipient registry.
- Supervisors can register a recipient name, role, canonical department ID and HTTPS webhook endpoint.
- New recipient records are `PENDING` and inactive. They receive no events until a supervisor explicitly verifies them with an independently obtained organisational reference.
- Supervisors can list, verify/activate and deactivate recipients through:
  - `GET /api/supervisor/escalation-recipients`
  - `POST /api/supervisor/escalation-recipients`
  - `POST /api/supervisor/escalation-recipients/{recipient_id}/verify`
  - `PATCH /api/supervisor/escalation-recipients/{recipient_id}/deactivate`
- Newly detected HIGH/BREACHED SLA escalation events are queued to every active, VERIFIED recipient registered for the grievance's department.
- Recipient deliveries use the existing durable webhook outbox, HMAC/bearer authentication configuration, idempotency headers, retry policy and delivery audit log.
- Supervisor UI now provides recipient registration and verification controls.
- No demo contacts or synthetic officer identities are automatically treated as verified escalation recipients.

## Verification boundary
Recipient verification is a supervisor attestation. The supervisor must independently confirm the recipient's official identity and endpoint through a trusted departmental channel before activation. The application does not independently validate government employment or endpoint ownership. A 2xx response confirms endpoint acceptance only, not that a human read or acted on the alert.

No real government recipient or endpoint was supplied. Tests verify routing and queue behaviour with controlled HTTPS test endpoints; live external notification is not claimed.

## Validation
- 218 backend tests passed.
- Python compilation passed.
- Frontend JavaScript syntax check passed.
- ZIP integrity checked after packaging.
