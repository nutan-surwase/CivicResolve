# Patch 79 – Move Civic Chat Intake to Citizen Dashboard

- Removed the Citizen Chat Intake panel from the staff AI Agent Desk (Department Officer and Supervisor view).
- Added a compact AI Agentic Desk directly below the Citizen dashboard heading / Submit a grievance action.
- Moved the existing guided chat intake controls and their existing IDs intact so `agent.js` continues to provide multilingual guided intake, voice transcription, Gemini-backed analysis, draft review, and explicit confirmation before submission.
- Kept staff-only operational AI panels (queue, SLA alerts, hotspots, tool/action logs, traceability) in the staff AI Agent Desk.
- No API keys or secrets added. No deployment performed.
