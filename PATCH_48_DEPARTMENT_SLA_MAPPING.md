# Patch 48 — Department SLA Mapping

## Changes
- Added `backend/data/department_id_aliases.csv` for the retired two-digit department IDs D01–D08 and their canonical three-digit IDs.
- Normalized legacy department references while loading the category master and department SLA master.
- Expanded `department_slas.csv` to include a fallback SLA for each of the 20 canonical departments.
- Added explicit category-specific SLA rows for the 38 category records. Category-specific values take precedence over department fallback values.
- Corrected the loader so a department-wide fallback does not overwrite category-level SLA configuration.
- Added regression tests for alias normalization, coverage, positive SLA values, and category-level precedence.

## SLA data notes
Existing department-level SLA values were retained where present. For departments without an existing department-level value, a demo fallback was derived from the highest configured category SLA for that department; departments without category-level SLA data use a 5-day demo fallback. These values are configuration defaults for the prototype, not verified statutory or official government service commitments.

## Verification
- Python compilation: passed.
- Backend test suite: 167 passed.
- Department fallback coverage: 20/20 canonical departments.
- Category-level SLA overrides: 38/38 category records preserved.
- Legacy aliases: D01–D08 resolve to valid canonical department IDs.
