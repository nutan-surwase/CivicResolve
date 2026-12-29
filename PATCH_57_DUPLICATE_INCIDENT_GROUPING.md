# Patch 57 – Duplicate Incident Grouping Across Locations and Reporting Periods

## Changes
- Expanded the default duplicate-candidate lookback from 7 to 30 days.
- Added `DUPLICATE_LOOKBACK_DAYS` (clamped to 1–365 days; default 30).
- Allows semantically similar, same-category reports from different localities in the same taluka to be grouped when coordinates are unavailable.
- Keeps the geographic-distance veto when both reports have valid coordinates; reports beyond `DUPLICATE_GEO_RADIUS_KM` are not grouped.
- Keeps different-taluka reports separate when the only evidence is semantic similarity and locality text does not match.
- Updates duplicate-detector trace metadata to record the configured reporting window.
- Preserves each grievance's individual ticket/reference; grouping does not merge or delete reports.

## Validation
Regression coverage includes same-taluka/different-locality grouping, reports across a 20-day reporting gap, rejection outside the 30-day window, rejection across different talukas without locality evidence, and the existing coordinate-distance rejection tests.

Backend test command:
```bash
PYTHONPATH=. pytest -q tests
```
Result: 189 passed.

## Configuration
```env
DUPLICATE_LOOKBACK_DAYS=30
DUPLICATE_GEO_RADIUS_KM=2.0
```

## Prototype limitation
When coordinates are missing, same-taluka matching is a coarse geographic signal. It can group multiple reports about a widespread incident, but human review is still appropriate before treating a group as one confirmed incident. The matching logic does not independently verify that the underlying real-world event is identical.
