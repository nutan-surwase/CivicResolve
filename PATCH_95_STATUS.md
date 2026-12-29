# Patch 95 Status

Supervisor single-account email/password login change implemented in source.

- Public Supervisor registration and OTP login endpoints removed.
- Supervisor frontend now uses the existing email/password form only.
- Supervisor login email is prefilled as `nutansurawase@gmail.com`.
- Password default removed; configure `DEMO_SUPERVISOR_PASSWORD` as a hosting secret.
- Deadline escalation recipient uses the authorized Supervisor login email first.
- No deployment or live environment changes performed.
- Password intentionally not stored in the project archive.

Targeted checks passed. Full backend suite did not finish cleanly in this execution environment; see the final handoff for exact test scope.
