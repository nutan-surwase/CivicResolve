# Patch 60 — Department Bottleneck Prediction

## What changed
- Added a trained ridge-regression forecasting module for department-level incoming grievance volume over the next 30 days.
- Added a separate trained regression model for expected resolution duration, using recent department inflow and historical resolution performance.
- Features include 30/90/180-day department inflow, mean historical resolution duration and resolved-case share.
- Added chronological 80/20 snapshot validation and a bundled model artifact at `backend/data/department_forecast_model.json`.
- Integrated `department_forecasts` into the officer portal response. It combines predicted arrivals with current open tickets and the remaining capacity of available officers to produce LOW/MEDIUM/HIGH bottleneck risk.
- Officer sessions only receive their own department forecast; supervisors receive the department-wide view.
- Added retraining command: `python train_department_forecast.py` from the backend directory.

## Validation
- 418 training snapshots; 114 chronological validation snapshots.
- Incoming-case forecast MAE: 0.973 cases; RMSE: 1.220 cases.
- Resolution-duration forecast: 212 training snapshots; 54 validation snapshots.
- Resolution-duration MAE: 3.145 days; RMSE: 3.764 days.
- Backend regression suite: 199 passed; Python compilation passed.

## Limitations
The bundled 800-row historical dataset is synthetic demo data. Metrics are only a software/demo validation, not evidence of real-world forecast reliability. Current live backlog and available capacity are read from the demo application's operational database; future arrivals and historical resolution-duration estimates are learned from the synthetic CSV. Bottleneck risk thresholds are planning indicators and should be recalibrated using verified real operational data before deployment.
