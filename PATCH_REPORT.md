# Patch 49 Report — Contact-channel mapping

Contact-channel configuration now covers all 20 canonical departments. The eight retired D01–D08 identifiers are documented and normalized through the existing alias master before the contact-channel records are joined to the department directory. Channel types and endpoint URLs are demo placeholders only.

Verification: Python compilation passed; backend test suite passed (170 tests); ZIP integrity checked after packaging.

# Patch 51 Report — Department workload assignment

Automatic routing selects an available officer in the grievance's department using the lowest pending-open-case-to-capacity ratio. Resolved/closed cases are excluded, and the configured department queue is used when no eligible officer is available. Supervisor-created and supervisor-updated officers are now synchronized with the roster consumed by the intake assignment router, so availability and capacity changes take effect in subsequent assignments. Demo roster/account data remains synthetic.

Verification: Python compilation passed; backend test suite passed (173 tests).

## Patch 53 — Voice Complaint Processing
- Improved live browser speech transcription for Marathi, Hindi and English locales.
- Added interim transcript display, finalized text handling, microphone and service error messages, secure-context guidance, and typed fallback.
- Improved guided voice interview result handling and review flow.
- Backend regression suite: 176 passed; frontend JavaScript syntax check passed.
- Live speech service availability remains browser/device/network dependent and must be demonstrated on the target device.

## Patch 54 — Dense Vector Embeddings
- Corrected Gemini embedding task roles: historical cases use `RETRIEVAL_DOCUMENT`; citizen complaint queries use `RETRIEVAL_QUERY`.
- Kept the configured embedding model consistent and normalized dense vectors before cosine retrieval.
- Preserved persistent vector separation by provider/model/corpus and local fallback on Gemini failure.
- Added regression coverage for task type, normalization and Gemini document indexing.
- Backend test suite: 179 passed; Python compilation passed.
- Live Gemini provider access still requires a valid API key and network connectivity; tests mock the API.

## Patch 55 — RAG-based Case Retrieval
- Persistent RAG vectors retained from Patch 54.
- Corpus fingerprints now include case metadata that changes retrieval and precedent relevance (category, location, resolution, duration).
- Retrieved cases expose validity and resolution indicators.
- Auto-resolution precedent gate requires a valid, resolved, same-category case with similarity >= 0.60.
- Added historical relevance regression tests.
- Validation: `PYTHONPATH=. pytest -q tests` — 182 passed; `python -m py_compile agentic.py` passed.

## Patch 56 – Hybrid Semantic, Geographical and Temporal Matching
- Added hybrid historical-case reranking using semantic similarity, location-token overlap, recency, and category agreement.
- Passed citizen location and extracted category into retrieval.
- Added per-signal relevance metadata and used hybrid relevance for category voting and retrieval confidence.
- Missing metadata remains neutral; old cases are not discarded solely due to age.
- Geographic matching is textual locality/taluka/district overlap, not geospatial distance.
- Added regression tests; backend suite: 185 passed.

## Patch 57 – Duplicate Incident Grouping
- Expanded duplicate candidate search to a configurable 30-day default reporting window.
- Added same-taluka cross-locality matching when precise coordinates are unavailable, while retaining coordinate-distance rejection when both reports have coordinates.
- Added regression tests for different localities, reporting-period gaps, out-of-window cases, and different talukas.
- Backend tests: 189 passed.


## Patch 58 — Predictive SLA Intelligence
- Replaced the empirical historical exceedance heuristic with a trained logistic-regression classifier.
- Trained on 396 earlier resolved synthetic cases and evaluated on 100 later resolved synthetic cases (chronological 80/20 split); five elapsed-SLA snapshots per case.
- Features: category, department, taluka, priority, configured SLA duration and elapsed-SLA fraction. Bundled model artifact and reproducible `python train_sla_model.py` retraining command.
- Temporal holdout metrics: accuracy 0.620, ROC-AUC 0.625, Brier score 0.225. These are modest synthetic-demo metrics, not production calibration.
- Preserved insufficient-category-history safeguards and explicit SLA-breach handling.
- Backend suite: 192 passed; Python compilation passed.

## Patch 59 – Recurrence Prediction
- Added a trainable logistic-regression recurrence model with temporal validation and model artifact.
- Added 30/90/180-day locality frequency, unresolved ratio and category activity features.
- Integrated experimental recurrence score/model version into recurrence scan alerts; existing human-review safety gate remains.
- Added recurrence model training and integration regression tests.
- Validation on synthetic data: ROC-AUC 0.563, precision 11.76%, recall 91.02%, F1 20.83%, Brier 0.0917. Low precision and weak discrimination are explicitly documented.
- Verification: 194 backend tests passed; Python compilation passed.

## Patch 60 — Department Bottleneck Prediction
- Added trained ridge-regression models for 30-day department complaint inflow and expected resolution duration.
- Features include recent department inflow (30/90/180 days), historical resolution duration and resolved-case share.
- Used chronological 80/20 snapshot validation: 418 training and 114 validation snapshots.
- Validation metrics: incoming volume MAE 0.973 cases / RMSE 1.220; resolution-duration MAE 3.145 days / RMSE 3.764 days (54 validation delay snapshots).
- Integrated department forecasts with current open backlog and available officer capacity; exposes projected load ratio and LOW/MEDIUM/HIGH bottleneck risk in officer portal. Officer role is restricted to its own department.
- Added reproducible `python train_department_forecast.py` and regression tests.
- Validation: `PYTHONPATH=. pytest -q tests` — 199 passed; Python compilation passed.
- All model training and validation data are synthetic demo data; forecasts are planning signals only.


## Patch 61 — Department Workload Dashboard
- Added department-wise total, pending, overdue, resolved and closed counts, plus human-review, in-progress and escalated breakdowns.
- Overdue counts use the actual configured due timestamp and exclude resolved/closed cases.
- Supervisor sees all departments; officer sees only their assigned department.
- Added dashboard table and regression tests for workload classification and role scoping.

## Patch 62 — Escalation Alert Dashboard
- Added department-level overdue, capacity bottleneck, escalated-case and human-review backlog alerts.
- Added severity, case count, explanation and recommended next action for each alert.
- Added dashboard alert panel with existing supervisor-wide / officer-department access scope.
- Alerts are advisory and never automatically modify grievance status or assignment.

## Patch 63 — Automatic Department Routing Validation
- Canonicalized legacy category mappings and populated matching demo default assignee IDs.
- Added category-department and active taluka-jurisdiction validation before automatic officer assignment.
- Unknown/missing jurisdiction now blocks officer assignment and requires supervisor review.
- Added routing validation to intake response and trace metadata.
- Backend tests: 205 passed.
- Demo jurisdiction mappings remain synthetic and require official verification before production.


## Patch 64 — Automatic Officer Assignment
- Added verification-aware officer records; demo accounts remain labelled as demo.
- Non-demo officers require an organisational verification reference and remain in PENDING status until supervisor verification.
- Automatic assignment considers available demo or VERIFIED officers only, selecting the lowest pending-workload/capacity ratio within the mapped department.
- Retains department queue fallback when no eligible officer has capacity.
- Validation: 208 backend tests passed. Real government staff data was not supplied and has not been invented.

## Patch 66 — Webhook Execution
- Added per-department bearer-token and HMAC-SHA256 authentication from environment variables; credentials are not persisted in the database or logs.
- Added stable idempotency and event headers to webhook requests so receiving systems can deduplicate retries.
- Preserved HTTPS-only endpoint validation and additionally reject URLs containing embedded credentials.
- Retry scheduling now honours numeric `Retry-After` values (capped at one hour) while retaining exponential backoff and the five-attempt default.
- Expanded supervisor delivery reporting with sent/pending/retrying/failed counts and authentication configuration state, without exposing endpoint URLs or secrets.
- Added regression tests for HMAC signatures, bearer headers, idempotency keys, and `Retry-After` handling.
- Validation: 216 backend tests passed; Python compilation passed. No authorised government endpoint or credentials were supplied, so live department delivery is not claimed as verified.

## Patch 67 — Automatic Escalation Notifications
- Added department-scoped escalation recipients with supervisor-controlled pending, verified/active and deactivated states.
- Added supervisor APIs and UI to register HTTPS endpoints, verify recipients using an independently obtained reference, and deactivate recipients.
- Newly detected HIGH/BREACHED SLA escalation events are queued only to active VERIFIED recipients.
- Uses the existing durable webhook outbox, department authentication configuration, idempotency keys, retry policy and delivery logs.
- Verification remains a supervisor attestation; no real government recipients or endpoint ownership were supplied or independently verified.
- Validation: 218 backend tests passed; Python compilation and frontend JavaScript syntax checks passed.

## Patch 68 — Multilingual Audio Reader
- Added automatic scoped reading for active citizen and officer/supervisor dashboard views in English, Hindi and Marathi.
- Added Auto Read, Play/Replay, Pause/Resume, Stop and Mute/Unmute controls.
- Added session-level repeat protection and cancellation of prior speech runs to avoid overlap.
- See `PATCH_68_MULTILINGUAL_AUDIO_READER.md` for browser/voice limitations.

## Patch 69 — Citizen Voice Onboarding and Category Auto-Selection
- The “Choose how you want to continue” screen now reads only the two citizen account actions (Create new Citizen account; Already registered? Login with OTP) in the selected language, blinking the action currently being spoken.
- Citizen registration and OTP-login forms now offer selected-language Voice/Text modes. Voice mode reads each field prompt and fills the field from speech recognition; typing remains available.
- The citizen grievance page retains its existing guided voice interview and text form. When the form is revealed, “Submit grievance” is read and blink-highlighted in the selected language.
- AI intake category IDs are matched against the approved `/api/categories` master and the corresponding category/subcategory is selected automatically when an exact match exists. Backend validation and routing remain authoritative.
- Validation: 218 backend tests passed; frontend JavaScript syntax checks passed. Actual browser/device speech and microphone playback remain unverified.

## Patch 76 — AI Deadline Reminders & Supervisor Escalation
- Added persistent, deduplicated in-app deadline reminders for the assigned officer.
- Added automatic Supervisor email escalation after an unresolved grievance passes its configured deadline.
- Reused the existing Brevo notification outbox and retry worker; configure `CIVICRESOLVE_SUPERVISOR_EMAIL`.
- Replaced the Supervisor's manual Verified Escalation Recipients UI panel with automatic deadline-monitoring information.
- Supervisor retains authority over restrictions and disciplinary actions; AI does not apply penalties.
- Validation: 229 backend tests passed; Python and JavaScript syntax checks passed.

## Patch 77 — Supervisor email OTP accounts
- Added first-time Supervisor account creation using full name + official email and email OTP verification.
- Added existing Supervisor email OTP login; successful verification creates a Supervisor session and opens the existing Supervisor workspace.
- Registration is a one-time bootstrap flow: once the first Supervisor exists, public registration is closed. No separate Supervisor/Officer authorization approval UI was added.
- Officer login and account workflows remain unchanged.
- Reused the existing Brevo email OTP sender and existing OTP rate limits/hash/expiry controls; no new API key or environment variable.
- Automated backend suite: 232 passed.
\n\n## Patch 79 – Citizen AI Agentic Desk\n- Moved Civic Chat Intake from staff AI Agent Desk to Citizen Dashboard below the grievance submission action.\n- Preserved guided chat, language selection, voice transcription, AI analysis, draft review, and explicit confirmation flow.\n- Staff AI Agent Desk retains operational monitoring and staff tools.\n

## Patch 81 — Central Agentic AI foundation
- Added a universal Central AI workspace for signed-in Citizen, Officer and Supervisor roles.
- Added Gemini function calling through a strict backend tool allowlist.
- Citizen tools read only the authenticated citizen's linked grievances.
- Officer tools enforce department and taluka scope; Supervisor tools expose aggregate status/department insights and authorised staff reads.
- First release is read-only: no mutation, assignment, closure, deletion, notification or settings tools.
- Added bounded model/tool loop, request limits, safe text rendering and role-scoped regression tests.
- Backend suite: 244 passed; Python compilation and frontend JavaScript syntax checks passed.
- Live Gemini function calling, browser/device E2E and deployment remain unverified.
- PostgreSQL migration is not included in Patch 81; the existing source still uses SQLite. See `PRODUCTION_TRANSITION_PLAN.md`.

## Patch 82 — Production Readiness Gate and Central AI Operations Awareness
- Added a sanitized production-readiness checklist and supervisor-only `/api/production/readiness` endpoint.
- Added `get_production_readiness` as a supervisor-only Central Agentic AI tool.
- Bounded Central AI tool execution to eight calls per request and reject undeclared model tool names without executing them.
- The readiness gate explicitly reports PostgreSQL support, demo authentication removal, exact HTTPS CORS, shared sessions, OTP pepper, and backup/restore as release blockers until verified.
- Verification: 248 backend tests passed in two non-overlapping batches; Python compilation, JavaScript syntax, HTML ID audit and ZIP integrity passed.
- PostgreSQL migration, live database backup/restore, live provider tests and browser/device E2E remain unverified.

## Patch 83 — PostgreSQL migration preflight
- Added a private, integrity-checked SQLite snapshot exporter and SHA-256/schema manifest for an authorised migration backup.
- Added automated tests for snapshot correctness, integrity evidence, restrictive file permissions, and overwrite/source safety.
- Documented the verified 28-table source inventory and SQLite-specific SQL/transaction patterns that must be refactored before PostgreSQL activation.
- No live database, Render service, GitHub branch, or frontend was changed. PostgreSQL remains blocked until the full migration and backup/restore rehearsal are completed.
- Validation: full backend regression suite passed (251 tests, two non-overlapping batches: 175 + 76); see `PATCH_83_POSTGRESQL_MIGRATION_PREFLIGHT.md`.

## Patch 84 — privacy-safe SQLite schema inspector
- Added a read-only schema inspector that inventories columns, defaults, keys, indexes, foreign keys, views, triggers, and AUTOINCREMENT usage without reading application row values.
- Added tests for structural coverage, privacy (no row values), missing database, and corrupt database handling.
- No live database or deployed service was changed.


## Patch 85 — PostgreSQL Configuration Preflight

- Added privacy-safe PostgreSQL URL validation and psycopg dialect normalization.
- Added SQLAlchemy, Alembic and psycopg migration dependencies without switching the live SQLite runtime.
- Production readiness reports URL configuration/structure separately; PostgreSQL data-layer readiness remains blocked.
- Focused regression group: 22 passed. Full suite exceeded execution time limit and is not claimed as passing.

## Patch 86 — SQLAlchemy and Alembic Foundation
- Added an opt-in SQLAlchemy 2.x engine/session layer with safe URL normalization and sanitized connectivity checks.
- Added Alembic environment and migration template, without creating guessed tables.
- Existing SQLite runtime, routes, frontend, and production data remain unchanged.
- Added focused SQLAlchemy foundation tests; see `PATCH_86_SQLALCHEMY_ALEMBIC_FOUNDATION.md`.

## Patch 87 — SQLAlchemy Core Models and Alembic Revision
- Added initial ORM mappings for `grievances` and `audit`.
- Connected Alembic environment to the reviewed SQLAlchemy metadata and added a partial initial revision.
- Added focused model registration, SQLite round-trip, and live-runtime isolation tests.
- Safety: existing SQLite runtime remains unchanged; the revision is partial and must not be used as a complete production migration.
- Validation: 9 focused tests passed; Alembic offline SQL generation passed; full backend suite timed out and is not claimed as passed.


## Patch 88 — Complete SQLAlchemy Schema Models

Mapped all 28 inventoried legacy tables and added Alembic revision `20261229_02` for the remaining 26 tables. Runtime remains on SQLite; no production data migration or deployment was performed.

## Patch 89 — Guarded SQLite → PostgreSQL Data Migration Engine
- Added opt-in SQLAlchemy Core copy engine with dry-run default, schema/PK checks, empty-target guard, batched inserts, row-count and order-independent digest verification, and one destination transaction for rollback safety.
- Added explicit operator CLI requiring `--execute --confirm-empty-target` for writes; credentials are read from environment and driver errors are sanitized.
- Added focused tests for dry-run, ID preservation, target non-overwrite, schema mismatch, batch validation, PostgreSQL URL contract, rollback, and CLI confirmation.
- Live runtime and deployment unchanged; no live database copy or PostgreSQL cutover.

## Patch 92 — PostgreSQL Backup Integrity & Recovery Runbook
- Added `backend/backup_manifest.py` to create and verify SHA-256 manifests for backup artifacts, with overwrite protection, safe filename validation, streaming hashing, and atomic manifest publication.
- Added focused tests for manifest creation, verification, tampering, traversal, empty input, and missing artifacts.
- Added `PATCH_92_POSTGRESQL_BACKUP_RECOVERY_RUNBOOK.md` describing provider backups/PITR, encrypted off-repository storage, archive inspection, isolated restore rehearsal, integrity checks, rollback principles, and cutover exit criteria.
- No production backup, database connection, restore, deployment, or GitHub push was performed.

## Patch 93 — PostgreSQL Restore Rehearsal Evidence Gate
- Added a strict validator for operator-produced PostgreSQL restore rehearsal evidence: isolated environment names, timezone-aware timestamp, backup manifest SHA-256, eight required success checks, and matching row counts.
- Added focused tests for valid evidence and invalid/missing evidence cases.
- This validates the evidence record only; it does not perform or independently verify a PostgreSQL restore. No production database, Render service, or GitHub repository was changed.

## Patch 94 — PostgreSQL operational completion toolkit
- Added executable PostgreSQL custom-format backup and isolated restore rehearsal CLI with SHA-256 manifest validation, empty-target guard, table/row-count reconciliation, integrity checks and evidence output.
- Kept application smoke testing and restore-target disposal as explicit operator confirmations; no evidence is fabricated.
- Added SQLite-runtime compatibility audit and optional real PostgreSQL integration test for all 28 mapped tables.
- GitHub Actions now provisions PostgreSQL 16 for integration testing.
- Production readiness continues to block cutover while live FastAPI/agent runtime remains SQLite-specific.
