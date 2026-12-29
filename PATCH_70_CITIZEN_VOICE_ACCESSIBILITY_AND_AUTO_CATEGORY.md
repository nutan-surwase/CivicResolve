# Patch 70 — Citizen voice onboarding, focused reading, and automatic category

## Changes
- Kept the initial Marathi, Hindi, and English welcome sequence and language-choice highlight; improved speech startup by waiting briefly for asynchronous browser voice loading and increased speech rate slightly while keeping it moderate.
- Added spoken and blinking Through Voice / Through Text choices to both new-citizen registration and existing-citizen OTP-login entry screens. OTP verification itself is not automatically read.
- Kept the citizen grievance voice/text choice flow. Voice questions remain sequential; empty or unrecognized answers now stay on the same question and ask for a retry. Urgency answers must match a supported value before advancing.
- Added Marathi/Hindi/English number-word conversion for spoken mobile numbers in registration/login forms.
- On citizen dashboard entry, only the Submit grievance action is announced and highlighted. The grievance portal announces only the voice/text choices and focused question prompts / final submit action.
- Disabled automatic whole-page reading by default and hid its automatic toggle. Whole-page reading remains user-initiated through the existing Read Website control.
- Removed citizen-facing Category and Subcategory selectors. Category is matched against the approved category master from the AI analysis and sent as `category_id`; existing backend validation, department routing, and grievance-table category/subcategory display are retained.
- No backend schema or unrelated officer workflow changes were made.

## Validation
- `node --check frontend/app.js` — passed.
- `node --check frontend/audio-reader.js` — passed.
- `python -m compileall -q backend` — passed.
- `cd backend && PYTHONPATH=. python -m pytest -q tests` — 218 passed.

## Runtime limitation
Browser speech output and speech recognition depend on the browser, microphone permissions, network speech service, and installed device language voices. Marathi/Hindi playback and microphone recognition require real-device testing; they are not claimed as verified by automated tests.
