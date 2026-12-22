import json
import os
import tempfile
import unittest
from recurrence_prediction import train_model, load_model, predict

ROOT=os.path.dirname(os.path.dirname(__file__))

class RecurrencePredictionModelTests(unittest.TestCase):
    def test_training_temporal_validation_and_prediction(self):
        fd,path=tempfile.mkstemp(suffix='.json'); os.close(fd)
        try:
            result=train_model(os.path.join(ROOT,'data','mock_grievance_history.csv'),path)
            self.assertGreater(result['training_snapshots'],0)
            self.assertGreater(result['validation_snapshots'],0)
            self.assertGreater(result['validation_auc'],0.5)
            self.assertGreaterEqual(result['validation_precision'],0)
            self.assertGreaterEqual(result['validation_recall'],0)
            model=load_model(path)
            score=predict(model,{'count_30d':2,'count_90d':3,'count_180d':4,'unresolved_ratio':.5,'category_rate':8})
            self.assertIsNotNone(score)
            self.assertGreaterEqual(score,0); self.assertLessEqual(score,1)
        finally:
            try: os.remove(path)
            except OSError: pass

    def test_invalid_features_return_none(self):
        self.assertIsNone(predict(None,{}))

if __name__=='__main__': unittest.main()
