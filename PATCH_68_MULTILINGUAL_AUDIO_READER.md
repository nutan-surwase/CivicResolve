# Patch 68 — Multilingual Audio Reader Integration

## Purpose
Adds a MediKiosk-inspired browser text-to-speech experience to CivicResolve without changing grievance APIs, authentication, routing, AI analysis, or dashboard data workflows.

## Included behaviour
- Automatically reads the visible active dashboard view once per browser session, for both citizen and officer/supervisor workspaces.
- Uses the selected CivicResolve language: English (`en-IN`), Hindi (`hi-IN`) or Marathi (`mr-IN`).
- Uses an installed matching browser/device speech voice. Marathi may fall back to a Hindi voice when a Marathi voice is unavailable.
- Adds persistent controls for Auto Read On/Off, Play/Replay, Pause/Resume, Stop and Mute/Unmute.
- Prevents repeated automatic playback of the same role/view/language in one session.
- Cancels the previous speech run before starting a new screen read, preventing queued dashboard reads from overlapping.
- Reads only the active view, not hidden dashboard sections or form controls.
- Stores the Auto Read and Mute preferences in local storage. Per-screen automatic-read completion is stored in session storage.

## Files changed
- `frontend/index.html` — loads `audio-reader.js` after existing application scripts.
- `frontend/audio-reader.js` — new scoped speech controller.
- `frontend/styles.css` — responsive fixed audio control bar.

## Browser requirements and limitations
- Uses the browser Web Speech API; no external audio API key is needed.
- Speech availability and pronunciation depend on browser and installed operating-system voices. In particular, a native Marathi voice may not be installed on every Windows/browser setup.
- The Mute control sets the active utterance volume and applies to subsequent utterances. Some browser speech engines may not apply a volume change immediately to speech already in progress; Stop and Replay after changing mute if the current browser does not update it.
- This feature reads the translated visible text. If CivicResolve's existing translation service or browser translation is unavailable, the visible text may remain in English.
- Automated playback may be blocked until the user interacts with the page, depending on browser autoplay policy. The Play/Replay control provides a user-initiated fallback.
- This patch does not provide recorded human audio or server-side speech generation.

## Validation
- Source archive integrity checked before modification.
- JavaScript syntax checks and package integrity checks are recorded in the accompanying validation report.
