# Patch 47 — Department Jurisdiction Mapping

## What changed
- Added `backend/data/department_taluka_mapping.csv`, a normalized department-to-taluka mapping table.
- Converted the existing textual district-wide jurisdiction descriptions into 320 explicit active relationships (20 departments × 16 sample Nanded talukas).
- Backend loads the structured mappings and uses them when resolving a department for a known taluka. Unknown talukas no longer silently match a department jurisdiction.
- Added tests for coverage, uniqueness, loading, lookup, and unknown taluka behavior.

## Data interpretation
The mapping preserves the existing directory's stated `District-wide / All 16 sample talukas` coverage. These are prototype/demo mappings, not independently verified government administrative assignments. Update the CSV with verified jurisdiction data before production.
