# Patch 50 — Category-to-Department Mapping

## Changes
- Audited all 38 rows in `backend/data/grievance_category_master.csv`.
- Confirmed the category master contains no legacy `D01` or `D04` references; its existing records use canonical IDs.
- Verified legacy aliases against `department_id_aliases.csv`: `D01 → D002` (Water Supply) and `D04 → D001` (Public Works), matching the existing alias registry.
- Added regression tests that prevent legacy IDs from reappearing in the category master and verify all non-empty category department references resolve to the department directory.

## Important
No category assignment was guessed or changed: the source category master was already canonical. The alias registry remains the authoritative compatibility mapping for old IDs. The six legacy compatibility rows with blank department IDs are retained as legacy fallback categories and are not silently assigned.
