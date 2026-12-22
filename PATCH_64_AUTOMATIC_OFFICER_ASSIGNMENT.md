# Patch 64 — Automatic Officer Assignment

## What changed
- Keeps workload-aware assignment: choose an AVAILABLE officer in the correct department with the lowest pending-cases / capacity ratio. Resolved and closed grievances do not count toward active workload.
- Adds officer verification metadata to the managed roster and assignment roster.
- Demo officers remain eligible for demonstration. Non-demo officer records are created as `PENDING` and are excluded from automatic assignment until a supervisor marks them `VERIFIED`.
- A verification reference is required both when creating a non-demo record and when changing its status to `VERIFIED`.
- Department queue fallback remains in place when no eligible officer has capacity.
- Existing databases are migrated by adding the verification columns with safe demo defaults.

## Supervisor workflow
1. Add an officer through `POST /api/supervisor/officers` with `is_demo: false`, the correct canonical department, and a verification reference from the organisation's own staff register. The record is created as `PENDING`.
2. Confirm the officer's identity and department outside the application using the organisation's authorised process.
3. Mark the record verified with `PATCH /api/supervisor/officers/{officer_id}` and `{"verification_status":"VERIFIED"}`. The existing reference is retained.
4. Set availability and maximum open-case capacity. The officer then becomes eligible for workload-aware assignment.

Example create body (replace all sample values with authorised records):
```json
{
  "officer_id": "ORG-STAFF-ID",
  "department": "Water Supply Department",
  "display_name": "Name from verified staff register",
  "max_open_cases": 20,
  "is_demo": false,
  "verification_reference": "Internal HR/staff-register reference"
}
```

## Important data limitation
No real government employee names, staff IDs, or contact details were fabricated or bundled. The existing 60 roster entries remain explicitly synthetic demo accounts. Real assignees can only be populated after the relevant department supplies an authorised staff roster and verifies each record. A reference entered by a supervisor is an audit reference, not independent identity proof.

## Safety and routing
Assignment is restricted to the complaint's mapped department. Only available officers with remaining capacity are considered. Sensitive complaints retain the existing human-review safeguards. If no eligible officer is available, the complaint remains with the department queue rather than being assigned to an unverified person.

## Validation
- 208 backend tests passed.
- Python compilation passed.
- Existing workload selection, capacity fallback, and department constraints remain covered.
- Added tests confirm unverified non-demo officers are excluded and verified non-demo officers can receive work.
