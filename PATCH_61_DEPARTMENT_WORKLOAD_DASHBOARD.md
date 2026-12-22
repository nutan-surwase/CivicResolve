# Patch 61 — Department Workload Dashboard

- Added live department-wise workload summaries to the officer portal.
- Shows total, pending, overdue, resolved, closed, human-review, in-progress and escalated counts.
- Overdue is calculated from the configured `due_at` timestamp for cases that are not Resolved or Closed.
- Includes departments with zero current tickets so supervisors can compare the full department directory.
- Supervisor sessions can see all departments; officer sessions receive only their assigned department's workload.
- Counts are calculated from the central grievance register, not the synthetic historical training dataset.
- Added regression coverage for pending, overdue, resolved and officer department scoping.
