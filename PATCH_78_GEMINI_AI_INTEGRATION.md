# Patch 78 — Gemini AI Integration

Based on Patch 77. Additive backend integration; no deployment or live Gemini call is performed by this patch.

## Existing Gemini features preserved
- Multilingual grievance extraction/classification and structured intake JSON.
- Gemini embeddings for semantic retrieval when configured.
- Voice transcription endpoint.
- Existing local rules/hash-embedding fallback and citizen confirmation/policy gates.

## Added capabilities
1. `POST /api/agent/citizen-assistant` — Citizen-only assistant. If a grievance ID is supplied, the backend verifies ownership and loads the actual record before prompting Gemini. The model is instructed not to invent status/deadline/officer facts. No-key/API-error fallback points users to verified My Grievances data.
2. `POST /api/agent/photo-review` — Citizen-only optional image review for JPEG/PNG/WebP, max 5 MB. Validates image signature, asks Gemini for an advisory issue/category/text-match assessment. It does not authenticate evidence, identify people, or decide case validity. Submission remains possible if analysis fails.
3. `GET /api/agent/officer-summary/{gid}` — Officer/supervisor-only summary and suggested verification actions. Enforces existing department and taluka scope for officers. Suggestions are advisory; no status/action is executed.
4. `GET /api/agent/supervisor-ai-insights` — Supervisor-only analysis of actual aggregate database counts by department, location and status. Gemini is instructed not to invent counts or recommend automatic penalties. Raw evidence is returned alongside generated insights.

## Environment variables for Render
- `GEMINI_API_KEY` — replace with a newly generated secret; do not commit it or put it in frontend code.
- `GEMINI_MODEL` — existing text/multimodal model setting (default remains `gemini-2.5-flash`).
- `GEMINI_EMBED_MODEL` — existing embedding model setting (default remains `gemini-embedding-001`).

No new provider API key or environment variable is introduced. Existing local fallback behavior remains available when Gemini is not configured or a call fails.

## Security and limitations
- Citizen assistant can only receive case details for a grievance linked to the authenticated citizen account.
- Staff summary uses existing role + department + taluka access checks.
- Supervisor insights require Supervisor role.
- Image analysis is optional and advisory; it is not proof of authenticity.
- Gemini responses are bounded/validated before returning. Existing policy engine, case assignment, SLA deadlines, email delivery, and account permissions remain backend-controlled.
- Live Gemini API delivery is not tested in this offline patch; configure a fresh key on Render and verify after deployment.
- This patch adds backend capabilities and API endpoints. The existing frontend UI has not been redesigned; endpoints can be connected to the relevant portal controls in the next UI change batch.

## Verification
- `python -m py_compile backend/main.py backend/agentic.py`
- Full backend test suite result recorded in `PATCH_78_VALIDATION_REPORT.md`.
