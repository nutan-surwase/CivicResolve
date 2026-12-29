"""Train the department workload and delay forecast model."""
import os
from department_forecasting import train_model
ROOT=os.path.dirname(__file__)
result=train_model(os.path.join(ROOT,"data","mock_grievance_history.csv"),os.path.join(ROOT,"data","department_forecast_model.json"))
print("Department forecast model trained:")
for key in ("training_snapshots","validation_snapshots","arrival_mae","arrival_rmse","delay_training_snapshots","delay_validation_snapshots","delay_mae_days","delay_rmse_days"):
    print(f"{key}: {result.get(key)}")
