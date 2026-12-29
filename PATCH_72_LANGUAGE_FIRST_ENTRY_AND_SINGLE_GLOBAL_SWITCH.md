# Patch 72 — Language-first entry and single global language switch

## Requested corrections
- A first visit to this build always opens the Marathi / English / Hindi welcome selector before Citizen, Department Officer, or Supervisor options.
- The three language cards remain the first language-selection controls; the existing spoken welcome sequence and speaking-card blink are retained.
- The selected language is saved. Later reloads skip the welcome selector and continue in the saved language.
- Removed the post-login language selection dialog. Login no longer asks the user to select a language a second time.
- Kept one fixed global language switch on normal website pages; hid the duplicate language dropdown in the top navigation.
- Full-page reading and existing Citizen / Voice / Text flows were not intentionally changed.

## Root cause corrected
Patch 71's startup code treated any existing `civicresolve_language` value as proof that the new welcome flow had already been completed. Existing browsers already had this key from earlier builds, so they bypassed the welcome screen. Patch 71 also called `showPostLoginLanguage()` after login, which displayed a second language-selection dialog. Patch 72 uses a dedicated `civicresolve_language_onboarded_v1` flag and removes that post-login dialog call/markup.

## Validation performed
- `node --check frontend/app.js` — passed.
- `python -m py_compile backend/main.py` — passed.
- ZIP integrity — checked after packaging.
- Real browser speech / blinking and refresh navigation still require testing in the user's browser/device.
