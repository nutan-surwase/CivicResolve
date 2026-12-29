# CivicResolve — Progress 09: Full Functional & Reliability Audit

**Base:** Progress 08 — Supervisor Access Control  
**Scope:** cumulative code audit, missing-flow fixes, security hardening, regression testing  
**Status:** local automated verification passed; live integrations and browser/device E2E remain unverified.

## 1. New findings and fixes

### Notification and webhook reliability
- Added a durable SQLite email notification outbox for verified citizen status updates.
- Status emails are queued even when Brevo is not configured yet; the queue waits without consuming attempts and can deliver after configuration is added.
- Failed email deliveries retry up to five attempts with exponential backoff. A lease token prevents concurrent workers from sending the same queued row at the same time.
- Event keys prevent duplicate outbox rows for the same citizen status event.
- Added a durable webhook outbox with the same lease/claim protection, bounded retries, backoff, and final failure state.
- Webhook error logs store a safe error class/status rather than raw exception strings that might contain a secret URL/query token.
- Delivery state, attempt count, last error and pending queue counts are visible to authorized staff; recipient email addresses are not exposed in the log API.
- SLA auto-escalation now creates the citizen in-app status update and queues the verified citizen's email status notification.
- Department mock notification records remain clearly labelled as mock; they are not falsely represented as real delivery.

### OTP and account security
- Fixed a transaction bug: incorrect OTP attempt counters were updated and then rolled back when the endpoint raised an HTTP error. Failed attempts now commit, and the sixth attempt is rejected after five failures.
- OTP challenge rows are stored before email sending; if sending fails, the challenge and pending registration are cleaned up so a code is never emailed before it exists in the database.
- Added per-IP rate limits for OTP request, OTP verification and login endpoints, in addition to per-email/phone OTP limits.
- Added request length limits for login, complaint, dispute, review and analysis payloads; audio uploads now validate base64, MIME type and a 10 MB decoded size limit.
- Added pending-registration collision checks for an email/phone pair.
- The shared demo Officer account is now bound to one department (Water Department by default); a user cannot select another department in the login form to gain access.
- Added optional `DEMO_OFFICER_ACCOUNTS_JSON` configuration for separate department-specific Officer accounts. Existing demo Officer credentials remain intact for their assigned department.

### Workflow and privacy correctness
- Citizen resolution confirmation is rejected until the case is actually Resolved or Closed.
- Agent-desk citizen disputes now create the same citizen status notification and email outbox event as the main citizen portal.
- Terminal cases cannot be mutated through the officer review endpoint; reopening remains the dedicated citizen dispute flow.
- A Department Officer cannot reroute a case to a different department; only a Supervisor can do that.
- Category overrides preserve Human Review for protected cases.
- Officer portal identity masking now also respects current Category Master sensitive / identity-hiding flags, including when a master-sheet update makes an existing category protected.
- Officer portal department filtering is applied in SQL before the 1,000-row limit, preventing other departments' recent cases from crowding out the Officer's own cases.

### Dataset, AI and observability hardening
- CSV uploads now validate meaningful row values, duplicate category IDs, positive finite SLA values, and required references before replacing active files.
- Duplicate aliases targeting the same dataset are rejected.
- Dataset upload clears the analysis cache as well as the retrieval index; rollback clears stale cache too.
- Upload reads are bounded before loading the full file into memory, and temporary files are cleaned up on failure.
- Invalid / non-finite model confidence fails closed to Human Review; model-provided counts, sentiment, language and text fields are bounded/validated.
- Gemini embeddings reject non-finite/zero vectors; incomplete batches and invalid cached matrices are rejected; retrieval ignores invalid similarity scores and falls back to local vectors when Gemini retrieval fails.
- Embedding cache keys include the embedding model name to avoid reusing vectors from a different model.
- Langfuse HTTP error responses are now treated as delivery failures and retried three times in the background; the error is surfaced in agent status.
- Staff action logs now include email delivery status without exposing recipient details.
- Fixed unclosed `.env` file handles.
- Demo time-shift now has a bounded day range and records the actor as `HUMAN_SUPERVISOR`.
- Updated UI explanatory copy so the SLA estimator is honestly described as a heuristic, and real Brevo status email vs mock department notification is distinguished.

## 2. Configuration additions

`backend/.env.example` now documents optional integration settings:
- `DEMO_OFFICER_DEPARTMENT`
- `DEMO_OFFICER_ACCOUNTS_JSON`
- `GEMINI_API_KEY`
- `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`
- `WEBHOOK_URL`
- `AGENT_SCHEDULER`, `AGENT_SCAN_SECONDS`

Citizen verification remains **email-only**. No SMS provider or SMS delivery was added.

## 3. Automated verification

- Backend test suite: **84 passed** (including regression, security, workflow, outbox retry/lease, OTP lockout, dataset rollback, role isolation, privacy masking, SLA and AI confidence cases).
- Python compilation: passed for backend modules and test files.
- JavaScript syntax: passed for `app.js`, `agent.js`, and `translations.js`.
- HTML structural check: no duplicate element IDs; literal selectors in `app.js` resolve to HTML elements. The six `agent.js` selectors absent from static HTML are generated dynamically by the analysis form as expected.
- Original demo database restored after tests; SHA-256 matches the Progress 08 baseline:
  `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`
- ZIP integrity: checked after packaging; no `.env`, API key, OTP pepper, Python cache or test cache is included.

## 4. Not claimed as verified

- Browser UI E2E could not run in this environment: Chromium navigation was blocked with `ERR_BLOCKED_BY_ADMINISTRATOR`. JS syntax and API/TestClient tests passed, but that is not a substitute for browser interaction testing.
- Live Render frontend/backend deployment was not exercised or updated in this progress package.
- Real Brevo email delivery/retry, Gemini API, Langfuse cloud ingestion, and external webhook delivery were tested with controlled mocks only, not live provider credentials.
- Marathi/Hindi speech recognition and playback on real devices/browsers remain unverified.
- The SLA model remains a transparent historical heuristic, not a trained machine-learning probability model.
- Authentication is still a lightweight demo/session implementation. Production use should replace demo passwords with managed identity/password hashing and use a persistent session store. Set strong unique credentials and a strong `CIVICRESOLVE_OTP_PEPPER` before production.
- Delivery outboxes provide retryable at-least-once delivery. A process crash after a provider accepts a message but before the database records success can still cause a duplicate on recovery; external exactly-once delivery cannot be guaranteed without provider-supported idempotency.

## 5. Existing deployment and next verification

Existing Render URLs and service structure are unchanged in this ZIP. This package has not been pushed to GitHub or deployed to Render. After GitHub is connected, the same `nutan-surwase/CivicResolve` repository can be updated; then the existing Render services should be checked with live health, login, citizen submission, officer review, email, webhook and browser/device E2E tests.


## 6. Additional verification safeguards (Progress 10)

- Found that the earlier auth test class inserted fixtures into the packaged demo database. All auth tests now use a per-test temporary SQLite database, with the agent database pointed to the same temporary file. A pytest bootstrap also selects an isolated database before importing the app, because application startup initializes schemas during import. Both backend modules now honor `CIVICRESOLVE_DB_PATH`. The original packaged demo database is restored from the Progress 08 baseline.
- Added `/api/health/ready` as a database readiness probe while preserving the existing liveness endpoint. The readiness response exposes only a generic database check and no secret/configuration values.
- Added a GitHub Actions CI workflow for backend regression tests, Python compilation and frontend JavaScript syntax checks on pushes and pull requests to `main`.
- Added `backend/requirements-dev.txt` to install pytest reproducibly in CI and ignored local pytest/node caches.


## 7. Progress 10 verification results

- Backend regression suite: **84 passed** after adding readiness success/failure tests and making the test bootstrap isolate import-time DB initialization.
- `CIVICRESOLVE_DB_PATH` is honored by both `main.py` and `agentic.py`.
- The original packaged demo database SHA-256 matches the Progress 08 baseline exactly: `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.
- Python compilation, all three frontend JavaScript syntax checks, and HTML duplicate-ID checks passed locally.
- GitHub Actions workflow has been added to run these checks on pushes and pull requests. A hosted GitHub Actions run has not yet occurred because this Progress 10 package has not been pushed to the repository.


## 8. Progress 11 — Authentication regression and integration-surface audit

- Added regression coverage for `/api/auth/me`, logout token revocation, expired-session rejection/removal, successful existing-citizen email OTP login, unknown-account OTP privacy, and rejection of anonymous/citizen access to the legacy staff status endpoint.
- Backend regression suite now reports **89 passed** with `ResourceWarning` promoted to errors.
- Re-ran Python compilation and all three frontend JavaScript syntax checks successfully.
- Static HTML/JavaScript selector audit: 117 HTML IDs, zero duplicate IDs, 12 literal JS ID selectors checked, zero missing matches. Dynamically generated Agent Desk elements are not counted as literal static selectors.
- Packaged demo database SHA-256 remains exactly `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`; schema contains the expected grievance, audit, agent trace, notification, incident and SLA tables.
- Documentation audit found stale README statements that described all notifications/webhooks as simulated. README now distinguishes real Brevo citizen email (when configured), mock department-channel records, optional real webhook delivery, and the absence of WhatsApp/SMS integration.
- Existing ownership checks were inspected: citizen dispute, agent tracking, resolution confirmation, and agent dispute require citizen ownership; staff case/trace access is role/department guarded. Legacy status update is staff-authenticated and regression-tested against anonymous and citizen sessions.

### Progress 11 limitations / not verified
- Live Render URLs could not be resolved from this environment (DNS/network restriction); no live deployment result is claimed.
- Browser end-to-end interactions remain unverified because Chromium was blocked in the prior environment. Static JS syntax and backend TestClient coverage do not prove real browser behavior.
- Real Brevo, Gemini, Langfuse, and external webhook delivery still require live credentials/controlled endpoints for verification. Marathi/Hindi speech on physical devices is not verified.
- GitHub Actions has not had a hosted run, and this cumulative package has not been pushed or deployed.

## 9. Progress 12 — Frontend truthfulness and feature-status consistency

A fresh cross-check of the visible dashboard copy against backend behavior found stale wording left in the frontend language dictionaries. The backend already had a historical SLA risk estimator, an evidence-quality/insufficient-history guard, a durable verified-citizen email outbox, mock department notification records, and optional webhook delivery. However, some dashboard translations still described the SLA watchlist as placeholders and claimed all notifications/webhooks were simulated.

Changes made:
- Replaced the obsolete SLA placeholder text in the English, Marathi and Hindi dashboard dictionaries with the same accurate explanation already used by the page: the estimator is a historical heuristic, not a trained ML probability, and it does not invent a probability when evidence is insufficient.
- Replaced the obsolete notification claim with accurate language: department notifications are mock records; verified citizen status emails use Brevo when configured; optional webhooks run only when configured.
- Added `backend/tests/test_frontend_truthfulness.py` to prevent these known stale claims from returning and to check that the dashboard's SLA/notification claims match the documented implementation.

Progress 12 verification:
- Backend suite: **90 passed** with `ResourceWarning` treated as errors.
- Python compile: passed.
- JavaScript syntax (`app.js`, `agent.js`, `translations.js`): passed.
- HTML IDs: 117, no duplicates.
- Packaged demo database SHA-256 remains `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.
- ZIP integrity: verified after packaging.

The copy correction does not turn mock department messages into real notifications. Live Render, browser E2E, real provider delivery and device speech remain unverified as stated above.

## 10. Progress 13 — Authentication rate-limit memory-bound audit

A focused resource-exhaustion review found that the per-IP authentication rate limiter retained one in-memory deque for every distinct client IP. Entries were expired only when that same IP returned. A deployment receiving many one-off IPs could therefore accumulate stale limiter keys indefinitely even though each individual request was rate-limited.

Changes made:
- Added periodic stale-bucket pruning using the longest configured authentication window (600 seconds).
- Added a hard maximum of 4,096 active limiter keys; when the cap is reached, stale entries are removed and the oldest remaining bucket is evicted to keep memory bounded.
- Kept the existing per-IP request limits and response behavior unchanged.
- Added regression tests for stale bucket removal and hard-cap enforcement.

Progress 13 verification:
- Backend regression suite: **92 passed** with `ResourceWarning` treated as errors.
- Python compilation: passed.
- JavaScript syntax (`app.js`, `agent.js`, `translations.js`): passed.
- HTML structural audit: 117 IDs, no duplicates; 12 literal JavaScript ID selectors checked, none missing.
- CI workflow YAML parsed successfully with the available YAML parser. (The parser uses YAML 1.1 boolean conventions for the GitHub key `on`; the source file retains the expected GitHub Actions syntax.)
- Packaged demo database SHA-256 remains exactly `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.

Not verified: live Render, browser/device E2E, live Brevo/Gemini/Langfuse/webhook providers, and hosted GitHub Actions. This ZIP has not been pushed or deployed.

## 11. Progress 14 — Session-memory and deployment CORS configuration audit

A further authentication/resource audit found that expired bearer sessions were only removed when the same token was used again. Unlike the rate-limit buckets fixed in Progress 13, the session dictionary had no expiry sweep or hard capacity. The CORS policy was also hard-coded to `*`, leaving no deployment-time allowlist option.

Changes made:
- Added periodic expired-session pruning and malformed-expiry cleanup.
- Added a configurable hard cap for in-memory demo sessions (`AUTH_SESSION_MAX_KEYS`, default 10,000); oldest sessions are evicted if the cap is exceeded.
- Added a configurable session lifetime (`SESSION_TTL_SECONDS`, minimum 60 seconds).
- Kept the existing in-memory session interface and demo login flow compatible with current code/tests.
- Added `CIVICRESOLVE_CORS_ORIGINS` as a comma-separated exact-origin allowlist setting; the existing wildcard remains the backward-compatible default for local/demo behavior. Browser credentials remain disabled and allowed methods/headers are explicitly listed.
- Updated `.env.example` and README deployment guidance to explain these settings and their limitations.
- Added two regression tests for expiry/malformed-session pruning and session-cap enforcement.

Progress 14 verification:
- Backend regression suite: **94 passed** with `ResourceWarning` treated as errors.
- Python compilation: passed.
- Frontend JavaScript syntax checks: passed for `app.js`, `agent.js`, and `translations.js`.
- HTML structural audit: 117 IDs, no duplicate IDs.
- Demo database SHA-256 remains exactly `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.

Limitations still open:
- Sessions remain process-local and in-memory. They are now bounded, but are not shared across multiple Render workers and are lost on restart. A durable shared identity/session provider remains necessary for production.
- The default CORS value remains `*` for backward compatibility; deployment must set `CIVICRESOLVE_CORS_ORIGINS` to the exact frontend origin before public production use.
- Rate limiting also remains process-local; multi-worker deployments need a shared rate-limit store.
- Live Render, browser/device E2E, hosted GitHub Actions, live Gemini/Brevo/Langfuse/webhook delivery and Marathi/Hindi device speech are not verified. This progress package has not been pushed or deployed.

## Progress 15 — Citizen Dispute End-to-End Integrity

### Audit findings
- The citizen dispute/reopen API existed, but the registered citizen tracking list did not expose a dispute action for already Resolved/Closed grievances. The only UI trigger was attached to the immediate submission result, which is generally not when a case becomes resolved.
- The main citizen portal dispute endpoint reopened the grievance and wrote an audit entry, but did not clear the agent's previous resolution confirmation/decision or create the agentic escalation dispatch and internal notification records. The separate agentic dispute endpoint already performed those actions, so the two supported routes were inconsistent.

### Changes
- Added a Dispute / reopen action beside citizen-owned cases in Resolved or Closed state.
- Added non-empty reason validation, URL-safe reference encoding, and citizen tracking refresh after dispute.
- Aligned the main citizen portal dispute endpoint with the agentic workflow: clears prior citizen resolution confirmation, marks the agent decision as `REOPENED_BY_DISPUTE`, records the grievance-redressal-officer dispatch, creates the internal notification, and preserves the citizen status/email notification flow.
- Extended workflow regression assertions for dispatch destination and internal notification.
- Added frontend regression checks for the dispute action and refresh behavior.

### Verification
- Backend tests: 96 passed with `ResourceWarning` treated as errors.
- Python compilation: passed.
- JavaScript syntax checks: passed for app.js, agent.js, translations.js.
- Existing demo database remains unchanged (SHA-256: `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`).
- Browser-based end-to-end behavior and live deployment remain unverified in this environment.

## Progress 16 — Citizen account-isolation workflow audit

### Audit scope
- Traced the citizen-owned grievance lifecycle across registration/session identity, grievance-link ownership, citizen tracking, and dispute/reopen authorization.
- Checked whether one registered citizen can view another citizen's tracking records or dispute another citizen's grievance.

### Findings and changes
- No implementation defect was reproduced in the tested ownership checks: the tracking endpoint filters by the authenticated `citizen_id`, and the dispute endpoint verifies the grievance-to-citizen link before changing state.
- The previous suite did not contain a single regression test exercising cross-account tracking visibility and cross-account dispute denial together.
- Added `test_citizen_tracking_and_dispute_are_isolated_between_accounts`: verifies the owner sees their own case, a second citizen sees no case, the second citizen receives HTTP 403 when attempting to dispute it, and the owner can successfully reopen it into Human Review.
- No production code or demo data changes were needed for this audit finding.

### Verification
- Backend suite: **97 passed** with `ResourceWarning` treated as errors.
- Python compilation: passed.
- JavaScript syntax checks: passed for `app.js`, `agent.js`, and `translations.js`.
- HTML structural audit: 117 IDs, no duplicates; 68 static ID selectors checked, none missing.
- Demo database SHA-256 unchanged: `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.
- ZIP integrity: verified.

### Still not verified
- Full real-browser citizen registration-to-submission journey.
- Live Render, hosted GitHub Actions, Gemini, Brevo, Langfuse, external webhook delivery, and real-device Marathi/Hindi speech.
- Multi-worker shared sessions and shared rate limiting remain production limitations.

## Progress 17 — Officer and Supervisor workflow authorization audit

### Audit scope
- Reviewed the staff portal query and department filter, role checks, ticket review actions, category override/rerouting, resolution notes, status transitions, notifications, and audit attribution.
- Checked the officer and supervisor paths separately, including attempts by a citizen to call staff endpoints.

### Findings
- Existing department scoping and cross-department officer denial were working in the covered routes.
- Supervisor cross-department rerouting was implemented but lacked a focused end-to-end regression test that checked the changed category/department and audit actor together.
- Officer denial of cross-department category rerouting and citizen denial of staff-only endpoints also lacked direct regression coverage.
- Sensitive identity masking and department filtering in the officer portal needed a combined regression check. A Water Department officer must not see cases routed to the Grievance Redressal Officer; the Supervisor portal can see the case, but the citizen identity must remain masked.
- No production-code defect was reproduced in these tested authorization paths, so no production behavior was changed.

### Added regression tests
1. `test_supervisor_can_reroute_and_audit_department_change`
2. `test_officer_cannot_reroute_own_case_to_another_department`
3. `test_citizen_cannot_access_staff_portal_or_review_action`
4. `test_officer_portal_masks_sensitive_identity_and_limits_department`

### Verification
- Backend suite: **101 passed** with `ResourceWarning` treated as errors.
- Python compilation: passed.
- JavaScript syntax checks: passed for `app.js`, `agent.js`, and `translations.js`.
- HTML structural audit: 117 IDs, no duplicate IDs.
- Static JS ID selectors: 79 checked, none missing.
- Demo DB SHA-256 unchanged: `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.
- No real-browser E2E, live Render, external provider, or hosted GitHub Actions result is claimed.

### Still open
- Full officer/supervisor UI browser journey and real multi-account login behavior.
- Multi-worker shared sessions and shared rate limiting.
- Hosted GitHub Actions run, GitHub push, Render deployment, and live integration verification.

## Progress 18 — AI intake confidence and prompt-boundary audit

### Audit scope
- Reviewed citizen category confirmation/override, model and RAG confidence calculation, Gemini prompt construction, category-master policy gate, sensitive-case guard, duplicate grouping, and AI audit trace.
- Focused on whether a citizen-corrected category receives a confidence score supported by all available evidence, and whether untrusted complaint text can break the prompt's complaint-data boundary.

### Findings and fixes
- **Confirmed defect:** the citizen category-override confidence formula multiplied the model's self-confidence by zero (`0.5 * ex["llm_conf"] * 0`). This silently discarded model confidence whenever a citizen selected a different category.
- Replaced the inline formula with `citizen_category_confidence()`. It combines model confidence, retrieval agreement for the selected category, and top retrieval similarity; it is bounded by the original pipeline confidence and fails closed on invalid/non-finite inputs.
- **Prompt-boundary hardening:** complaint text was interpolated directly inside XML-like `<complaint>` tags. A complaint containing closing/opening tags could imitate prompt structure. The complaint payload is now HTML-escaped before insertion, preserving it as data.
- Existing sensitive-case and category-master policy gates remain unchanged.

### Added regression tests
1. `test_category_override_keeps_model_confidence_in_calculation`
2. `test_category_override_confidence_fails_closed_for_invalid_inputs`
3. `test_gemini_prompt_escapes_untrusted_complaint_markup`

### Verification
- Backend suite: **104 passed** with `ResourceWarning` treated as errors.
- Python compilation: passed.
- JavaScript syntax checks: passed for `app.js`, `agent.js`, and `translations.js`.
- Demo database SHA-256 unchanged: `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.
- ZIP integrity: verified.

### Still open
- Live Gemini prompt/response behavior and live API credentials were not tested; prompt escaping is covered by a deterministic mocked regression test.
- Full real-browser citizen/AI journey, live Render, hosted GitHub Actions, Brevo, Langfuse, external webhook delivery, and real-device Marathi/Hindi speech remain unverified.
- Multi-worker shared sessions and shared rate limiting remain production limitations.
- GitHub push and Render deployment have not been performed.

## Progress 19 — Duplicate detection database lookup audit

### Audit scope
- Re-ran the complete existing backend regression suite before changes.
- Reviewed duplicate candidate SQL selection, embedding-mode compatibility, vector-shape checks, recency window, category matching, locality overlap, taluka signal, and the seven-day matching boundary.
- Reviewed SLA evidence filtering, insufficient-history behavior, breach escalation, alert uniqueness, webhook retry/lease behavior, and citizen email outbox handoff.

### Findings
- Existing duplicate score-rule tests covered acceptance thresholds, but there was no direct regression test exercising `find_duplicate()` against SQLite rows and persisted embedding metadata.
- No production-code defect was reproduced in the duplicate lookup path during this stage. The existing conservative locality/category rules were retained; no production behavior or demo data was changed.
- Added two database-level regression tests: one confirms a same-category/same-location candidate is found from persisted embedding data; the other confirms a high semantic match at an unrelated location is rejected.

### Added regression tests
1. `test_database_duplicate_lookup_finds_matching_category_and_location`
2. `test_database_duplicate_lookup_rejects_unrelated_location`

### Verification
- Backend suite: **106 passed** with `ResourceWarning` treated as errors.
- Python compilation: passed.
- JavaScript syntax checks: passed for `app.js`, `agent.js`, and `translations.js`.
- HTML structural audit: 117 IDs, no duplicates.
- Demo DB SHA-256 unchanged: `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.

### Still open / not verified
- No live Gemini embeddings or production duplicate behavior against live citizen submissions was tested.
- SLA calculations are historical heuristics, not a trained ML model.
- Real Brevo/webhook delivery, live Render, real-browser E2E, hosted GitHub Actions, and real-device Marathi/Hindi speech remain unverified.
- Multi-worker shared sessions and shared rate limiting remain production limitations.
- No GitHub push or Render deployment has been performed.

## Progress 20 — Frontend submission and API error-handling audit

### Audit scope
- Reviewed the citizen complaint submission journey from AI analysis and citizen confirmation through grievance creation and dashboard refresh.
- Reviewed the shared frontend API request helper for JSON and non-JSON server responses, expired-session cleanup, and error visibility.

### Findings and fixes
- **Duplicate-submit race:** the complaint form had no in-flight submission guard. Rapid repeated clicks/Enter presses could start multiple AI analysis and grievance-create requests before the first request completed. Added a form-level in-flight lock, disabled the submit button while the operation is active, and restored it in `finally`, including when the citizen cancels confirmation or a request fails. This is client-side protection; backend idempotency remains a separate production-hardening opportunity.
- **Non-JSON API errors:** the shared request helper unconditionally called `response.json()`. A proxy, gateway, or server error returning HTML/plain text could therefore surface a JSON parse exception instead of a useful API error. The helper now handles JSON and text responses safely, bounds text error detail, and includes the HTTP status as fallback. Expired 401 responses also clear the anonymous-mode session flag along with the token and role.

### Added regression tests
1. `test_complaint_submission_is_locked_until_request_finishes`
2. `test_api_request_handles_non_json_errors_and_clears_expired_identity`

### Verification
- Backend suite: **108 passed** with `ResourceWarning` treated as errors.
- Python compilation: passed.
- JavaScript syntax checks: passed for `app.js`, `agent.js`, and `translations.js`.
- HTML structural audit: 117 IDs, no duplicates.
- Literal `app.js` ID selectors: 68 checked, none missing.
- Demo DB SHA-256 unchanged: `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.
- ZIP integrity: verified after packaging.

### Not verified / remaining
- Browser-based double-click/keyboard E2E has not been run; the lock is covered by static regression checks, not a real browser automation session.
- Backend idempotency keys for grievance creation are not implemented; a retry from another tab/device or network replay could still create a second grievance.
- Live Render, hosted GitHub Actions, Gemini, Brevo, webhook delivery, and real-device Marathi/Hindi speech remain unverified.
- Multi-worker shared sessions and shared rate limiting remain production limitations.
- This package has not been pushed to GitHub or deployed to Render.

## Progress 21 — Backend grievance idempotency and retry safety

Progress 20 fixed duplicate clicks within one browser form, but repeated POSTs from network retries, multiple tabs, or clients could still create separate grievance records. Added a server-side idempotency reservation table keyed by authenticated citizen/session plus a client-supplied idempotency key. Identical retries return the original response; conflicting payload reuse and concurrent in-progress retries are rejected with HTTP 409. The frontend preserves a key for retries of the same complaint payload and creates a new key after edits.

Four focused regression tests were added. Final suite: **112 passed** with ResourceWarnings treated as errors. Python compilation, frontend JavaScript syntax, HTML ID audit and packaged demo database checksum all passed. The demo database remains byte-for-byte unchanged. A crash after pipeline commit but before response caching can leave a reserved key requiring reconciliation; no browser E2E, hosted CI, live provider or Render deployment is claimed.

## Progress 22 — Idempotency checkpoint recovery audit

### Audit scope
- Continued from Progress 21 and re-ran the full suite before modifying the project: **112 passed**.
- Reviewed the new grievance idempotency reservation lifecycle, the interval between AI pipeline persistence and response caching, and the retry behavior after interrupted requests.

### Three changes made
1. **Recovery checkpoint schema:** added a nullable `grievance_id` column to `grievance_idempotency`, with an in-place migration for existing databases.
2. **Immediate ticket checkpoint:** immediately after the grievance pipeline returns a committed ticket ID, the backend stores that ID against the reserved idempotency key before downstream notification and response work.
3. **Retry reconstruction:** when a repeated request finds a matching reservation with a saved grievance ID but no cached response, it reconstructs a safe response from the persisted grievance row and caches it. If the checkpoint points to a missing grievance, the request remains safely blocked with HTTP 409 rather than creating another ticket.

### Added regression tests
- `test_idempotency_retry_recovers_ticket_when_response_cache_is_missing`
- `test_idempotency_recovery_rejects_missing_checkpoint_target`
- `test_idempotency_schema_has_recovery_checkpoint_column`

### Verification
- Full backend suite: **115 passed** with `ResourceWarning` treated as errors (baseline before changes: 112 passed).
- Python compilation: passed.
- JavaScript syntax checks: passed for `app.js`, `agent.js`, and `translations.js`.
- HTML structural audit: 117 IDs, no duplicates.
- Demo database SHA-256 unchanged: `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.
- ZIP integrity: verified after packaging.

### Remaining limitation / not verified
- A very narrow crash window remains between the grievance pipeline committing the grievance and the immediately-following checkpoint write. The key remains reserved in that case and returns HTTP 409; automatic identification/recovery of that uncheckpointed ticket is not claimed because matching by complaint text/location could attach the wrong citizen's record.
- Browser E2E, live Render, hosted GitHub Actions, live Gemini/Brevo/webhooks, real-device Marathi/Hindi speech, and multi-worker shared sessions/rate limits remain unverified. No GitHub push or Render deployment was performed.


## Progress 23 — Notification, webhook, and transaction reliability audit

### Audit scope
- Continued from Progress 22. Reviewed both durable delivery outboxes, lease claiming/recovery, retry behavior, staff-visible delivery state, exception logging, and existing migration compatibility.
- Re-ran the complete backend suite before/after changes and repeated the focused delivery reliability suite.

### Three changes made
1. **Atomic outbox worker claims:** email and webhook workers now begin their claim transaction with SQLite `BEGIN IMMEDIATE`. This serializes the select-and-claim section across processes so two workers cannot independently select the same eligible row before either records its lease. Existing per-row lease-token checks remain in place when recording delivery outcomes.
2. **Email exception redaction:** unexpected exceptions from the email sender are now recorded as a bounded exception-type code (for example `delivery_error_RuntimeError`) rather than storing arbitrary exception text that could contain recipient data, request URLs, or provider credentials.
3. **Recovery and privacy regression coverage:** added tests for expired email lease recovery, expired webhook lease recovery, and redaction of secret-bearing email exceptions. Existing retry limits, idempotent event queueing, nested-worker lease protection, and webhook error redaction were rechecked.

### Added regression tests
- `test_email_worker_recovers_expired_lease_and_fences_old_worker`
- `test_email_worker_does_not_persist_provider_exception_secrets`
- `test_webhook_worker_recovers_expired_lease`

### Verification
- Baseline before changes: **115 passed**.
- Final full backend suite: **118 passed** with `ResourceWarning` treated as errors.
- Additional focused delivery suite: **34 passed** on multiple independent runs; one repeated batch invocation timed out in the execution environment, then the suite was rerun verbosely and all 34 passed. No failing assertion was observed.
- Python compilation, frontend JavaScript syntax, HTML ID uniqueness, demo database checksum, and ZIP integrity were checked after changes.
- Demo database SHA-256 remains `66a05344f0d69a765711c43884afa20fa57f2106b739759455f58d49b82da8e5`.

### Remaining limitations / not verified
- Email and webhook delivery remain **at-least-once**. If a provider accepts a message/request and the process crashes before SQLite records success, a retry can deliver it again; true exactly-once delivery requires provider-supported idempotency or a coordinated downstream protocol.
- The narrow grievance idempotency crash interval documented in Progress 22 remains.
- Persistent shared sessions and distributed rate limiting are still not implemented; current session/rate-limit state is process-local.
- Real Brevo, Gemini, Langfuse, and external webhook delivery were not exercised; tests use mocks. Real-browser E2E, real-device Marathi/Hindi speech, live Render health, and hosted GitHub Actions remain unverified.
- GitHub `main` is still at the earlier deployment commit. The available GitHub connector can read repository files, but this environment has no local Git checkout or authenticated deployment/push credential exposed for transferring this cumulative working tree. No push or Render deployment is claimed.

## Patch 25 — HackFusion gap-closure update

- Optional device coordinates, database migration and geospatial duplicate distance checks.
- Proactive 90-day recurrence alerts for supervisor review; no automated rejection or closure.
- Intake follow-up prompts for missing details.
- Hotspot responses include coordinate averages where available.
- Requirement coverage and final judging setup checklist: `HACKFUSION_REQUIREMENT_COVERAGE.md`.
- Verification: 124 backend tests passed; Python and JavaScript syntax checks passed; HTML IDs/selectors checked.

## Patch 38 — Department ID consistency

Aligned the remaining legacy department references with the canonical 20-department directory. Mapping was based on department names, not numeric padding: Water D01→D002, Electricity D02→D005, Sanitation D03→D003, Public Works D04→D001, Grievance Redressal D05→D020, Health D06→D004, Education D07→D011, and General Grievance Cell D08→D020. The two grievance-cell aliases were consolidated into one D020 human-review channel and one 1-day D020 SLA entry. Existing historical grievance records already used canonical IDs and were not changed. Backend regression suite: 140 passed; Python compilation and ZIP extraction passed; scans found no legacy D01–D08 references or out-of-range department IDs.


### Patch 41 — Taluka master
The Taluka master now contains 16 sample Nanded district talukas (T001–T016) instead of the single Demo Taluka record. A regression test checks row count, IDs, uniqueness, district labels, and department jurisdiction coverage.


## Patch 58 — Predictive SLA Intelligence
- Replaced the empirical historical exceedance heuristic with a trained logistic-regression classifier.
- Trained on 396 earlier resolved synthetic cases and evaluated on 100 later resolved synthetic cases (chronological 80/20 split); five elapsed-SLA snapshots per case.
- Features: category, department, taluka, priority, configured SLA duration and elapsed-SLA fraction. Bundled model artifact and reproducible `python train_sla_model.py` retraining command.
- Temporal holdout metrics: accuracy 0.620, ROC-AUC 0.625, Brier score 0.225. These are modest synthetic-demo metrics, not production calibration.
- Preserved insufficient-category-history safeguards and explicit SLA-breach handling.
- Backend suite: 192 passed; Python compilation passed.

## Patch 59 – Recurrence Prediction
Recurrence analysis now uses a trained experimental model in addition to transparent repeated-case detection. It reports a recurrence score for supervisor prioritization and includes temporal validation metrics. The bundled data is synthetic and the model's precision/AUC are weak, so it is not production-ready.

## Patch 60 — Department Bottleneck Prediction
- Forecasts next-30-day department inflow and expected resolution duration with trained regression models.
- Combines forecasts with current open backlog and available officer capacity to estimate bottleneck risk.
- Temporal validation: inflow MAE 0.973 cases; delay MAE 3.145 days.
- 199 backend tests passed. Synthetic-data limitation documented.


## Patch 61 — Department Workload Dashboard
Department workload is now visible as a table with pending, overdue, resolved and supporting status counts. The dashboard uses live grievance records and role-scoped visibility.

## Patch 62 — Escalation Alert Dashboard
Department-level advisory alerts now combine live overdue, escalated and human-review counts with the experimental 30-day capacity forecast. Supervisors can inspect all departments; officers remain scoped to their own department. Alerts include severity, explanation and a suggested human action. No automatic status changes or reassignment are performed.

### Patch 63 — Automatic Department Routing Validation
Category routing is now checked against canonical department IDs and active department–taluka mappings before an officer is selected. Unknown or missing jurisdiction is sent to human review rather than silently auto-assigned. The 20-department / 16-taluka matrix remains demo configuration, not an official jurisdiction source. Backend tests: 205 passed.


## Patch 64 — Automatic Officer Assignment
- Added verification-aware officer records; demo accounts remain labelled as demo.
- Non-demo officers require an organisational verification reference and remain in PENDING status until supervisor verification.
- Automatic assignment considers available demo or VERIFIED officers only, selecting the lowest pending-workload/capacity ratio within the mapped department.
- Retains department queue fallback when no eligible officer has capacity.
- Validation: 208 backend tests passed. Real government staff data was not supplied and has not been invented.

## Patch 65 — Department Work-Order Execution
- Work orders now include a stable work-order ID and canonical department ID.
- Added per-department HTTPS endpoint configuration (`DEPARTMENT_WEBHOOK_D001` … `DEPARTMENT_WEBHOOK_D020`); demo `.invalid` targets are never called.
- Persistent delivery outbox records retry attempts, HTTP response code and endpoint-acceptance timestamp.
- Added supervisor delivery-status endpoint with per-department configuration and latest delivery state; endpoint URLs and secrets are not exposed.
- A 2xx response confirms endpoint acceptance only, not human receipt or completed department action. No authorised real department endpoint was supplied, so live government delivery remains unverified.
- Validation: 212 backend tests passed; Python compilation passed.

## Patch 66 — Webhook Execution
- Added optional per-department bearer and HMAC-SHA256 authentication, with secrets sourced only from environment variables.
- Added stable event/idempotency headers for safe receiver-side deduplication.
- Retry worker now respects numeric `Retry-After` headers up to one hour in addition to exponential backoff.
- Supervisor delivery view reports aggregate sent, pending, retrying and failed counts, plus whether endpoint authentication is configured.
- Verification: 216 backend tests passed. No real government endpoint credentials were supplied; external live delivery remains unverified.

## Patch 67 — Automatic Escalation Notifications
- Added a supervisor-managed escalation recipient registry, scoped by canonical department ID.
- Recipients are inactive and pending until a supervisor records an independently obtained verification reference; only active VERIFIED recipients receive escalation events.
- Newly detected HIGH/BREACHED SLA events are queued to verified recipients through the existing authenticated, idempotent webhook outbox and retry worker.
- Added supervisor UI for recipient registration, verification/activation and deactivation.
- Existing demo contact data is never treated as verified recipient data.
- Validation: 218 backend tests passed; Python compilation and frontend JavaScript syntax checks passed. No actual department recipients or endpoints were provided, so live notification is not claimed.

## Patch 68 — Multilingual Audio Reader
CivicResolve now includes a MediKiosk-inspired browser audio reader for active dashboard views. The controls work across citizen and officer/supervisor workspaces and support English, Hindi and Marathi subject to installed browser voices. Auto-read is session-deduplicated; previous speech is cancelled before a new view is read. See `PATCH_68_MULTILINGUAL_AUDIO_READER.md` for limitations.

## Patch 69 — Citizen Voice Onboarding and Category Auto-Selection
- Added selected-language audio and blink highlighting for the two citizen account actions on the entry screen.
- Added Voice/Text modes to Citizen registration and OTP-login forms; spoken field prompts populate name/email/mobile fields where browser speech recognition is supported.
- Added selected-language reading and blink highlighting for the grievance form's Submit grievance action after the form is revealed.
- AI-detected category ID is matched to the approved category master and selected automatically in the citizen form when an exact match is available.
- Validation: 218 backend tests passed; `node --check` passed for `app.js` and `audio-reader.js`. Browser/device speech playback and microphone capture were not physically tested.


## Progress 15 — Central Agentic AI foundation and production transition tracking

Changes:
- Added `backend/central_agent.py` with role-specific Gemini function declarations and backend tool execution.
- Added authenticated `POST /api/agent/central-chat`.
- Added universal Central AI navigation/workspace for Citizen, Officer and Supervisor accounts.
- Citizen tool calls are limited to the caller's linked grievance records.
- Officer tool calls are restricted to the officer's department and taluka.
- Supervisor tools expose aggregate status/department data and scoped staff reads.
- The first release is read-only; no model-generated write action can be executed.
- Added `PATCH_81_CENTRAL_AGENTIC_AI.md` and `PRODUCTION_TRANSITION_PLAN.md`.

Verification:
- Backend suite: **244 passed**.
- Python compilation: passed.
- JavaScript syntax checks (`app.js`, `agent.js`, `translations.js`, `audio-reader.js`): passed.
- HTML structural check: 177 IDs, no duplicates.
- Live Gemini function-call request and real browser/device E2E remain unverified.

Production boundary:
- SQLite remains the active database; PostgreSQL migration is not completed.
- No live Render database was included in the ZIP or accessed. Live data export/backup and a controlled migration are required before cutover.
- Demo identity paths and existing deployment settings remain; exact-origin CORS, production identity/session policy and operational restore drills are still release gates.
- This package has not been pushed to GitHub or deployed to Render.

## Progress 15 — Patch 82 production readiness gate

Added a supervisor-only production readiness endpoint and a corresponding supervisor-only Central Agentic AI tool. The preflight is intentionally honest: a configured PostgreSQL URL does not count as PostgreSQL support while the application still uses SQLite-specific code. It reports blockers without returning secrets or connection strings. Central Agentic AI now enforces a total maximum of eight tool executions per request and will not execute model-requested tools outside the authenticated role's declared tool registry.

Verification: 248 backend tests passed in two non-overlapping batches (179 + 69); Python compilation passed; JavaScript syntax checks passed; HTML duplicate-ID audit passed; ZIP integrity passed. PostgreSQL migration, live Render backup/restore, live provider verification and browser/device E2E remain open. This patch is not approved for production deployment.

## Patch 83 — PostgreSQL migration preflight
- Implemented an offline SQLite snapshot/export utility with integrity checks and a SHA-256 manifest.
- Added 3 focused tests and a migration inventory/runbook.
- PostgreSQL runtime support is not enabled; production deployment is not authorised by this patch.

## Patch 84 — privacy-safe schema inspector
- Added a structural-only SQLite schema report generator and 3 focused tests.
- The actual Render database schema still needs an authorised snapshot before PostgreSQL DDL can be safely generated.


## Patch 85 update
PostgreSQL URL preflight added. SQLAlchemy/Alembic/psycopg dependencies added as groundwork only. SQLite remains the active runtime; no live DB cutover or deployment occurred. Focused tests: 22 passed. Full suite timed out after progressing beyond 83%.

## Patch 86
SQLAlchemy/Alembic infrastructure is now available as an opt-in foundation. The live application is still SQLite-backed; mapped models and reversible schema revisions are intentionally pending verified schema mapping and authorised backup validation.

### Patch 87
- First SQLAlchemy ORM mappings added for `grievances` and `audit`.
- Alembic metadata integration and a partial initial revision added.
- Existing runtime remains SQLite; complete schema migration and production cutover remain blocked pending full table mapping and verified backup.
- 9 focused tests passed; full suite attempt timed out.


Patch 88: SQLAlchemy mappings now cover all 28 tables found in the current source initializers. The Alembic chain has a second revision for the remaining tables. Live runtime remains SQLite pending dialect refactor, verified snapshot migration, and rollback rehearsal.

## Patch 89 — SQLite → PostgreSQL Data Migration Engine
- Added an opt-in batched SQLAlchemy Core migration engine with source SQLite snapshot transaction, schema/primary-key compatibility checks, empty-target protection, preserved IDs, row-count and order-independent checksum verification, and destination transaction rollback.
- Added an operator CLI that defaults to dry-run and requires explicit `--execute --confirm-empty-target` before writing.
- Added focused migration tests. Live app runtime, Render resources, GitHub, and production data remain unchanged.

## Patch 92
PostgreSQL backup integrity and recovery preparation added. The SHA-256 manifest helper is local-only and does not replace provider-managed backups or a real isolated restore rehearsal. Production cutover remains blocked until an actual PostgreSQL restore and data reconciliation are evidenced.

## Patch 93 — PostgreSQL Restore Rehearsal Evidence Gate
Added a local evidence-record validator and focused tests. A real isolated restore rehearsal is still required; this patch does not execute PostgreSQL restore commands or prove the evidence assertions. No production cutover or deployment was performed.

## Patch 94 update
PostgreSQL operational tooling and CI integration coverage have been added. The live application runtime is still SQLite-based; a full dialect refactor and authorised production data cutover remain open blockers. Do not set `DATABASE_URL` expecting the existing FastAPI runtime to switch to PostgreSQL.
