import os
from department_forecasting import train_model, load_model, forecast

ROOT=os.path.dirname(os.path.dirname(__file__))
HISTORY=os.path.join(ROOT,"data","mock_grievance_history.csv")
MODEL=os.path.join(ROOT,"data","department_forecast_model.json")

def test_bundled_department_model_has_temporal_validation_metrics():
    model=load_model(MODEL)
    assert model is not None
    assert model["training_snapshots"] > 0
    assert model["validation_snapshots"] > 0
    assert model["arrival_mae"] >= 0
    assert model["arrival_rmse"] >= model["arrival_mae"]
    assert model["delay_mae_days"] is not None
    assert model["delay_validation_snapshots"] > 0

def test_forecast_returns_workload_capacity_and_delay_fields():
    model=load_model(MODEL)
    result=forecast(model,HISTORY,[{"department_id":"D002","department":"Water Supply Department","open_tickets":8,"available_capacity":12}])
    assert len(result)==1
    item=result[0]
    assert item["forecast_horizon_days"]==30
    assert item["predicted_new_cases"]>=0
    assert item["projected_workload"]>=item["current_open_cases"]
    assert item["bottleneck_risk"] in {"LOW","MEDIUM","HIGH"}
    assert item["predicted_resolution_days"] is None or item["predicted_resolution_days"]>=0

def test_zero_capacity_is_high_risk_when_work_is_projected():
    model=load_model(MODEL)
    result=forecast(model,HISTORY,[{"department_id":"D002","department":"Water Supply Department","open_tickets":3,"available_capacity":0}])
    assert result[0]["bottleneck_risk"]=="HIGH"

def test_model_retraining_produces_valid_artifact(tmp_path):
    out=tmp_path/"forecast.json"
    model=train_model(HISTORY,str(out))
    assert out.exists()
    assert model["version"]=="civicresolve-department-forecast-ridge-v1"
    assert model["arrival_mae"]>=0

def test_missing_model_returns_no_forecasts():
    assert forecast(None,HISTORY,[{"department_id":"D002","department":"Water","open_tickets":1,"available_capacity":2}])==[]
