from pathlib import Path
from sla_prediction import load_model, predict, train_model

ROOT = Path(__file__).resolve().parents[1]


def test_bundled_sla_model_is_trained_and_has_temporal_validation_metrics():
    model = load_model(ROOT / "data" / "sla_prediction_model.json")
    assert model is not None
    assert model["training_cases"] >= 60
    assert model["validation_cases"] >= 10
    assert 0 <= model["validation_accuracy"] <= 1
    assert 0 <= model["validation_auc"] <= 1
    assert 0 <= model["validation_brier"] <= 1
    assert model["split"].startswith("chronological 80/20")
    assert model["data_origin"] == "SYNTHETIC_DEMO"


def test_model_returns_bounded_probability_for_case_features():
    model = load_model(ROOT / "data" / "sla_prediction_model.json")
    score = predict(model, {"category_id":"C021", "department_id":"D012", "taluka":"Bhokar",
                            "priority":"MEDIUM", "sla_days":5, "elapsed_ratio":0.5})
    assert score is not None
    assert 0 <= score <= 1


def test_retraining_uses_only_resolved_rows_and_writes_a_valid_artifact(tmp_path):
    output = tmp_path / "model.json"
    model = train_model(ROOT / "data" / "mock_grievance_history.csv", output)
    assert output.exists()
    assert model["training_cases"] + model["validation_cases"] == 496
    assert load_model(output) is not None
