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

**Important deployment note:** this is a hackathon demo authentication layer with in-memory sessions and demo credentials, not production identity management. Sessions are lost when the backend restarts. Before real deployment, use a persistent identity provider, strong password hashing, HTTPS, CSRF protections, rate limiting on login, durable session revocation, and per-citizen case ownership checks. Configure your static web host to rewrite `/citizen/*` and `/officer/*` paths to `index.html` so direct URL refreshes work with this single-page frontend.

## Demo flows

1. **Routine grievance:** submit a water, electricity or sanitation complaint. It is classified, assigned to a department, saved to SQLite and audit-logged.
2. **Sensitive grievance:** submit a complaint mentioning harassment, threat, abuse, छळ, धमकी or choose a safety-related description. It is placed in `Human Review`. API blocks a direct status change to `Resolved`.
3. **Related complaints:** submit similar wording for the same location. The duplicate matcher may attach the new ticket to an incident group while retaining each citizen's reference.
4. **Dispute:** API endpoint `POST /api/grievances/{id}/dispute` reopens the case into human review.
5. **Trace:** click Trace in the queue or use `/api/grievances/{id}/trace`.

## Important scope and honest limitations

This is a working hackathon starter, not a production-ready autonomous AI platform. The current classifier and duplicate matcher are transparent rule-based prototypes; they are not a real multilingual LLM, embedding model, vector database or trained predictive model. The sample CSVs are synthetic starter examples and must be replaced with the official organizer-provided files. The current SLA panel is a watchlist scaffold, not a validated breach prediction model.

The provided screenshots require an actual RAG pipeline, evidence-backed retrieval, confidence thresholds, robust semantic + temporal + geographic clustering, SLA prediction from history, real agent orchestration, Langfuse/LangSmith live tracing, full official schemas, privacy controls and validated Marathi/Hindi/English voice handling. Integrate these against the official PDF and CSV files before final submission.

All email/WhatsApp/webhook channels in this demo are simulated. No external messages are sent. Never connect synthetic placeholder contacts or webhook IDs to real endpoints.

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
- Implement actual RAG embeddings/vector search and cite retrieved case IDs.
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

Open the **AI Agent Desk** tab. Pipeline: Intake Agent (Gemini JSON extraction) → citizen confirmation gate → vector RAG over the history CSV → Policy Agent (category-master driven) → decision (auto-resolve / route / human review) → tools (mock webhook + simulated notification) → audit + Langfuse trace.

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

This is a hardened prototype, not a production government system. The local embedding fallback is still feature hashing, not a dense semantic model. The historical CSV bundled with this project has only five records; it cannot support a validated predictive SLA model. Langfuse credentials and public sharing must be configured and verified by the operator. Webhooks remain simulated unless a real test receiver is configured. Citizen tracking/dispute endpoints still need per-citizen ownership verification or signed, per-ticket access tokens before public deployment. The new role-aware login uses in-memory demo sessions; it is not production identity management. The legacy shared officer-key header remains only as a compatibility fallback. Location matching remains textual rather than coordinate-based. No claim of production-grade recurrence prediction is made.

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
- CSV validation, safe file replacement/rollback, Store reload, and immediate rebuild of the active historical vector index. Gemini embeddings are used when configured and healthy; otherwise the system explicitly reports local hashed n-gram fallback vectors.
- Root incident consolidation with individual ticket references, summed affected-user counts and highest member priority.
- Human-review queue for confidence below `CONF_THRESHOLD`, sensitive cases and identity-hiding cases, with policy rationale and stored top-k precedents.
- Audited human actions: approve, category override (validated against the active Master Sheet), and resolve (resolution note required).
- SLA monitor and 90-day repeat-location/category signals, plus department open-workload, review backlog, escalation count and average case age.
- Combined audit/database, webhook and notification logs. Email/WhatsApp and webhooks remain simulated unless an operator configures and verifies a real webhook receiver; `example.invalid` targets are never contacted.

### Evaluation CSV filename and minimum column guidance

| Upload name | Active data file | Minimum columns |
|---|---|---|
| `master_sheet.csv` | `grievance_category_master.csv` | `category_id, category_name` |
| `grievance_history.csv` | `mock_grievance_history.csv` | `complaint_text` |
| `department_slas.csv` | `department_slas.csv` | `sla_days` plus department ID/name for matching |
| `talukas.csv` | `talukas.csv` | Taluka name column such as `taluka_name` |
| `contact_channels.csv` | `contact_channels.csv` | Department ID/name and channel columns |

CSV uploads require an officer bearer session. Upload endpoint: `POST /api/officer/datasets` (multipart field name `files`). Officer portal data: `GET /api/officer/portal`. Human review action: `POST /api/officer/tickets/{id}/review`.

**Model honesty:** the SLA monitor uses the existing history-based empirical heuristic and explicit reason codes; it is not a trained or validated predictive model. The local embedding fallback is hashed n-gram vector similarity, not a dense multilingual embedding model. Use official evaluation CSVs and validate their schemas and quality before judging. The demo authentication remains in-memory and is not production identity management.


## New Citizen Registration (offline development mode)

This update adds a separate **Create new Citizen** flow without changing the existing Demo Citizen or Officer login. A Citizen enters a name, email address and mobile number, then completes a six-digit OTP challenge. The same OTP challenge is associated with both contact details. Existing registered Citizens can sign in again using email + phone + OTP. New Citizen grievances are linked to their account and shown in **My grievance tracking**; status changes are surfaced as in-app notifications when the tracking panel is refreshed.

**Important delivery limitation:** this ZIP has no configured email or SMS provider credentials. Therefore, in the default local development mode, the OTP is shown in the registration/login screen as a development code. It is NOT sent to an actual email inbox or phone. In-app status notifications work locally; external email/SMS notifications require a real provider and credentials. Do not deploy the development OTP preview to production. Set `CIVICRESOLVE_OTP_MODE=provider` to suppress the development OTP preview until a delivery provider is integrated.

OTP challenges expire after five minutes, are stored as hashes, and are limited to five verification attempts and five requests per ten minutes per contact.


## Real Citizen OTP and external notifications

The Citizen registration/login OTP is never returned by the API and is never shown in the browser. The backend generates one six-digit code and sends that same code through every configured channel. Registration proceeds only when at least one configured channel accepts the send request.

### Supported providers

- **Email:** Brevo transactional email API. Configure a Brevo account, create an API key, and verify the sender email address.
- **SMS (India):** MSG91 Flow API. Configure an OTP SMS flow and a separate complaint-status SMS flow. Each flow template must contain the variable `##VAR1##`; configure the corresponding DLT-approved template in MSG91 for Indian delivery.

### Backend environment configuration

Copy `backend/.env.example` values into `backend/.env` and fill only the providers you have activated:

- `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME`
- `MSG91_AUTHKEY`, `MSG91_OTP_FLOW_ID`, `MSG91_STATUS_FLOW_ID`

For MSG91, the OTP flow's `VAR1` placeholder receives the six-digit OTP. The status flow's `VAR1` placeholder receives a short complaint reference/status/department message. Keep all credentials only in `backend/.env`; never put them in frontend JavaScript or commit them to a public repository.

You may configure email only, SMS only, or both. If both are configured, the same OTP is sent through both. Status notifications are attempted through every configured channel. If no delivery provider is configured, OTP requests return a clear service-unavailable error; no development OTP or fake delivery is shown.

### Important India SMS setup

MSG91 API access alone does not guarantee SMS delivery. Indian business/service SMS generally requires the sender/entity, header and message template registration/approval under the DLT process. Configure the approved template ID in the MSG91 flow. Provider acceptance means queued/submitted, not proof that the handset received the SMS.

### Security and operation

Use HTTPS in deployment, set a strong `CIVICRESOLVE_OTP_PEPPER`, protect `.env`, and restrict CORS to the deployed website origin. OTPs expire after five minutes and have a maximum of five verification attempts. The project must be run with its backend `.env` configured for live delivery.


## Real citizen OTP delivery (Brevo + Fast2SMS)

The citizen registration OTP backend can send the same server-generated 6-digit code through both configured channels:
- Email: Brevo Transactional Email (`BREVO_API_KEY`, verified `BREVO_SENDER_EMAIL`).
- SMS: Fast2SMS Smart OTP (`FAST2SMS_API_KEY`, approved `FAST2SMS_OTP_ID`).

Set these values in `backend/.env` (never commit the file). Fast2SMS accepts a caller-supplied OTP, allowing the email and SMS codes to match. New Fast2SMS accounts currently advertise ₹50 trial credit; SMS OTP still requires an approved DLT entity/sender/template in India. The API key itself is free, but messages are chargeable after trial credit. A successful API response means the provider accepted/queued the message, not guaranteed handset delivery. See https://www.fast2sms.com/help/smart-otp-send-otp-api/ and https://www.fast2sms.com/help/otp-api-free-trial/.

The existing MSG91 variables remain supported as a fallback for OTP and for existing status-notification flows. Real delivery is not active until valid provider credentials and approved templates are configured.
