# Patch 76 — AI Deadline Reminders & Supervisor Escalation

## Requested workflow
- The AI deadline monitor checks unresolved grievances on the existing background scan cycle.
- During the configured final reminder window (default 24 hours), the assigned managed officer receives one persistent in-app notification for that grievance.
- If the configured grievance deadline passes while the case remains unresolved, an email is queued once for the Supervisor.
- Supervisor email delivery reuses the existing Brevo credentials and durable notification outbox/retry worker.
- The Supervisor decides any further restriction or disciplinary action. AI does not impose a penalty, disable an officer, or automatically reassign the grievance.
- The old Verified Escalation Recipients form is replaced in the Supervisor UI with an explanation of the automatic deadline workflow. The legacy registry/API remains for compatibility with unrelated integrations, but it is no longer required for SLA deadline escalation.

## Configuration
- `CIVICRESOLVE_SUPERVISOR_EMAIL`: official Supervisor email address; required for the deadline escalation email.
- `BREVO_API_KEY` and `BREVO_SENDER_EMAIL`: existing Brevo configuration is reused; no new email provider or API key is needed.
- `OFFICER_DEADLINE_REMINDER_HOURS`: optional reminder window; defaults to `24`.

## Notification behavior
- Officer reminder event key: `deadline-reminder:<grievance_id>` (deduplicated).
- Supervisor email event key: `supervisor-deadline:<grievance_id>` (deduplicated and retried by the existing outbox).
- Officers can read their own messages at `GET /api/officer/notifications`; the endpoint is scoped to the authenticated officer ID.
- Supervisor emails include grievance ID, department, assigned officer, deadline and current status.
- The existing background scheduler runs the monitor every `AGENT_SCAN_SECONDS` (default 120 seconds).

## Safety / limitations
- The Supervisor email is not sent if `CIVICRESOLVE_SUPERVISOR_EMAIL` is unset; the application does not guess or invent an address.
- Email delivery requires the existing Brevo settings. The queue records pending/retry/failed delivery state.
- Officer messages are in-app notifications. SMS/WhatsApp delivery is not claimed because no verified officer mobile/contact field or messaging provider is configured.
- A deadline breach is an operational escalation, not an automatic finding of misconduct. Supervisor retains all disciplinary decisions.

## Validation
- Backend full test suite: 229 passed.
- Python syntax compilation: passed.
- Frontend JavaScript syntax check: passed.
- ZIP integrity: checked after packaging.
- Live Brevo email delivery is not claimed; tests validate outbox creation and deduplication.
