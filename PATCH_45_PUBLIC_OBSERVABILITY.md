# Patch 45 — Public Observability Guidance

- Added an explicit observability status note in the AI Agent Desk.
- Trace details distinguish private Langfuse project URLs from public share URLs.
- Added the Langfuse UI workflow: More actions → Make Public → Copy share link.
- Added setup and privacy guidance to README and `.env.example`.
- No fake public URL or share token is generated. A real public link must be created inside the user's Langfuse project and verified while logged out.

## External prerequisite

Set Langfuse project credentials in the backend environment, generate a new trace, and enable public sharing in Langfuse. This ZIP cannot contain account credentials or a live public share URL.
