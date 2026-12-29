"""Retrain the demo SLA model: python train_sla_model.py"""
import os
from sla_prediction import train_model

ROOT = os.path.dirname(__file__)
artifact = train_model(
    os.path.join(ROOT, "data", "mock_grievance_history.csv"),
    os.path.join(ROOT, "data", "sla_prediction_model.json"),
)
print("SLA model trained and temporally validated")
for key in ("training_cases", "validation_cases", "validation_accuracy", "validation_auc", "validation_brier"):
    print(f"{key}: {artifact[key]}")
print(artifact["warning"])
