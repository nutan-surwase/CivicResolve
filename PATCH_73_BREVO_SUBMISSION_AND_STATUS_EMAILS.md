# Patch 73 — Brevo submission and status emails

This patch builds on Patch 72 and reuses the existing Brevo transactional email integration. No second email provider or API key is required.

## Email behavior

- Citizen registration and OTP login continue to send a six-digit verification code through Brevo.
- After a verified citizen submits a grievance, the same Brevo integration sends a submission confirmation containing the grievance ID, initial status, and department (when assigned).
- When the grievance status changes, the citizen receives an email containing the grievance ID, new status, and department.
- Dispute/reopen status changes continue to use the same status notification flow.
- Email notifications use the existing durable outbox with retry/backoff and idempotency protections.

## Render backend environment variables

Set these on the backend service only. Never commit the real values to GitHub or put them in frontend files.

- `BREVO_API_KEY` — the existing Brevo API key
- `BREVO_SENDER_EMAIL` — the verified sender address in Brevo
- `BREVO_SENDER_NAME` — `CivicResolve`
- `CIVICRESOLVE_OTP_PEPPER` — a long random secret value
- `CIVICRESOLVE_CORS_ORIGINS` — the exact deployed frontend origin

The API key and verified sender are already used for OTP. The same credentials are reused for submission and status messages.

## Verification

Backend tests: `python -m unittest discover -s tests -v`

Patch 73 validation: 147 tests passed. Live delivery still requires the valid Brevo key and verified sender to be configured in the deployed backend environment.
