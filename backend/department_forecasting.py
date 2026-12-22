"""Department-level 30-day workload and resolution-delay forecasting.

Trained only on the bundled synthetic demo history. Forecasts are planning signals,
not operational guarantees or evidence about real government department performance.
"""
from __future__ import annotations
import csv, json, math, os
from datetime import date, timedelta
from collections import defaultdict
import numpy as np

VERSION = "civicresolve-department-forecast-ridge-v1"
FEATURES = ("inflow_30d", "inflow_90d", "inflow_180d", "mean_resolution_days_180d", "resolved_share_180d")

def _day(v):
    try: return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError): return None

def _features(rows, dept, at):
    prior=[r for r in rows if r["department_id"]==dept and r["date"] is not None and at-timedelta(days=180)<=r["date"]<at]
    def count(days): return sum(at-timedelta(days=days)<=r["date"]<at for r in prior)
    resolved=[r for r in prior if r["resolution_date"] and r["resolution_days"] is not None]
    avg=float(np.mean([r["resolution_days"] for r in resolved])) if resolved else 0.0
    return [math.log1p(count(30)),math.log1p(count(90)),math.log1p(count(180)),avg,
            len(resolved)/max(1,len(prior))]

def _fit(X,y):
    mu=X.mean(axis=0); sd=X.std(axis=0); sd[sd<1e-8]=1
    Z=np.column_stack([np.ones(len(X)),(X-mu)/sd])
    penalty=np.eye(Z.shape[1])*.5; penalty[0,0]=0
    w=np.linalg.solve(Z.T@Z+penalty,Z.T@y)
    return {"mean":mu.tolist(),"scale":sd.tolist(),"weights":w.tolist()}

def _apply(m, x):
    return float(np.r_[1,(np.asarray(x)-np.asarray(m["mean"]))/np.asarray(m["scale"])]@np.asarray(m["weights"]))

def train_model(csv_path, output_path):
    raw=list(csv.DictReader(open(csv_path,encoding="utf-8-sig",newline="")))
    rows=[]
    for r in raw:
        d=_day(r.get("submission_date")); rd=_day(r.get("resolution_date"))
        if d and r.get("department_id"):
            rows.append({"department_id":r["department_id"],"date":d,"resolution_date":rd,
                         "resolution_days":max(0,(rd-d).days) if rd else None})
    rows.sort(key=lambda r:r["date"])
    if len(rows)<100: raise ValueError("At least 100 dated history rows are required")
    depts=sorted({r["department_id"] for r in rows})
    start=rows[0]["date"]+timedelta(days=180); end=rows[-1]["date"]-timedelta(days=30)
    snapshots=[]; at=start
    while at<=end:
        for dept in depts:
            x=_features(rows,dept,at)
            future=[r for r in rows if r["department_id"]==dept and at<=r["date"]<at+timedelta(days=30)]
            arrivals=len(future)
            durations=[r["resolution_days"] for r in future if r["resolution_days"] is not None]
            # A delay label exists only when at least one complaint was resolved in the horizon.
            snapshots.append((at,dept,x,arrivals,float(np.mean(durations)) if durations else None))
        at+=timedelta(days=30)
    snapshots.sort(key=lambda s:s[0])
    snapshot_dates=sorted({s[0] for s in snapshots})
    cutoff=snapshot_dates[max(1,min(len(snapshot_dates)-1,int(.8*len(snapshot_dates))))]
    tr=[s for s in snapshots if s[0]<cutoff]
    va=[s for s in snapshots if s[0]>=cutoff]
    X=np.asarray([s[2] for s in tr]); y=np.asarray([s[3] for s in tr],float)
    arrival_model=_fit(X,y)
    Xv=np.asarray([s[2] for s in va]); yv=np.asarray([s[3] for s in va],float)
    pa=np.maximum(0,np.asarray([_apply(arrival_model,x) for x in Xv]))
    arr_mae=float(np.mean(np.abs(pa-yv))); arr_rmse=float(np.sqrt(np.mean((pa-yv)**2)))
    delay_train=[s for s in tr if s[4] is not None]; delay_val=[s for s in va if s[4] is not None]
    delay_model=None; delay_mae=None; delay_rmse=None
    if len(delay_train)>=10 and len(delay_val)>=3:
        dm=_fit(np.asarray([s[2] for s in delay_train]),np.asarray([s[4] for s in delay_train],float))
        dp=np.maximum(0,np.asarray([_apply(dm,s[2]) for s in delay_val])); dy=np.asarray([s[4] for s in delay_val],float)
        delay_mae=float(np.mean(np.abs(dp-dy))); delay_rmse=float(np.sqrt(np.mean((dp-dy)**2))); delay_model=dm
    artifact={"version":VERSION,"features":list(FEATURES),"arrival_model":arrival_model,"delay_model":delay_model,
      "training_snapshots":len(tr),"validation_snapshots":len(va),"arrival_mae":arr_mae,"arrival_rmse":arr_rmse,
      "delay_training_snapshots":len(delay_train),"delay_validation_snapshots":len(delay_val),"delay_mae_days":delay_mae,"delay_rmse_days":delay_rmse,
      "split":"chronological 80/20 by monthly snapshot date","forecast_horizon_days":30,"data_origin":"SYNTHETIC_DEMO",
      "warning":"Experimental planning model trained and validated on synthetic demo history; not production evidence."}
    os.makedirs(os.path.dirname(output_path),exist_ok=True)
    with open(output_path,"w",encoding="utf-8") as f: json.dump(artifact,f,indent=2)
    return artifact

def load_model(path):
    try:
        m=json.load(open(path,encoding="utf-8")); return m if m.get("version")==VERSION else None
    except (OSError,ValueError,TypeError): return None

def forecast(model, history_path, live_departments):
    if not model: return []
    rows=[]
    for r in csv.DictReader(open(history_path,encoding="utf-8-sig",newline="")):
        d=_day(r.get("submission_date")); rd=_day(r.get("resolution_date"))
        if d and r.get("department_id"):
            rows.append({"department_id":r["department_id"],"date":d,"resolution_date":rd,
                         "resolution_days":max(0,(rd-d).days) if rd else None})
    results=[]
    for dept in live_departments:
        did=dept.get("department_id")
        if not did: continue
        x=_features(rows,did,date.today())
        arrivals=max(0,_apply(model["arrival_model"],x))
        delay=max(0,_apply(model["delay_model"],x)) if model.get("delay_model") else None
        backlog=max(0,int(dept.get("open_tickets",0))); capacity=max(0,int(dept.get("available_capacity",0)))
        projected=backlog+arrivals; ratio=projected/max(1,capacity)
        risk="HIGH" if capacity==0 and projected>0 or ratio>=1.5 else "MEDIUM" if ratio>=.8 else "LOW"
        results.append({"department_id":did,"department":dept.get("department"),"forecast_horizon_days":30,
          "predicted_new_cases":round(arrivals,1),"current_open_cases":backlog,"projected_workload":round(projected,1),
          "available_capacity":capacity,"projected_load_ratio":round(ratio,2),"bottleneck_risk":risk,
          "predicted_resolution_days":round(delay,1) if delay is not None else None,
          "delay_estimate_basis":"historical resolved-case duration model" if delay is not None else "insufficient resolved history",
          "data_origin":"SYNTHETIC_DEMO"})
    return sorted(results,key=lambda x:(x["bottleneck_risk"]!="HIGH",x["projected_load_ratio"]),reverse=True)
