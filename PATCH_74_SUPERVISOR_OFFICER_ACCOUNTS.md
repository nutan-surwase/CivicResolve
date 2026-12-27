# Patch 74 — Supervisor-created Officer Accounts

## Scope

This patch updates only Supervisor → Officer & Supervisor Operations → Officer Management and the supporting backend authentication/data flow.

## Supervisor workflow

1. Enter the officer's name.
2. Select a department.
3. Enter maximum open cases.
4. Select a taluka loaded from that department's active taluka mapping.
5. Submit. The backend generates a department-scoped unique ID such as `D002-OFF-001` and uses that same value as the initial password.
6. The initial credentials are shown once in the success message. The supervisor must share them securely with the officer.

## Backend and security

- Adds department ID, taluka ID/name, and password hash columns to `managed_officers` using non-destructive SQLite migrations.
- Passwords are stored as PBKDF2-HMAC-SHA256 hashes with per-account random salts; plaintext passwords are never persisted.
- Officer login first checks supervisor-created accounts, then retains the existing configured demo-account login path.
- Officer sessions carry their allocated department and taluka. Dashboard, grievance detail, trace and status-update access checks enforce the department and the allocated taluka using the grievance location text.
- New officer records are synchronized into the existing workload assignment roster.

## Files changed

- `backend/main.py`
- `backend/tests/conftest.py`
- `backend/tests/test_officer_management.py`
- `frontend/index.html`
- `frontend/app.js`
- `PATCH_74_SUPERVISOR_OFFICER_ACCOUNTS.md`
- `README.md`

## Validation

- Backend Python syntax check: passed.
- Frontend JavaScript syntax check (`node --check frontend/app.js`): passed.
- Full backend pytest suite: **221 passed**.

## Important limitation

Taluka case scoping currently uses a case-insensitive match of the allocated taluka name within the grievance's existing free-text `location` field. A future structured taluka field on grievance intake would provide more reliable jurisdiction enforcement. The initial password intentionally equals the generated Officer ID as requested; supervisors should share it privately. A self-service password-change workflow is not part of this patch and should be added before production use.

## Deployment

Not deployed. No GitHub push or Render deployment was performed for Patch 74.
