# Patch 71 — Global Language Switcher and Refresh Persistence

## Changes
- Kept the initial Marathi / English / Hindi language selection screen for first-time visitors.
- Added a compact fixed language selector that remains visible on the welcome, authentication, and application screens.
- Changing language updates the current screen without navigating away, persists the choice in local storage, and synchronizes the existing in-app language selector and form/agent language preferences.
- Changed in-app navigation URLs to hash routes so direct browser refresh works with the project's static Python HTTP server.
- Restores the citizen submission/dashboard or officer view from the current hash route after session restoration instead of always returning to the default dashboard.
- Avoids replaying the citizen entry announcement on a refresh when an authenticated session is being restored.
- Text-mode submit announcement now waits until the required form fields are valid; voice mode continues to announce the submit action after the interview is complete.

## Scope and preservation
- No backend endpoints, database schema, category detection, department routing, authentication rules, or existing page content were intentionally changed.
- The existing Read Website button and manual full-page reader remain in place.

## Validation
- `node --check frontend/app.js` passed.
- `python -m compileall -q backend` passed.
- Full browser/device testing of speech playback and microphone permissions is still required; those depend on browser and installed system voices.
