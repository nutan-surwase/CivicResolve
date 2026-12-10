# CivicResolve V2 — Patch Report

## Implemented in this archive

1. Citizen Portal POST `/api/grievances` now refuses unconfirmed submissions and runs the same agentic analysis/policy/action pipeline used by the Agent Desk.
2. Citizen Portal frontend now analyzes the complaint and asks the citizen to confirm the extracted category, department, summary and location before ticket creation.
3. Category master parsing supports `responsible_department_id` and resolves it against `department_id` in the department directory. Name-based schema variants remain supported.
4. Historical resolution duration can be read from numeric duration fields or derived from ISO submission/resolution date fields.
5. Both `sensitive` and `identity_hiding` category flags force `HUMAN_REVIEW`; identity-hiding cases are persisted as protected cases.
6. Protected names are masked in the dashboard, individual grievance lookup and Agent Desk queue.
7. Generic status changes require the configured officer secret and cannot resolve sensitive or identity-hiding records.
8. Hardcoded `officer-demo` credential removed from browser code. Agent Desk prompts for the configured key and stores it only in session storage.
9. Duplicate membership is additionally represented in `incidents` and `incident_members` tables without deleting individual grievance records.
10. RAG retrieval now also produces an `AI_SYSTEM` audit event.
11. Citizen dispute is offered in the Citizen Portal for resolved cases; backend only accepts dispute/reopen on resolved or closed tickets.
12. `.env` is now a credential-free template. Four unit tests cover official department-ID schema mapping and key policy safety rules.

## Validation performed

- `python -m py_compile backend/main.py backend/agentic.py` — passed.
- `node --check frontend/app.js` — passed.
- `node --check frontend/agent.js` — passed.
- `python -m unittest discover -s tests -v` — 4 tests passed.
- FastAPI smoke tests — health endpoint, unconfirmed submission rejection, officer-endpoint fail-closed behavior, dynamic categories, and confirmed ticket creation passed using local fallback mode.

## Known remaining work — do not misrepresent these as completed

- The local embedding fallback is feature hashing, not dense semantic embeddings. Gemini embeddings require a valid key; a multilingual sentence-transformer fallback is not bundled.
- Duplicate grouping still uses a best-match text/embedding plus textual-location heuristic. The incident tables preserve membership but do not yet implement a full transitive multi-factor clustering algorithm or coordinate-based geo-distance.
- SLA risk is a historical heuristic, not a trained/validated predictive model. The bundled history contains only five synthetic rows, insufficient for meaningful model validation.
- Langfuse integration code exists, but successful ingestion and public trace sharing were not verified. Public access must be enabled and tested by the project owner.
- Webhook dispatch remains simulated unless `WEBHOOK_URL` is configured and verified against a test receiver.
- Role-based demo sessions have now been added; they remain in-memory demo sessions, not a production identity provider.
- Citizen tracking/dispute endpoints still need per-citizen ownership verification or signed, per-ticket access tokens before public deployment.
- Location matching is textual, not coordinate-based. Adaptive follow-up questioning is not fully implemented.
- Existing seed-demo rows in `main.py` are still hardcoded; live citizen submissions use the CSV-driven agentic pipeline.

This archive is a source-level hardened prototype. Do not use real citizen personal data or deploy publicly without completing the remaining authentication, privacy, model-validation and observability work.


## Role-based authentication patch (2026-12-10)

- Added a two-role login gate for Citizen and Department Officer / Supervisor accounts.
- Added quick-fill demo credentials, department selection for officers, and citizen Anonymous / Identity-Hiding Mode.
- Added `/api/auth/login`, `/api/auth/me`, and `/api/auth/logout` with expiring bearer sessions.
- Added frontend role routing: citizens land at `/citizen/dashboard`; officers land at `/officer/dashboard`. Role-specific navigation is hidden and route transitions reject the opposite role.
- Added backend role checks to the officer dashboard, insights, grievance queue/detail/trace/status, citizen grievance intake/dispute endpoints, and authenticated shared Agent Desk intake actions. Officer Agent Desk endpoints accept the new bearer session while retaining the configured legacy `X-Officer-Key` fallback.
- Anonymous-mode grievance creation replaces the submitted name with `Anonymous Citizen` server-side.
- Added `backend/tests/test_auth.py`; the full backend suite passes (9 tests).

### Demo account configuration

- Citizen: `citizen@demo.gov` / `Citizen@123`
- Officer: `officer@demo.gov` / `Officer@123` (select a department)
- Override these values in `backend/.env` before sharing the demo.

### Authentication limitations

Sessions are in-memory and disappear on backend restart. Demo passwords are configured as environment values, not stored using a production password hash. Citizen case ownership is not yet enforced for every ticket-level citizen action. Use a production identity provider, password hashing, HTTPS, durable sessions and ownership checks before real-world use. The frontend uses SPA path routing, so static hosting must rewrite `/citizen/*` and `/officer/*` to `index.html` for direct refreshes.


## Multilingual interface update (2026-12-10)

- Added `frontend/translations.js` for the Citizen and Officer UI translation additions in English, Hindi and Marathi. Existing translations in `app.js` remain in place and are merged with this file.
- After either role authenticates, a language-selection dialog is displayed. The selected language is persisted in `localStorage` and `sessionStorage`; the top navigation language selector remains available for later changes. Returning sessions restore the saved language.
- The translator handles visible text nodes, dynamically inserted interface content, navigation labels, placeholders and status badges. The Agent Desk language follows the saved website language.
- The Citizen Portal continues to submit the original complaint text to the existing analysis path: embeddings/retrieval, category-master policy checks and confidence gating are not bypassed or replaced by UI translation.
- Backend responses now include a localized `status_label` and a localized citizen notification message for English, Hindi and Marathi. The canonical English status remains stored in the database for workflow rules and reporting.

**Scope note:** this patch localizes interface text and status notifications. Category names, department names, historical case evidence and AI-generated resolution content are still sourced from the existing data/model and may remain in their source language; the complaint itself is never machine-translated before analysis. Validate translations with native speakers before public deployment.

## Officer & Supervisor Portal implementation (2026-12-10)

### Added
- Expanded `/officer/dashboard` (the existing SPA officer overview route) with an Officer & Supervisor Control Room.
- Added authenticated runtime CSV upload for Master Sheet/category master, grievance history, department SLAs, talukas and contact channels. Uploads are size-limited, header-validated, staged and rolled back if dataset reload fails.
- Reloaded the active policy/directory/history stores after upload and rebuilt the historical retrieval vector index immediately. Gemini embeddings are used when configured and healthy; otherwise the API explicitly reports local hashed n-gram fallback.
- Added root incident cards with child ticket references, affected-user totals and priority scores.
- Added a human-review queue for low-confidence, sensitive and identity-hiding cases with stored rationale and top-k historical precedents.
- Added authenticated, audit-logged approve, category override and human resolve actions. Category overrides are validated against the active Master Sheet; resolving requires an officer note.
- Added SLA risk / 90-day recurrence signals and department workload, review backlog, escalations and average open age.
- Added consolidated audit/database, webhook and notification logs. Notification channels follow the department contact-channel dataset.
- Added English/Hindi/Marathi translations for the new portal UI and included starter SLA, taluka and contact-channel CSV datasets.

### Validation
- Python compilation: passed.
- JavaScript syntax checks: passed.
- Existing backend unit suite: 9 tests passed.
- Officer API smoke tests: portal, categories, webhooks, all-five-dataset upload, review actions and citizen/officer access isolation passed.

### Limitations retained honestly
- SLA risk remains a history-based empirical heuristic, not a trained/validated predictive model.
- Local fallback embeddings remain hashed n-gram vectors, not dense multilingual embeddings.
- Webhooks and Email/WhatsApp notification records remain simulated unless a real, verified webhook receiver is configured.
- Demo authentication remains in-memory and is not production identity management.


## Citizen self-registration and tracking update

- Added Create New Citizen registration form (name, email, mobile).
- Added six-digit, five-minute OTP challenge with hashed storage, request throttling and attempt limits.
- Added passwordless OTP login for registered Citizens.
- Preserved existing Demo Citizen and Officer login flows.
- Linked newly registered Citizen grievances to the authenticated Citizen account.
- Added My Grievance Tracking and in-app status-change notifications.
- No external email/SMS provider is configured in this ZIP. Development OTP is displayed locally; real email/SMS delivery is not active.
- Officer/Supervisor UI and workflow files were not intentionally changed.
\n\n## Fast2SMS Smart OTP integration\n- Added Fast2SMS Smart OTP send endpoint using the backend-generated OTP value, so Brevo email and SMS can carry the same code.\n- Added FAST2SMS_API_KEY and FAST2SMS_OTP_ID to .env.example.\n- Kept MSG91 compatibility for existing SMS flows.\n- Live delivery requires user-owned credentials and an approved Fast2SMS template/DLT setup.\n