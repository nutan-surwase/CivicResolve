# Patch 53 — Voice Complaint Processing

## Changes
- Improved browser SpeechRecognition integration for the complaint text input.
- Supports locale selection for Marathi (`mr-IN`), Hindi (`hi-IN`) and English (`en-IN`).
- Displays interim transcription while the user speaks and appends finalized speech for review.
- Adds clearer microphone permission, missing microphone, no-speech, network and unsupported-browser messages.
- Checks secure-context requirements and provides a typed-input fallback.
- Improves the guided voice interview with interim transcription, final-result handling, locale-specific recognition, and clearer errors.
- Keeps citizen review and explicit submission confirmation; speech is not submitted automatically.

## Verification and limitations
- Backend tests: 176 passed.
- JavaScript syntax check passed.
- Live microphone transcription depends on the user's browser, operating system, microphone permission, network, and speech-service language availability. This code change cannot certify live Marathi/Hindi/English recognition on every device. Test each language on the actual demo device over HTTPS (or localhost).
- Uses the browser's speech recognition service; it does not add a self-hosted ASR model or guarantee offline transcription.
