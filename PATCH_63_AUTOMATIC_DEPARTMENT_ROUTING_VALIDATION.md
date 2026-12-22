# Patch 63 — Automatic Department Routing Validation

## What changed
- Category-to-department references are canonicalized to D001–D020.
- Legacy category rows now have explicit department IDs and the matching demo default assignee IDs.
- Intake routing validates the category's department against the active department–taluka mapping before selecting an officer.
- Missing or unknown taluka, unknown department, or jurisdiction mismatch blocks automatic officer assignment and places the case in human review.
- Routing validation is included in the intake response and trace metadata.
- Existing category sensitivity and human-review policy remains in force.

## Validation
- All category records resolve to a department in the department directory.
- All category departments have active mappings for the 16 sample talukas in the supplied mapping file (320 department–taluka rows).
- Unknown / unrecognized taluka is rejected for automatic assignment.
- Valid category + active jurisdiction is accepted.
- Full backend test suite: 205 passed.

## Important limitation
The department directory and 16-taluka jurisdiction table are synthetic demo configuration, not verified government jurisdiction records. The current mapping is district-wide for every department. Before real deployment, replace it with verified department service boundaries and confirm category ownership with the relevant authorities.
