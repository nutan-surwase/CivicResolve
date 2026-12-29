# Patch 81 — Central Agentic AI foundation

## Scope
Introduces a role-aware Central Agentic AI entry point using the existing Gemini configuration and the existing authenticated CivicResolve session. This is an additive first release; existing citizen intake and staff AI Agent Desk workflows remain in place.

## Backend
- `POST /api/agent/central-chat` accepts a bounded message (1–2,000 characters) and a supported language.
- Gemini function calling is used to request only explicitly declared tools.
- Tool execution occurs on the backend, never in the browser.
- The backend re-checks the authenticated role and record scope for every tool call.
- The first release is read-only: there are no create, update, delete, assign, resolve, close, notification or settings tools.
- Tool-call loop is bounded to four model turns; output and tool names are bounded.
- Citizen tools can only read records linked to the authenticated citizen ID.
- Officer tools are restricted to the officer's department and taluka.
- Supervisor tools expose aggregate department/status counts and supervisor-authorised grievance reads.

## Frontend
- Adds a Central AI workspace entry visible to signed-in citizen, officer and supervisor accounts.
- The existing language selector is sent with each request.
- Chat output is rendered as text (not HTML).
- The UI clearly labels the assistant as read-only and keeps existing AI Agent Desk and citizen intake panels unchanged.

## Environment
Uses existing `GEMINI_API_KEY` and `GEMINI_MODEL` settings documented in `backend/.env.example`. The default model remains `gemini-2.5-flash`. No new provider key is required.

## Verification
- Role/tool registry, citizen ownership, officer department isolation, wrong-role denial, unauthenticated endpoint, and mocked Gemini function-call loop are covered by tests.
- Full backend suite: 244 passed.
- Python compilation and frontend JavaScript syntax checks: recorded in the package validation report.
- Live Gemini calls, browser/device E2E and production deployment are not claimed as verified.

## Production boundary
This patch is not a claim that the whole application is production-ready. The application still uses direct SQLite access in `main.py` and `agentic.py`. PostgreSQL migration requires a separately planned and tested schema/query migration and a verified backup/export of the live Render data. No live database was included in this ZIP, and no Render database was accessed or modified.
