# Patch 62 — Escalation Alert Dashboard

## Added
- Department-level advisory alerts are generated from live department workload and 30-day forecast data.
- Critical alerts identify pending cases past configured due dates.
- High/medium alerts identify forecast capacity bottlenecks, escalated cases and larger human-review backlogs.
- Each alert includes department, severity, alert type, affected case count, explanation and suggested next action.
- Alerts are displayed in the officer portal dashboard and inherit existing role scoping: supervisors see all departments; officers see only their own department.

## Safety and limitations
- Alerts do not automatically change grievance status, close/reject cases or reassign officers.
- Forecast-driven alerts rely on the existing experimental model trained on synthetic demo history. Treat capacity forecasts as planning signals, not calibrated real-world predictions.
- An overdue alert is based on the configured `due_at` value for an unresolved case.
