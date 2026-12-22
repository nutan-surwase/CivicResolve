"""Interpretable recurrence-risk model trained on historical complaint timelines.

The bundled training data is synthetic demo data. Scores are prioritization signals,
not proof of a common cause or calibrated public-service probabilities.
"""
from __future__ import annotations
import csv, json, math, os
from collections import defaultdict
from datetime import date, datetime, timedelta
import numpy as np

VERSION = "civicresolve-recurrence-logistic-v1"
FEATURES = ("count_30d", "count_90d", "count_180d", "unresolved_ratio", "category_rate")

def _date(value):
    try: return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError): return None

def _sigmoid(z): return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))

def _feature_vector(rows, category, taluka, locality, at):
    matches=[]; cat_rows=[]
    for r in rows:
        d=r["_date"]
        if d is None or d >= at: continue
        if r.get("category_id")==category: cat_rows.append(r)
        if (r.get("category_id"),r.get("broad_location_taluka"),r.get("broad_location_locality"))==(category,taluka,locality): matches.append(r)
    def count(days): return sum(at-timedelta(days=days) <= r["_date"] < at for r in matches)
    prior=count(180)
    unresolved=sum(str(r.get("status","")).lower() not in ("resolved","closed") for r in matches if at-timedelta(days=180)<=r["_date"]<at)
    cat_recent=sum(at-timedelta(days=180)<=r["_date"]<at for r in cat_rows)
    return [math.log1p(count(30)), math.log1p(count(90)), math.log1p(prior), unresolved/max(1,prior), math.log1p(cat_recent)]

def train_model(csv_path, output_path):
    with open(csv_path, newline="", encoding="utf-8-sig") as f: raw=list(csv.DictReader(f))
    rows=[]
    for r in raw:
        d=_date(r.get("submission_date"))
        if d: rows.append(dict(r,_date=d))
    rows.sort(key=lambda x:x["_date"])
    if len(rows)<100: raise ValueError("At least 100 dated historical complaints are required")
    keys=sorted({(r.get("category_id",""),r.get("broad_location_taluka",""),r.get("broad_location_locality","")) for r in rows})
    first=rows[0]["_date"]+timedelta(days=180); last=rows[-1]["_date"]-timedelta(days=90)
    snapshots=[]; cursor=first
    while cursor<=last:
        future_end=cursor+timedelta(days=90)
        future=defaultdict(int)
        for r in rows:
            if cursor<=r["_date"]<future_end:
                future[(r.get("category_id",""),r.get("broad_location_taluka",""),r.get("broad_location_locality",""))]+=1
        for key in keys:
            x=_feature_vector(rows,*key,cursor)
            y=1 if future.get(key,0)>=1 else 0
            snapshots.append((cursor,x,y))
        cursor+=timedelta(days=30)
    snapshots.sort(key=lambda z:z[0])
    split=max(1,min(len(snapshots)-1,int(len(snapshots)*.8)))
    train,test=snapshots[:split],snapshots[split:]
    X=np.asarray([s[1] for s in train]); y=np.asarray([s[2] for s in train],dtype=float)
    Xt=np.asarray([s[1] for s in test]); yt=np.asarray([s[2] for s in test],dtype=float)
    if len(set(y.tolist()))<2 or len(set(yt.tolist()))<2: raise ValueError("Temporal train and validation windows must each contain positive and negative recurrence examples")
    mu=X.mean(axis=0); sd=X.std(axis=0); sd[sd<1e-8]=1
    Xs=np.column_stack([np.ones(len(X)),(X-mu)/sd]); Xts=np.column_stack([np.ones(len(Xt)),(Xt-mu)/sd])
    w=np.zeros(Xs.shape[1]);
    for _ in range(2500):
        p=_sigmoid(Xs@w); grad=(Xs.T@(p-y))/len(y)+.02*np.r_[0,w[1:]]; w-=.08*grad
    train_probs=_sigmoid(Xs@w)
    thresholds=[i/100 for i in range(1,51)]
    def _f1_at(pv, labels, threshold):
        pp=pv>=threshold; tt=labels==1
        a=int((pp&tt).sum()); b=int((pp&(~tt)).sum()); c=int(((~pp)&tt).sum())
        pr=a/max(1,a+b); rc=a/max(1,a+c)
        return 2*pr*rc/max(1e-12,pr+rc)
    threshold=max(thresholds,key=lambda t:_f1_at(train_probs,y,t))
    probs=_sigmoid(Xts@w); pred=(probs>=threshold).astype(int)
    tp=int(((pred==1)&(yt==1)).sum()); fp=int(((pred==1)&(yt==0)).sum()); fn=int(((pred==0)&(yt==1)).sum())
    precision=tp/max(1,tp+fp); recall=tp/max(1,tp+fn); f1=2*precision*recall/max(1e-12,precision+recall)
    pos=probs[yt==1]; neg=probs[yt==0]
    auc=float(np.mean([(a>b)+.5*(a==b) for a in pos for b in neg]))
    artifact={"version":VERSION,"features":list(FEATURES),"feature_mean":mu.tolist(),"feature_scale":sd.tolist(),"weights":w.tolist(),
      "training_snapshots":len(train),"validation_snapshots":len(test),"validation_positive_rate":float(yt.mean()),
      "decision_threshold":float(threshold),"validation_accuracy":float((pred==yt).mean()),"validation_precision":float(precision),"validation_recall":float(recall),
      "validation_f1":float(f1),"validation_auc":auc,"validation_brier":float(np.mean((probs-yt)**2)),
      "split":"chronological 80/20 by monthly snapshot date","label":"at least one new report in same category/taluka/locality during next 90 days",
      "data_origin":"SYNTHETIC_DEMO","warning":"Experimental recurrence prioritization model; synthetic-data validation is not production evidence."}
    os.makedirs(os.path.dirname(output_path),exist_ok=True)
    with open(output_path,"w",encoding="utf-8") as f: json.dump(artifact,f,indent=2)
    return artifact

def load_model(path):
    try:
        with open(path,encoding="utf-8") as f: m=json.load(f)
        return m if m.get("version")==VERSION else None
    except (OSError,ValueError,TypeError): return None

def predict(model, features):
    if not model: return None
    try:
        x=np.asarray([features[k] for k in FEATURES],dtype=float)
        mu=np.asarray(model["feature_mean"]); sd=np.asarray(model["feature_scale"]); w=np.asarray(model["weights"])
        if len(x)!=len(mu) or len(w)!=len(x)+1 or not np.all(np.isfinite(x)): return None
        return float(_sigmoid(np.r_[1,(x-mu)/sd]@w))
    except (KeyError,TypeError,ValueError): return None
