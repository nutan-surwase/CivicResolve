"""Trainable, auditable SLA-overrun classifier using only resolved historical cases.

The bundled model is trained from synthetic demo history. It is a prototype model,
not a calibrated production probability model. Retrain with representative verified data.
"""
from __future__ import annotations
import csv, json, math, os
from datetime import datetime
import numpy as np

MODEL_VERSION = "civicresolve-sla-logistic-v1"
PRIORITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL", "UNKNOWN"]

def _date(s):
    try: return datetime.fromisoformat(str(s).replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception: return None

def _rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f: return list(csv.DictReader(f))

def _features(row, categories, departments, talukas):
    cat = str(row.get("category_id", row.get("cat", "UNKNOWN")) or "UNKNOWN")
    dep = str(row.get("department_id", row.get("department", "UNKNOWN")) or "UNKNOWN")
    tal = str(row.get("broad_location_taluka", row.get("taluka", "UNKNOWN")) or "UNKNOWN")
    priority = str(row.get("priority", "UNKNOWN") or "UNKNOWN").upper()
    try: sla = max(.25, float(row.get("sla_days", row.get("sla", 5)) or 5))
    except (TypeError, ValueError): sla = 5.0
    elapsed_ratio = max(0.0, min(2.0, float(row.get("elapsed_ratio", 0.0) or 0.0)))
    # Continuous features are bounded; categorical features are one-hot encoded.
    x = [math.log1p(sla) / math.log(366), elapsed_ratio / 2.0]
    x += [1.0 if priority == p else 0.0 for p in PRIORITIES]
    x += [1.0 if cat == v else 0.0 for v in categories]
    x += [1.0 if dep == v else 0.0 for v in departments]
    x += [1.0 if tal == v else 0.0 for v in talukas]
    return x

def _sigmoid(z): return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))

def train_model(csv_path, output_path):
    raw = _rows(csv_path)
    valid = []
    for r in raw:
        submitted, resolved = _date(r.get("submission_date")), _date(r.get("resolution_date"))
        try: sla = float(r.get("sla_days", ""));
        except (TypeError, ValueError): continue
        if not submitted or not resolved or resolved < submitted or not math.isfinite(sla) or sla <= 0: continue
        days = (resolved-submitted).total_seconds()/86400
        if not math.isfinite(days) or days < 0: continue
        r = dict(r); r["_days"] = days; r["_submitted"] = submitted
        valid.append(r)
    valid.sort(key=lambda r: r["_submitted"])
    if len(valid) < 60: raise ValueError("At least 60 valid resolved historical cases are required")
    split = max(1, min(len(valid)-1, int(len(valid)*.8)))
    train, test = valid[:split], valid[split:]
    categories = sorted({str(r.get("category_id") or "UNKNOWN") for r in valid})
    departments = sorted({str(r.get("department_id") or "UNKNOWN") for r in valid})
    talukas = sorted({str(r.get("broad_location_taluka") or "UNKNOWN") for r in valid})
    def expand(cases):
        xx=[]; yy=[]
        for r in cases:
            label = 1.0 if r["_days"] > float(r["sla_days"]) else 0.0
            base = dict(r, elapsed_ratio=0)
            # Snapshot-style training examples model risk at different points in the SLA.
            for ratio in (0.0, .25, .5, .75, .9):
                base["elapsed_ratio"] = ratio
                xx.append([1.0] + _features(base, categories, departments, talukas)); yy.append(label)
        return np.asarray(xx, dtype=float), np.asarray(yy, dtype=float)
    X, y = expand(train); Xt, yt = expand(test)
    if len(set(y.tolist())) < 2 or len(set(yt.tolist())) < 2:
        raise ValueError("Training and temporal validation sets must each contain both SLA outcome classes")
    # Standardized gradient-descent logistic regression with L2 regularization.
    mu = X[:,1:].mean(axis=0); sd = X[:,1:].std(axis=0); sd[sd < 1e-8] = 1.0
    Xs = np.column_stack([np.ones(len(X)), (X[:,1:]-mu)/sd])
    Xts = np.column_stack([np.ones(len(Xt)), (Xt[:,1:]-mu)/sd])
    w = np.zeros(Xs.shape[1]); lr=.12; reg=.015
    for _ in range(2200):
        p = _sigmoid(Xs @ w)
        grad = (Xs.T @ (p-y))/len(y) + reg*np.r_[0.0, w[1:]]
        w -= lr*grad
    probs = _sigmoid(Xts @ w)
    pred = (probs >= .5).astype(int)
    accuracy = float((pred == yt).mean())
    brier = float(np.mean((probs-yt)**2))
    # Rank-based AUC, computed without optional ML packages.
    pos = probs[yt == 1]; neg = probs[yt == 0]
    auc = float(np.mean([(a>b)+.5*(a==b) for a in pos for b in neg]))
    artifact = {"version":MODEL_VERSION,"feature_mean":mu.tolist(),"feature_scale":sd.tolist(),"weights":w.tolist(),
        "categories":categories,"departments":departments,"talukas":talukas,"priority_levels":PRIORITIES,
        "training_cases":len(train),"validation_cases":len(test),"training_snapshots":len(y),"validation_snapshots":len(yt),
        "validation_accuracy":accuracy,"validation_auc":auc,"validation_brier":brier,
        "split":"chronological 80/20 by submission date","data_origin":"SYNTHETIC_DEMO",
        "warning":"Prototype validation on synthetic demo data; not production-calibrated."}
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path,"w",encoding="utf-8") as f: json.dump(artifact,f,indent=2)
    return artifact

def load_model(path):
    try:
        with open(path,encoding="utf-8") as f: model=json.load(f)
        if model.get("version") != MODEL_VERSION: return None
        return model
    except (OSError, ValueError, TypeError): return None

def predict(model, row):
    if not model: return None
    x=np.asarray(_features(row,model["categories"],model["departments"],model["talukas"]),dtype=float)
    mu=np.asarray(model["feature_mean"]); sd=np.asarray(model["feature_scale"]); w=np.asarray(model["weights"])
    if len(x)+1 != len(w): return None
    z=np.r_[1.0,(x-mu)/sd] @ w
    return float(_sigmoid(z))
