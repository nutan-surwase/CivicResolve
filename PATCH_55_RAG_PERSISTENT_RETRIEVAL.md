# Patch 55 — RAG-based Case Retrieval

## Changes
- Kept the SQLite-backed persistent vector index and corpus/model separation from Patch 54.
- Expanded the historical corpus fingerprint to include category, location, resolution, and duration metadata as well as case ID and description. Metadata edits now invalidate the old index and trigger a rebuild.
- Retrieval results now expose basic historical-record validity and resolution status for auditability.
- Auto-resolution precedent selection now requires a valid historical record, a non-empty resolution, matching category, and similarity of at least 0.60. Unresolved or invalid historical records can still provide context but cannot be used as a resolution precedent.
- Added regression tests for metadata-sensitive corpus versioning and exclusion of invalid/unresolved precedents.

## Limitations
Similarity thresholds are configurable and should be calibrated against a labelled, representative dataset before production use. The bundled historical grievance dataset is demo data; relevance checks do not establish that its records are official or factually verified.
