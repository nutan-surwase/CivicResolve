# HackFusion 4.0 — Requirement Coverage and Remaining Setup

This file separates what is implemented in this repository from what still depends on real datasets, credentials, or deployment verification. It is not a claim that every external service has been tested live.

## Core capability coverage

| Official capability | Repository status | What is present / what remains |
|---|---|---|
| 1. Conversational intake | **Partially implemented** | Marathi/Hindi/English text and browser voice input; optional Gemini transcription; structured category, summary, language, location, urgency, severity, affected count, sentiment and missing-details extraction; citizen confirmation; up to three clarification prompts added. The local fallback is rule/regex based, and the follow-up UI is a simple prompt rather than a full chat transcript. |
| 2. Safety and policy enforcement | **Implemented in prototype** | CSV category master controls sensitive, identity-hiding and auto-resolution flags; confidence threshold; sensitive/identity-hiding cases are routed to human review and cannot be automatically closed/rejected. Human review and audit records are present. Requires checking the actual judging master sheet is uploaded. |
| 3. Case memory / RAG | **Partially implemented** | Gemini embeddings when configured; top-k historical retrieval and evidence IDs; local hashed n-gram fallback when Gemini is unavailable. Historical vectors are persisted in SQLite (`rag_vectors`) and reused across backend restarts. The local fallback is not a dense semantic embedding model. |
| 4. Duplicate detection and grouping | **Improved; still conditional** | Semantic similarity + category + 7-day window + textual locality; optional latitude/longitude and configurable 2 km default radius when both reports have coordinates. Each grievance retains its own ID. Old records without coordinates continue to use text locality. Device location is opt-in in the citizen form. |
| 5. Predictive intelligence | **Trained prototype; production validation pending** | Replaced empirical SLA heuristic with a logistic-regression model trained on 496 resolved synthetic cases and validated on a chronological 100-case holdout. Uses category, department, taluka, priority, configured SLA and elapsed-SLA fraction. Holdout metrics: accuracy 0.620, ROC-AUC 0.625, Brier 0.225. SLA alerts/escalation, department bottleneck metrics, 90-day recurrence monitoring and supervisor review alerts remain. Synthetic-only metrics are not production evidence; retrain and recalibrate on verified representative data. Recurrence locality matching remains text-based. |
| 6. Real-world action | **Partially implemented** | SQLite workflow updates, designated-assignee field, department routing, audit trail, durable webhook retry outbox, citizen email through Brevo when configured, and mock department notification records. Real department endpoint delivery requires configured and tested webhook URLs. WhatsApp is not integrated as a live provider. |

## Supporting requirements

| Requirement | Status | Notes |
|---|---|---|
| Citizen portal and officer/supervisor dashboards | **Implemented in prototype** | Citizen submission/tracking/dispute; department-scoped officer queue; supervisor data upload, human review, SLA and bottleneck views. |
| Explainability and `AI_SYSTEM` audit actor | **Implemented in prototype** | Model, confidence, timestamp, action and concise reasoning are stored. Trace records include agent stages and retrieved-case summaries. Do not expose private model chain-of-thought. |
| Langfuse observability | **Partially implemented** | Integration code is present. Add `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, and `LANGFUSE_SECRET_KEY`; then verify actual traces and create/verify the public share link required for submission. The repository cannot create a real public share link without account access. |
| CSV evaluation data | **Mock history integrated; official evaluation status unverified** | Upload supports category master, grievance history, department SLAs, talukas and contact channels. This build bundles the user-uploaded 800-row synthetic mock history spanning 30 category IDs and 16 talukas. It is not labelled as official organizer data; replace it with the official evaluation corpus if the organizers provide one. |
| Designated department assignee | **Code implemented; data not configured** | Category-level and department-level `default_assignee` fields are supported. The supplied CSV values are blank, so real officer assignment will display as not configured until actual assignee IDs/names are supplied. |
| Live email/WhatsApp notifications | **Partially implemented** | Brevo email is available with credentials. Department notifications are currently mock records; WhatsApp is not connected. |
| GIS / map view | **Partially implemented** | Hotspot aggregation is available and now returns average coordinates when coordinates exist. A full interactive GIS map and geocoding service are not included. |
| Production security / scale | **Not production-ready** | Demo sessions and rate-limit buckets are process-local; no shared session store or production identity provider. Configure exact CORS origins and use persistent production infrastructure before real deployment. |

## New work in this build

- Added backward-compatible `latitude` and `longitude` columns to grievance storage and migration logic.
- Added optional validated coordinates to citizen submission and agent submission APIs.
- Added opt-in browser geolocation control; the citizen can continue without sharing coordinates.
- Added Haversine distance checks. If both cases have coordinates, a report beyond `DUPLICATE_GEO_RADIUS_KM` is not grouped even if the text locality matches.
- Added a rolling recurrence scanner that records a supervisor-review alert for repeated category/locality complaints; it never auto-closes or rejects a case.
- Added recurrence scan API endpoints and wired the supervisor scan button to run both SLA and recurrence scans.
- Added up to three follow-up prompts when the intake extraction identifies missing details.
- Added regression tests for geospatial distance, far-away duplicate rejection and recurrence alert idempotency.

## Required setup before final judging/demo

1. Upload the official category master, department directory, department SLA, taluka and grievance history files provided to your team. The current bundled CSVs are demo samples only.
2. Fill `default_assignee` in the category master or department directory with actual designated assignee identifiers.
3. Set `GEMINI_API_KEY` if you want live Gemini intake and dense embeddings; otherwise the system reports its local fallback mode.
4. Set Langfuse credentials and verify a real trace, then create and test the public trace share link requested by the submission brief.
5. Configure a controlled `WEBHOOK_URL` and test delivery/retries with a receiver. Department notifications remain mock unless explicitly configured.
6. Configure Brevo credentials and test an email to a verified test account. WhatsApp remains unintegrated.
7. Record the three required demo paths: routine eligible case, sensitive human-review case, and duplicate grouping or SLA/recurrence escalation.
8. Verify the deployed frontend/backend URLs, browser microphone/geolocation permissions, and all role restrictions in a real browser.

## Coordinate handling notes

- Coordinates are optional and only requested after the citizen presses **Use device location**.
- Latitude must be between -90 and 90; longitude between -180 and 180.
- Default duplicate radius is 2 km and can be changed with `DUPLICATE_GEO_RADIUS_KM` (bounded by the backend to 0.1–25 km).
- If either report has no coordinates, the older conservative textual locality matching is used. This means not every existing grievance can be geospatially clustered.

\n## Patch 36 — Historical mock grievance dataset integration

- `backend/data/mock_grievance_history.csv` now contains the user's uploaded 800-row / 20-column dataset.
- The backend loads it into historical case memory for RAG-style retrieval and resolution-duration evidence used by SLA heuristics.
- The supervisor control room displays dataset counts and a safe sample table. The preview omits complaint narratives and citizen identity.
- The citizen `My Grievances` table remains account-owned and does not include the historical reference records.
- Dataset profile checked: 800 rows, 30 category IDs, 16 talukas, 496 valid resolution durations, 127 sensitive/identity-hiding records, 93 historical AI-auto-closed examples; none of the sensitive/identity-hiding records are marked AI-auto-closed.
- Current category master remains the policy authority for new grievances; the historical dataset does not override safety rules.

## Duplicate incident grouping – Patch 57
- Groups semantically similar reports across different localities in the same taluka when coordinates are unavailable.
- Uses a configurable 30-day reporting window (1–365 days).
- Enforces a configured coordinate radius when both reports contain valid coordinates.
- Preserves individual grievance references and does not merge/delete submissions.
- Validated with regression tests for cross-locality, cross-period, outside-window, different-taluka, and distant-coordinate cases.

| Department bottleneck prediction | Implemented (experimental) | Trained 30-day department inflow and resolution-duration forecasts, combined with live demo backlog and available officer capacity; chronological validation included. Synthetic history only; not production-validated. |
