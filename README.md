## Current email delivery (Patch 73)

The same Brevo transactional email API integration is used for citizen OTP, grievance submission confirmations, and grievance status-change notifications. A successful submission email includes the grievance reference and initial status; later status changes send the updated status to the verified citizen email. The backend uses a durable notification outbox with retries. Configure `BREVO_API_KEY`, `BREVO_SENDER_EMAIL` (verified in Brevo), `BREVO_SENDER_NAME`, and a strong `CIVICRESOLVE_OTP_PEPPER` in the backend deployment environment. Never commit real secrets to GitHub or expose them in frontend code. See `PATCH_73_BREVO_SUBMISSION_AND_STATUS_EMAILS.md`.

# CivicResolve — Intelligent Grievance Redressal (Hackathon Starter)

A polished, multi-page-feel single-page web application with a separate FastAPI backend and SQLite persistence. It demonstrates the major workflows visible in the HackFusion brief: multilingual complaint intake, category-master routing, sensitive-case human review, duplicate grouping, SLA metadata, backend actions, audit logs, citizen dispute/reopen, dashboard and agent traces.

## Project structure

- `frontend/` — HTML, CSS and JavaScript UI (each separated)
- `backend/main.py` — FastAPI API, workflow rules, SQLite database and audit trail
- `backend/data/` — editable CSV starter datasets
- `backend/requirements.txt` — Python dependencies

## Run locally

### 1. Start backend
Python 3.10+ recommended.

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

API docs: http://127.0.0.1:8000/docs

### 2. Start frontend
Open a second terminal:

```bash
cd frontend
python -m http.server 5500
```

Open http://127.0.0.1:5500

The frontend calls `http://127.0.0.1:8000/api`.


## Role-based login (added)

The frontend now starts with a role selection and separate login experience for **Citizen** and **Department Officer / Supervisor**. A successful login creates a short-lived bearer session. Citizens are routed to `/citizen/dashboard`; officers are routed to `/officer/dashboard`. The frontend hides the other role's navigation and the backend checks the role on protected endpoints. Officer-only Agent Desk APIs accept the same bearer session; the previous `X-Officer-Key` mechanism remains available as a compatibility fallback when configured.

### Local demo credentials

| Role | Login ID | Password |
|---|---|---|
| Citizen | `citizen@demo.gov` | `Citizen@123` |
| Department Officer | `officer@demo.gov` | `Officer@123` |

The officer demo login also requires a department selection. Credentials can be changed with `DEMO_CITIZEN_ID`, `DEMO_CITIZEN_PASSWORD`, `DEMO_OFFICER_ID`, and `DEMO_OFFICER_PASSWORD` in `backend/.env`. The citizen login includes an Anonymous / Identity-Hiding option; when selected, the backend stores the grievance under `Anonymous Citizen` rather than the submitted name.

**Important deployment note:** this is a hackathon demo authentication layer with demo credentials, not production identity management. Bearer sessions are persisted in the SQLite `auth_sessions` table (only SHA-256 token digests are stored), so they survive process restarts when the database file is on durable shared storage. For multiple hosts or horizontally scaled workers, configure `SESSION_REDIS_URL` to a shared Redis service; if configured Redis is unavailable, authentication fails closed rather than falling back to a process-local cache. Before real deployment, use a persistent identity provider, strong password hashing, HTTPS, CSRF protections, rate limiting on login, and per-citizen case ownership checks. Configure your static web host to rewrite `/citizen/*` and `/officer/*` paths to `index.html` so direct URL refreshes work with this single-page frontend.

## Demo flows

1. **Routine grievance:** submit a water, electricity or sanitation complaint. It is classified, assigned to a department, saved to SQLite and audit-logged.
2. **Sensitive grievance:** submit a complaint mentioning harassment, threat, abuse, छळ, धमकी or choose a safety-related description. It is placed in `Human Review`. API blocks a direct status change to `Resolved`.
3. **Related complaints:** submit similar wording for the same location. The duplicate matcher may attach the new ticket to an incident group while retaining each citizen's reference.
4. **Dispute:** API endpoint `POST /api/grievances/{id}/dispute` reopens the case into human review.
5. **Trace:** click Trace in the queue or use `/api/grievances/{id}/trace`.

## Important scope and honest limitations

This is the current CivicResolve baseline undergoing a controlled transition to a production product. It must not be represented as production-ready until the PostgreSQL, identity, security, live-provider, browser E2E and restore gates in `PRODUCTION_TRANSITION_PLAN.md` are complete. The current classifier and duplicate matcher are transparent rule-based prototypes; they are not a fully autonomous multilingual AI system or trained predictive model. Historical embeddings are stored persistently in the existing SQLite database; Gemini embeddings are used when configured, otherwise the system uses local hashed n-gram vectors (not a dense semantic embedding model). The sample CSVs are synthetic starter examples and must be replaced with the official organizer-provided files. The current SLA panel is a watchlist scaffold, not a validated breach prediction model.

The provided screenshots require an actual RAG pipeline, evidence-backed retrieval, confidence thresholds, robust semantic + temporal + geographic clustering, SLA prediction from history, real agent orchestration, Langfuse/LangSmith live tracing, full official schemas, privacy controls and validated Marathi/Hindi/English voice handling. Integrate these against the official PDF and CSV files before final submission.

Citizen email OTP and citizen status emails can be sent through Brevo when valid sender credentials are configured. Department contact-channel notifications remain mock records. Webhook delivery is disabled unless an operator configures a real `WEBHOOK_URL`; use a controlled test receiver before enabling it. No WhatsApp provider is integrated. Never connect synthetic placeholder contacts or webhook IDs to real endpoints.

## API endpoints

- `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`
- `GET /api/health`
- `GET /api/dashboard`
- `GET /api/categories`
- `POST /api/grievances`
- `GET /api/grievances/{id}`
- `GET /api/grievances/{id}/trace`
- `POST /api/grievances/{id}/status`
- `POST /api/grievances/{id}/dispute`
- `GET /api/insights`

## Before judging

- Replace sample CSVs with official assets and load their exact schema.
- Replace the demo login with a production identity provider and persistent, audited role authorization.
- Evaluate and tune the RAG embeddings/vector search against official cases and cite retrieved case IDs; SQLite now persists the generated vectors across backend restarts.
- Implement a tested policy engine driven strictly by the official category master.
- Add reliable temporal/geospatial duplicate clustering.
- Train and validate SLA risk model; show calibration and reason codes.
- Integrate Langfuse or LangSmith and provide the required public trace dashboard link.
- Add proper privacy, consent, retention, encryption and access controls.
- Validate all three mandatory demo scenarios and record a 2–5 minute walkthrough.

---

## Agentic layer (added) — what is new

New files only; the original code paths still work unchanged:
`backend/agentic.py`, `frontend/agent.js`, `frontend/agent.css` (+ 3 lines at the end of `main.py`, one nav button / section in `index.html`).

Open the **AI Agent Desk** tab. Pipeline: Intake Agent (Gemini JSON extraction) → citizen confirmation gate → vector RAG over the history CSV → Policy Agent (category-master driven) → decision (auto-resolve / route / human review) → tools (durable webhook outbox + citizen email notification outbox; department-channel records remain mock) → audit + Langfuse trace.

| Brief requirement | Where |
|---|---|
| Conversational intake, Marathi/Hindi/English, confirm before submit | `POST /api/agent/analyze` then `POST /api/agent/submit` (`confirmed:true` required) |
| Voice (server-side Gemini transcription) | `POST /api/agent/transcribe` |
| Source-of-truth policy gate, sensitive never auto-closed, confidence threshold | `policy_gate()` reads `grievance_category_master.csv` |
| Auto-resolve routine case with precedent | rule `R-AUTO-RESOLVE` |
| RAG top-k with case IDs | `retrieve()` (Gemini embeddings, or local fallback) |
| Duplicate grouping (semantic + location + 7-day window), own reference kept | `find_duplicate()` |
| Predictive SLA + proactive escalation | `sla_scan()` (also a background thread every 120 s) |
| Tool use / webhooks | `dispatch()` writes `webhook_log`; set `WEBHOOK_URL` for n8n/Zapier |
| Observability | local `agent_trace` + Langfuse REST ingestion (set keys in `.env`) |
| Audit format `{actor, model, confidence, timestamp, reasoning}` | existing `audit` table, actor `AI_SYSTEM` |
| Dispute / confirm loop | `/api/agent/grievances/{id}/confirm` and `/dispute` |
| Officer view | `GET /api/agent/queue` (header `X-Officer-Key`) |
| Priority = severity + urgency + affected population | `priority()` |

### Setup
1. `pip install -r requirements.txt`
2. Put your **real** `GEMINI_API_KEY` and Langfuse keys in `backend/.env` (never commit it).
3. Copy the **official** CSVs into `backend/data/` (column names are matched tolerantly; see `Store.load()`).
4. In Langfuse open a trace, then Share and set it Public; submit that link.

### Honest modes
`GET /api/agent/status` shows whether Gemini/Langfuse are live. Without a key the system runs in a **labelled `local-fallback`** mode (rules + hashed n-gram vectors + kNN) and never pretends to be an LLM. Marathi understanding and cross-language duplicate matching need Gemini mode.

### Demo scenarios
1. Routine: "Water supply stopped in Ward 5 for three days, 40 families affected" gives `AUTO_RESOLVED`.
2. Sensitive: "A senior student is sending me threats and harassment" gives `HUMAN_REVIEW`, identity hidden, status API refuses `Resolved`.
3. Duplicate/escalation: submit a second water complaint for Ward 5 and it is grouped; press **+3d** on a case, then **Run predictive SLA scan** for an alert and webhook.

---

## CivicResolve V2 patch notes (source-level hardening)

This patched archive consolidates the Citizen Portal's direct submission endpoint onto the agentic pipeline and requires an explicit `confirmed: true` flag. The browser Citizen Portal now runs intake analysis and asks the citizen to confirm the extracted category, department, summary and location before creating a ticket. The Agent Desk already uses the same confirmation gate.

### Changes included

- CSV loader now supports `responsible_department_id` and resolves it against `department_id` in `department_directory.csv`, while retaining compatibility with name-based sample columns.
- Historical duration parsing supports numeric duration columns and ISO submission/resolution date pairs.
- Sensitive and identity-hiding category flags both force human review and are persisted as protected records.
- Generic status changes now require the configured officer key; sensitive and identity-hiding cases cannot be resolved through that generic endpoint.
- Protected citizen names are masked in the dashboard, individual grievance lookup, and Agent Desk queue.
- Duplicate matches are represented in an explicit `incidents` / `incident_members` registry while retaining each grievance's own reference number.
- RAG retrieval receives an `AI_SYSTEM` audit event in addition to its trace span.
- The hardcoded `officer-demo` secret was removed from frontend code. The Agent Desk prompts for the configured key and keeps it only in the current browser session.
- `.env` has been replaced with an empty credential template. Add secrets locally; do not commit them.
- Basic safety/schema unit tests are included under `backend/tests/`.

### Important limits that remain

This is a hardened prototype, not a production government system. The local embedding fallback is still feature hashing, not a dense semantic model. Generated historical vectors are persisted in the SQLite `rag_vectors` table, keyed by embedding mode, model and corpus hash; the in-process index is only a hot cache. The bundled historical CSV contains 800 synthetic demo records; 496 resolved cases are used to train the prototype SLA model with a chronological holdout validation. Its validation is limited to synthetic data and is not production evidence. Langfuse credentials and public sharing must be configured and verified by the operator. Webhooks remain simulated unless a real test receiver is configured. Citizen tracking/dispute endpoints still need per-citizen ownership verification or signed, per-ticket access tokens before public deployment. The role-aware login now uses persistent database-backed sessions, with optional Redis for distributed deployments; it remains demo authentication rather than production identity management. The legacy shared officer-key header remains only as a compatibility fallback. Location matching remains textual rather than coordinate-based. No claim of production-grade recurrence prediction is made.

### Setup

From `backend/`:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
# Copy .env template and configure OFFICER_KEY plus optional provider credentials.
uvicorn main:app --reload
```

Run tests from `backend/`:

```bash
python -m unittest discover -s tests -v
```

Open `frontend/index.html` using a local static server (recommended) and ensure the API is reachable at `http://127.0.0.1:8000`.

**Do not use real citizen personal data in this demo.** Configure a strong officer key and real authentication before any public deployment.


## Multilingual interface update (2026-12-10)

- Added `frontend/translations.js` for the Citizen and Officer UI translation additions in English, Hindi and Marathi. Existing translations in `app.js` remain in place and are merged with this file.
- After either role authenticates, a language-selection dialog is displayed. The selected language is persisted in `localStorage` and `sessionStorage`; the top navigation language selector remains available for later changes. Returning sessions restore the saved language.
- The translator handles visible text nodes, dynamically inserted interface content, navigation labels, placeholders and status badges. The Agent Desk language follows the saved website language.
- The Citizen Portal continues to submit the original complaint text to the existing analysis path: embeddings/retrieval, category-master policy checks and confidence gating are not bypassed or replaced by UI translation.
- Backend responses now include a localized `status_label` and a localized citizen notification message for English, Hindi and Marathi. The canonical English status remains stored in the database for workflow rules and reporting.

**Scope note:** this patch localizes interface text and status notifications. Category names, department names, historical case evidence and AI-generated resolution content are still sourced from the existing data/model and may remain in their source language; the complaint itself is never machine-translated before analysis. Validate translations with native speakers before public deployment.

## Officer & Supervisor Control Room (added)

The `/officer/dashboard` workspace now includes:

- Runtime evaluation CSV uploader for `master_sheet.csv` (category-master schema), `grievance_history.csv`, `department_slas.csv`, `talukas.csv`, and `contact_channels.csv`.
- CSV validation, safe file replacement/rollback, Store reload, and immediate refresh of the active historical vector store (reusing persisted vectors when the corpus is unchanged). Gemini embeddings are used when configured and healthy; otherwise the system explicitly reports local hashed n-gram fallback vectors.
- Root incident consolidation with individual ticket references, summed affected-user counts and highest member priority.
- Human-review queue for confidence below `CONF_THRESHOLD`, sensitive cases and identity-hiding cases, with policy rationale and stored top-k precedents.
- Audited human actions: approve, category override (validated against the active Master Sheet), and resolve (resolution note required).
- SLA monitor and 90-day repeat-location/category signals, plus department open-workload, review backlog, escalation count and average case age.
- Combined audit/database, webhook and notification logs. Citizen email status messages use the configured Brevo provider and durable retry queue; department-channel records remain mock. Webhooks use a durable retry queue and remain inactive unless a real `WEBHOOK_URL` is configured and verified with a controlled receiver. No WhatsApp provider is integrated; `example.invalid` targets are never contacted.

### Evaluation CSV filename and minimum column guidance

| Upload name | Active data file | Minimum columns |
|---|---|---|
| `master_sheet.csv` | `grievance_category_master.csv` | `category_id, category_name` |
| `grievance_history.csv` | `mock_grievance_history.csv` | `complaint_text` |
| `department_slas.csv` | `department_slas.csv` | `sla_days` plus department ID/name for matching |
| `talukas.csv` | `talukas.csv` | Taluka name column such as `taluka_name` |
| `contact_channels.csv` | `contact_channels.csv` | Department ID/name and channel columns |

CSV uploads require an officer bearer session. Upload endpoint: `POST /api/officer/datasets` (multipart field name `files`). Officer portal data: `GET /api/officer/portal`. Human review action: `POST /api/officer/tickets/{id}/review`.

**Model honesty:** the SLA monitor now uses a trained logistic-regression model with a chronological 80/20 holdout. On synthetic demo data, validation accuracy is 0.620, ROC-AUC is 0.625 and Brier score is 0.225. These modest results are not production calibration. The model artifact is `backend/data/sla_prediction_model.json`; from `backend/`, retrain it with `python train_sla_model.py`. Replace synthetic history with representative verified data and perform calibration, subgroup, drift and temporal evaluation before operational use. The local embedding fallback is hashed n-gram vector similarity, not a dense multilingual embedding model. Use official evaluation CSVs and validate their schemas and quality before judging. The demo authentication now uses persistent database-backed sessions, with optional Redis for distributed deployments; it is not production identity management.


## New Citizen Registration and Email-only OTP

The Citizen registration/login flow accepts a name, email address and mobile number. The mobile number is retained as profile/contact data; **only the email address is verified**. A six-digit OTP is generated by the backend, stored as a hash, expires after five minutes, and is limited to five verification attempts and five OTP requests per ten minutes per contact. The OTP is never returned by the API or displayed in the browser.

### Email provider configuration

Brevo transactional email is used for registration/login OTP and email status notifications. Configure these variables in the backend service environment (never commit secrets):

- `BREVO_API_KEY`
- `BREVO_SENDER_EMAIL` (must be a verified sender)
- `BREVO_SENDER_NAME` (optional; defaults to CivicResolve)
- `CIVICRESOLVE_OTP_PEPPER` (long random secret)

If email delivery is not configured or Brevo rejects the OTP request, the API returns an error and registration does not proceed. Status emails are queued durably and retried when provider configuration is available. SMS providers are not used by the current email-only verification workflow.

### Citizen privacy and ownership

Citizen tracking, resolution confirmation and dispute/reopen actions are restricted to grievances linked to the authenticated citizen account. Agent explanation data is restricted to officer authorization. Bearer sessions are persisted in the `auth_sessions` table and can be shared by processes using the same durable database file. For horizontally scaled hosts, configure `SESSION_REDIS_URL` to use a shared Redis store. This is a prototype safeguard, not a substitute for a production identity provider.

### Deployment notes

- Set `CIVICRESOLVE_CORS_ORIGINS` to a comma-separated list of exact frontend origins in deployment (for example, the deployed Render Static Site origin). The default `*` is retained for backward-compatible local/demo use; do not leave it open for a public production deployment. Browser credentials are disabled; the app uses bearer authorization headers.
- `SESSION_TTL_SECONDS` controls bearer-session lifetime (minimum 60 seconds). Sessions are persisted in `auth_sessions` in the configured database; raw bearer tokens are not stored. `AUTH_SESSION_MAX_KEYS` only caps the legacy in-process compatibility cache. For horizontally scaled deployments across hosts, set `SESSION_REDIS_URL` to a shared Redis instance and ensure the Redis service is private, authenticated and durable. SQLite sharing is suitable only when workers use the same database file on reliable shared storage; do not use separate ephemeral disks.

The frontend uses the deployed Render backend URL in `frontend/app.js` and `frontend/agent.js`. The `frontend/_redirects` file enables SPA route refreshes on Render Static Sites. Keep `.env`, API keys, OTP pepper and database files out of Git. The Render free filesystem is not suitable for durable citizen records; use a persistent database before real-world use.


### Role access
- Citizen: own grievance submission, tracking and dispute/reopen only.
- Department Officer: department-scoped dashboard, case review and status updates.
- Supervisor: district-wide oversight and evaluation dataset uploads.
- Configure `DEMO_SUPERVISOR_ID` and a strong `DEMO_SUPERVISOR_PASSWORD` in the deployment environment before enabling the Supervisor login. The local demo fallback is for development only.

## Geospatial duplicate detection and recurrence monitoring

- Citizens may optionally select **Use device location** in the complaint form. Coordinates are not requested automatically; the form remains usable when permission is denied.
- Latitude/longitude are stored with a backward-compatible SQLite migration. When both candidate grievances have coordinates, duplicate matching uses Haversine distance and rejects pairs outside `DUPLICATE_GEO_RADIUS_KM` (default 2 km). If coordinates are absent, the conservative text-locality rule remains in use.
- A rolling 90-day recurrence monitor records supervisor-review alerts for repeated category/locality reports. It does not auto-close, reject or penalize a grievance. The supervisor scan button runs both SLA and recurrence scans; the background scheduler also checks recurrence.
- Intake now asks up to three follow-up questions when the extraction identifies missing details, before showing the citizen confirmation step.

See [`HACKFUSION_REQUIREMENT_COVERAGE.md`](HACKFUSION_REQUIREMENT_COVERAGE.md) for a requirement-by-requirement status, remaining integrations and judging setup checklist.


### Officer department scope
At Department Officer login, select the department domain. The officer workspace, grievance queue, overview metrics, AI queue and officer portal show records for that department only. The shared local demo account supports the configured list in `DEMO_OFFICER_ALLOWED_DEPARTMENTS`. For deployment, use strong per-officer credentials in `DEMO_OFFICER_ACCOUNTS_JSON`; each account remains restricted to its configured department. Supervisors retain cross-department oversight.


## Local demo supervisor login

For local hackathon demonstration, the built-in supervisor account is enabled by default:

- **Role:** Supervisor
- **ID / Email:** `supervisor@demo.gov`
- **Password:** `Supervisor@123`

Choose **Supervisor Login** and click **Quick demo login**. The button fills the demo credentials and submits the login form.

For deployment or any shared environment, set a unique `DEMO_SUPERVISOR_PASSWORD` in `backend/.env` and never use the local demo password. Restart the backend after changing environment variables.

\n## Historical grievance dataset placement (Patch 36)

`backend/data/mock_grievance_history.csv` is the historical case-memory dataset. It is loaded by the agentic retrieval layer and used for similar-case context and historical resolution-duration analysis. It belongs in `backend/data/`, not in the citizen's `My Grievances` table: that citizen table must contain only grievances linked to the authenticated citizen account. Supervisor Operations provides a separate historical-dataset overview and sample table. The bundled 800-row file is synthetic demo data and must be labelled as such in demonstrations.


## Department directory (Patch 37)

The officer login supports all 20 departments in `backend/data/department_directory.csv` (D001–D020). The directory includes service scope, jurisdiction type/mapping, demo contact email, contact channel, mock webhook ID, real-contact flag and notes. The contact addresses and webhook IDs in this supplied directory are explicitly synthetic demo values, not official government contacts. Legacy department labels remain accepted for compatibility with older demo records. If you maintain an existing `backend/.env`, update `DEMO_OFFICER_ALLOWED_DEPARTMENTS` to include the new department names; the updated `.env.example` contains the complete list.

### Public observability link (Langfuse)

CivicResolve records local agent spans and can send trace events to Langfuse when project credentials are configured. A project trace URL is **not automatically public**. To create a genuine public observability link:

1. Set `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, and `LANGFUSE_SECRET_KEY` in `backend/.env` (or the deployment environment), then restart the backend. Never commit or share the secret key.
2. Submit a fresh test grievance and open its Trace from the AI Agent Desk. Confirm that the trace exists in the Langfuse project.
3. In Langfuse, open the trace header menu (`⋯`) and choose **Make Public**. Use **Copy share link**.
4. Test the copied link in a private/incognito browser window without signing in. Only call it verified after it opens without project authentication.
5. Review trace input/output for personal or sensitive data before making it public. Use synthetic demo data for judge demonstrations.

The AI Agent Desk now labels project trace URLs as private until Langfuse public sharing is explicitly enabled. Public sharing availability depends on the Langfuse plan and organization settings; it cannot be enabled by CivicResolve alone. See the [Langfuse trace URL and sharing guide](https://langfuse.com/docs/observability/features/url).


### Department jurisdiction mappings (Patch 47)
The backend reads `backend/data/department_taluka_mapping.csv` for structured department-to-taluka jurisdiction lookup. Current demo data represents all 20 departments across the 16 sample talukas.

### Department SLA mapping (Patch 48)
The department SLA master contains a fallback for all 20 canonical department IDs. Category-specific SLA rows take precedence over department fallbacks. Retired two-digit IDs D01–D08 are normalized through `backend/data/department_id_aliases.csv`. Current SLA values are demo configuration, not official statutory commitments.

### Recurrence prediction model
The recurrence monitor includes an experimental trained model. Retrain it from `backend` with `python train_recurrence_model.py`. The included validation is based on synthetic demo data and is not evidence of production reliability.

### Department bottleneck forecasting (Patch 60)
The officer portal includes a 30-day department workload forecast, predicted incoming cases, expected resolution duration, current backlog, available officer capacity and a LOW/MEDIUM/HIGH bottleneck indicator. The model can be retrained from `backend` with `python train_department_forecast.py`. The bundled model is trained and validated on synthetic demo history only; do not present its metrics as evidence of production performance.


### Department workload dashboard (Patch 61)
The officer portal includes a department-wise workload table for total, pending, overdue, resolved, closed, human-review, in-progress and escalated grievances. Supervisors see all departments; department officers see only their own department. Overdue is based on the configured due timestamp and excludes resolved/closed cases.


### Patch 64 — Automatic Officer Assignment
Supervisor-managed officers now support verification status and reference tracking. Non-demo records are excluded from automatic assignment until verified by an authorised supervisor. The router selects the available eligible officer with the lowest pending-workload/capacity ratio and falls back to the department queue when needed. The bundled roster remains synthetic demo data; real staff records must be supplied and verified by the relevant authority. See `PATCH_64_AUTOMATIC_OFFICER_ASSIGNMENT.md`.

### Patch 65 — Department work-order execution and delivery verification
Work orders carry a `WO-<grievance_id>` identifier and canonical department ID. Configure authorised department-specific HTTPS endpoints with environment variables `DEPARTMENT_WEBHOOK_D001` through `DEPARTMENT_WEBHOOK_D020`. The legacy `WEBHOOK_URL` remains a fallback for explicit integration/test setups. Demo `.invalid` endpoints are never called; without a configured endpoint, work orders remain local and are marked `not_configured` rather than delivered. The persistent outbox retries failed requests and records the HTTP response code and successful endpoint-acceptance timestamp. Supervisors can inspect per-department state at `GET /api/supervisor/department-delivery`. A 2xx response proves endpoint acceptance only, not that an employee read or executed the work order. Actual government delivery requires authorised endpoints, credentials, and department-side acknowledgement. See `PATCH_65_DEPARTMENT_WORK_ORDER_EXECUTION.md`.

### Patch 66 — Webhook execution and authenticated delivery
For an authorised department integration, configure `DEPARTMENT_WEBHOOK_D001` through `DEPARTMENT_WEBHOOK_D020` with HTTPS endpoints. Optional `DEPARTMENT_WEBHOOK_Dxxx_TOKEN` and `DEPARTMENT_WEBHOOK_Dxxx_SECRET` environment variables enable bearer authentication and HMAC-SHA256 request signing. Keep secrets in deployment secret storage or an untracked local `.env`; never commit them. Requests include `X-Idempotency-Key` and `X-CivicResolve-Event`; the receiving system should deduplicate the idempotency key and validate the HMAC signature when configured. Retry behaviour uses exponential backoff and honours numeric `Retry-After` values up to one hour. Supervisors can inspect aggregate delivery state at `GET /api/supervisor/department-delivery`. See `PATCH_66_WEBHOOK_EXECUTION.md`. No live government endpoint was provided with this demo, so live external delivery remains unverified.


## Patch 74 — Supervisor-created Officer Accounts

Supervisor can now create an officer by entering the officer name, department, maximum open cases and a taluka mapped to that department. CivicResolve generates a department-scoped Officer ID and uses it as the initial password. Passwords are stored as salted PBKDF2 hashes. Officer login is supported for these managed accounts, and the officer session is scoped to the allocated department and taluka. See `PATCH_74_SUPERVISOR_OFFICER_ACCOUNTS.md` for details and the taluka-location matching limitation.

**Deployment status:** Patch 74 is a local ZIP update only. It has not been pushed to GitHub or deployed to Render.


## Patch 75 — Nanded location verification and taluka-aware officer assignment
See `PATCH_75_NANDED_LOCATION_AND_TALUKA_WORKLOAD_ROUTING.md`. Citizen submissions now require one of the 16 Nanded talukas; GPS can auto-detect the locality through the backend Nominatim reverse-geocoding proxy. Officer assignment now balances open cases only among eligible managed officers in the exact department and taluka.

### Patch 76 — AI deadline escalation
Configure `DEMO_SUPERVISOR_ID` and `CIVICRESOLVE_SUPERVISOR_EMAIL` with the authorized Supervisor email, and set `DEMO_SUPERVISOR_PASSWORD` as a strong hosting secret. Public Supervisor registration and OTP login are disabled; Supervisor signs in only with the pre-authorized email and password. Existing `BREVO_API_KEY` and `BREVO_SENDER_EMAIL` are reused. If `CIVICRESOLVE_SUPERVISOR_EMAIL` is unset, deadline alerts fall back to `DEMO_SUPERVISOR_ID`. The AI deadline monitor sends one in-app reminder to the assigned officer during the final 24 hours (configurable with `OFFICER_DEADLINE_REMINDER_HOURS`) and queues one email to the Supervisor after an unresolved case passes its deadline. The Supervisor makes all disciplinary/restriction decisions; AI does not apply penalties automatically. See `PATCH_76_AI_DEADLINE_ESCALATION.md`.


## Central Agentic AI (Patch 81)
A role-aware Central AI workspace is now available to signed-in Citizens, Department Officers and Supervisors. It uses Gemini function calling and a backend allowlist. Citizen data is restricted to records linked to that citizen account; officers are restricted to their department and taluka; supervisors receive aggregate insights and supervisor-authorised reads.

The first release is intentionally **read-only**. It cannot submit, assign, edit, resolve, close, delete, send notifications or change settings. The browser never receives database access or provider credentials. See `PATCH_81_CENTRAL_AGENTIC_AI.md`.

## Production transition
The production migration plan is tracked in `PRODUCTION_TRANSITION_PLAN.md`. SQLite is still the active database in this source package. PostgreSQL migration and live data cutover have **not** been performed. Do not deploy this source as a production release until the documented release gates pass.
