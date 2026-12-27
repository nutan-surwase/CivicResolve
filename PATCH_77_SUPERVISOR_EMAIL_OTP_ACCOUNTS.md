# Patch 77 — Supervisor account creation and email OTP login

## Scope
- Added a Supervisor-only **Create Supervisor account** flow and an **Already registered? Login with OTP** flow.
- Supervisor registration collects full name and official email address.
- Registration and every subsequent login require a 6-digit email OTP delivered through the existing Brevo email sender.
- Successful OTP verification creates an authenticated Supervisor session and opens the existing Supervisor workspace.
- No separate Officer/Supervisor authorization, approval, or permission-selection option was added to the UI.
- Officer sign-in and all Officer account management behavior remain unchanged.

## Bootstrap protection
- Public self-registration is limited to the first Supervisor account only. Once one Supervisor account is registered, additional public registrations are rejected and the registered Supervisor uses email OTP login.
- This avoids allowing any visitor to create unlimited privileged Supervisor accounts. The first account should be created by the organization’s designated Supervisor during controlled setup.

## Security and delivery
- OTP is 6 digits, expires after 5 minutes, and is stored as a hash using the existing OTP hashing helper and configured `CIVICRESOLVE_OTP_PEPPER`.
- Maximum 5 verification attempts per challenge; existing OTP request/verification rate limits apply.
- OTP is delivered through existing Brevo settings (`BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, optional `BREVO_SENDER_NAME`). No new API or environment variable is required.
- Supervisor email is unique in the `supervisor_users` table. Pending registrations and OTP challenges are stored separately from citizen accounts.
- Registered Supervisor login uses OTP only in the UI. The legacy environment-configured demo supervisor login endpoint remains for compatibility with existing demo/test workflows; it is not presented as the normal Supervisor UI flow.

## Validation
- Backend test suite: 232 passed.
- Added tests for first Supervisor registration, OTP verification, Supervisor dashboard access, existing-account OTP login, duplicate public registration rejection, and incorrect OTP rejection.
- Python compilation and frontend JavaScript syntax checks passed.
- Live Brevo delivery was mocked in automated tests; actual delivery must be confirmed after deployment with the configured Brevo credentials.
