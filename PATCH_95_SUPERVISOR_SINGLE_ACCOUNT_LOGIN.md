# Patch 95 — Supervisor single-account email/password login

## Changes
- Removed Supervisor self-registration UI and public registration endpoints.
- Removed Supervisor OTP login UI and public OTP login endpoints.
- Kept the existing role-based email/password login form for Supervisor.
- Pre-fills the configured authorized Supervisor email in the Supervisor login view.
- Removed the insecure built-in Supervisor password fallback. `DEMO_SUPERVISOR_PASSWORD` must be supplied as a hosting environment secret.
- Set the authorized Supervisor email in `.env.example` to `nutansurawase@gmail.com` and left the password blank.
- Deadline escalation email routing prioritizes `DEMO_SUPERVISOR_ID`, so it targets the same identity used for Supervisor login. `CIVICRESOLVE_SUPERVISOR_EMAIL` remains a fallback.
- Added `SUPERVISOR_LOGIN_SETUP.md` with deployment configuration guidance.

## Security notes
- No password is included in source code, `.env.example`, tests, or the ZIP.
- Rotate the password shared in chat before production use and enter the replacement directly in the hosting provider's secret/environment settings.
- Live email delivery still depends on valid Brevo credentials and sender configuration.

## Verification
- Python compilation: passed.
- Frontend JavaScript syntax check: passed.
- Supervisor-specific authentication tests: passed.
- Supervisor deadline notification tests: passed.
- AI / central-agent / RAG / workflow targeted regression tests: passed.
- Full suite was attempted but did not complete cleanly in this environment; see the handoff report before treating this ZIP as production-ready.
