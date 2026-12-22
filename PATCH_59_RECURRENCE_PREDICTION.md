# Patch 59 – Recurrence Prediction

## Changes
- Added an interpretable NumPy logistic-regression recurrence model in `backend/recurrence_prediction.py`.
- Added `backend/train_recurrence_model.py` and bundled `backend/data/recurrence_prediction_model.json`.
- Training examples are monthly category/taluka/locality snapshots with 30/90/180-day local counts, unresolved-case ratio and category activity. Target: at least one new complaint in the same category/taluka/locality in the following 90 days.
- Uses chronological 80/20 validation. Decision threshold is selected on the training split only; validation metrics are reported separately.
- Recurrence scan now includes an experimental model score and model version in alerts/results while retaining the transparent rule-based minimum-related-case gate.
- Predictions only prioritize supervisor review. They never auto-close, reject, merge or penalize grievances.

## Validation
- Training snapshots: 12,563
- Temporal validation snapshots: 3,141
- Validation accuracy: 28.84%
- Validation precision: 11.76%
- Validation recall: 91.02%
- Validation F1: 20.83%
- Validation ROC-AUC: 0.563
- Validation Brier score: 0.0917
- Validation positive rate: 10.28%
- Decision threshold: 0.09 (selected using training data only)

## Limitations
The bundled historical dataset is synthetic demo data. The validation results show weak ranking performance and low precision; accuracy is especially misleading because recurrence is relatively uncommon. Treat scores as experimental triage signals, not reliable probabilities or proof of a common root cause. Retrain and recalibrate with representative, verified historical cases before operational use. Location matching remains text-based; no GPS/geocoding is claimed.

## Retraining
From the backend folder run:

```powershell
python train_recurrence_model.py
```

## Tests
`python -m py_compile *.py` and `PYTHONPATH=. pytest -q tests` passed (194 tests).
