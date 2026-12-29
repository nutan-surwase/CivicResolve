"""Train the recurrence-risk model from the bundled historical grievance CSV."""
import os
from recurrence_prediction import train_model
ROOT=os.path.dirname(__file__)
result=train_model(os.path.join(ROOT,"data","mock_grievance_history.csv"),os.path.join(ROOT,"data","recurrence_prediction_model.json"))
print("Recurrence model trained:",result)
