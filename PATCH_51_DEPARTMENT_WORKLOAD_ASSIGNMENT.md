# Patch 51 — Department workload assignment

## Changes
- Kept automatic assignment based on officer availability and pending open-case workload.
- The router selects an `AVAILABLE` officer in the grievance's department with remaining capacity, minimizing `pending_cases / max_open_cases`.
- Resolved and closed grievances do not count toward pending workload.
- If no eligible officer is available or all eligible officers are at capacity, the grievance remains with the department's configured default queue assignee.
- Fixed the integration gap between supervisor-managed officers and the automatic assignment roster. Creating or updating an officer now synchronizes department, display name, availability, and case capacity into `officer_roster`, which the intake router reads.
- Added a regression assertion confirming supervisor availability/capacity changes are reflected in the assignment roster.

## Demo / production note
The included officer roster and accounts are synthetic demo records. Replace them with verified officer records and operational access controls before production. Queue fallback is not a notification or escalation delivery by itself.

## Verification
- Python compilation passed.
- Backend tests: 173 passed.
