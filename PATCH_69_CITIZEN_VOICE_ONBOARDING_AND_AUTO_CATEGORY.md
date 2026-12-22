# Patch 69 — Citizen Voice Onboarding, Form Entry and Category Auto-Selection

## Requested behaviour
- On the “Choose how you want to continue” screen, read only the two citizen account actions: “Create new Citizen account” and “Already registered? Login with OTP”.
- Read in the selected website language (Marathi, Hindi or English) and blink/highlight the exact action currently being read.
- When either citizen account form opens, provide “Through Voice” and “Through Text” input modes in the selected language. Voice mode reads each field prompt and captures the citizen's spoken response into that field; text mode leaves normal typing available.
- In the citizen grievance page, preserve the existing voice interview and text form. After either mode opens the form, read and blink “Submit grievance” in the selected language.
- Use the AI intake result's category ID to select the matching approved category/subcategory in the citizen form. The backend still validates the ID against the category master and runs the existing policy/routing pipeline.

## Implementation
- `frontend/app.js`: scoped citizen onboarding speech, action highlight, voice/text controls for registration and OTP-login fields, selected-language labels, submit-button announcement, and category-master matching using the AI draft's `category_id`.
- `frontend/styles.css`: blinking/highlight state for the active spoken action and compact citizen auth input-mode controls.

## Safety and behaviour notes
- Voice input uses the browser Web Speech API and requires microphone permission; typing remains available.
- Speech output uses the browser Web Speech API and depends on installed language voices. Marathi may use the existing Hindi fallback if a native Marathi voice is unavailable.
- Category selection is only applied when the AI category ID exactly matches an entry from `/api/categories`; otherwise the existing backend AI classification remains authoritative.
- No backend workflow, account authentication, OTP, demo account, or existing grievance routing logic was replaced.

## Validation
- Backend regression suite: 218 passed.
- `node --check` passed for `frontend/app.js` and `frontend/audio-reader.js`.
- Final ZIP integrity check passed.
- Actual browser/device microphone and speech playback were not physically tested in this environment.
