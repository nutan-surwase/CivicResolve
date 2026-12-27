# CivicResolve Patch 78 – Citizen Photo Upload & Gemini Review Add-on

## Added in this incremental update
- Added optional photo selection to the citizen grievance form (JPEG, PNG, WebP; max 5 MB).
- Shows a local preview before submission.
- Sends the selected photo to the existing authenticated `/api/agent/photo-review` endpoint before the citizen confirmation step.
- Gemini returns an advisory observation, possible category, description/photo consistency signal, and suggested priority.
- Shows a warning when the image may not match the written grievance.
- Keeps photo-based category/priority as suggestions only; existing backend category master, urgency policy, human review, authorization, and grievance routing remain authoritative.
- Photo bytes are processed for analysis and are not saved as a publicly accessible attachment by this feature.
- If Gemini is unavailable, the citizen can continue with the written grievance.

## Validation
- Python compilation: passed.
- JavaScript syntax check (`node --check frontend/app.js`): passed.
- Full pytest suite: collection succeeded and tests progressed beyond 60%, but the run exceeded the available execution time and did not finish. Do not treat the full suite as passed.
- Live Gemini API call: not performed.
- Render deployment / GitHub push: not performed.

## Deployment configuration
Use the existing backend environment variables: `GEMINI_API_KEY`, `GEMINI_MODEL`, and `GEMINI_EMBED_MODEL`. Never put the API key in frontend code or commit it to Git.
