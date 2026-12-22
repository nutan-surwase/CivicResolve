# Patch 49 — Contact-channel mapping

## Changes
- Expanded `backend/data/contact_channels.csv` to cover all 20 canonical departments (D001–D020).
- Documented all eight retired department references (D01–D08) in the contact-channel master and mapped them to canonical departments through `department_id_aliases.csv`.
- Updated the `Store.load()` contact-channel loader to normalize legacy IDs before joining records to the canonical department directory.
- Added demo channel classifications and mock endpoints. No real email, WhatsApp, webhook, or government integration is activated.
- Added automated coverage for full department coverage, all eight aliases, and loader behavior.

## Verification
- Python compilation: passed.
- Backend test suite: 170 passed.
- Contact-channel records: 20, unique canonical department IDs.
- Legacy aliases documented: D01–D08 (8/8).
- All webhook URLs use the reserved `example.invalid` domain and are placeholders.
