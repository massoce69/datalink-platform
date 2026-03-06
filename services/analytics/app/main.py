"""
DataLink — Analytics Service
Relational, temporal, and statistical analysis engine.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from scipy import stats
from sklearn.cluster import KMeans, DBSCAN
from sklearn.preprocessing import StandardScaler

load_dotenv()
log = structlog.get_logger()

app = FastAPI(title="DataLink Analytics Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)


# ── Models ────────────────────────────────────────────────────────────────────

class DatasetInput(BaseModel):
    data: List[Dict[str, Any]]
    id_column: Optional[str] = None
    numeric_columns: Optional[List[str]] = None

class TimeSeriesInput(BaseModel):
    timestamps: List[str]
    values: List[float]
    label: str = "series"

class ClusterRequest(BaseModel):
    data: List[Dict[str, Any]]
    columns: List[str]
    algorithm: str = "kmeans"  # kmeans | dbscan
    n_clusters: int = 5
    eps: float = 0.5
    min_samples: int = 5

class CorrelationRequest(BaseModel):
    data: List[Dict[str, Any]]
    columns: List[str]
    method: str = "pearson"  # pearson | spearman | kendall


# ── Descriptive Stats ─────────────────────────────────────────────────────────

@app.post("/stats/describe")
async def describe(req: DatasetInput):
    df = pd.DataFrame(req.data)
    if req.numeric_columns:
        df = df[req.numeric_columns]
    num = df.select_dtypes(include="number")
    return {"stats": num.describe().to_dict(), "shape": {"rows": len(df), "columns": len(df.columns)}}

@app.post("/stats/correlation")
async def correlation(req: CorrelationRequest):
    df = pd.DataFrame(req.data)[req.columns].select_dtypes(include="number")
    corr = df.corr(method=req.method)
    return {"matrix": corr.to_dict(), "columns": list(corr.columns)}

@app.post("/stats/distribution")
async def distribution(data: List[float], bins: int = 20):
    arr = np.array(data)
    hist, edges = np.histogram(arr, bins=bins)
    k2, p = stats.normaltest(arr)
    return {
        "histogram":   [{"bin": float(edges[i]), "count": int(hist[i])} for i in range(len(hist))],
        "normal_test": {"statistic": float(k2), "p_value": float(p), "is_normal": bool(p > 0.05)},
        "mean":   float(np.mean(arr)),
        "std":    float(np.std(arr)),
        "median": float(np.median(arr)),
        "skew":   float(stats.skew(arr)),
    }


# ── Clustering ────────────────────────────────────────────────────────────────

@app.post("/cluster")
async def cluster(req: ClusterRequest):
    df = pd.DataFrame(req.data)[req.columns].dropna()
    scaler = StandardScaler()
    X = scaler.fit_transform(df.values)

    if req.algorithm == "kmeans":
        model = KMeans(n_clusters=min(req.n_clusters, len(df)), random_state=42, n_init="auto")
    else:
        model = DBSCAN(eps=req.eps, min_samples=req.min_samples)

    labels = model.fit_predict(X)
    df_orig = pd.DataFrame(req.data)
    df_orig["cluster"] = labels

    cluster_sizes = pd.Series(labels).value_counts().to_dict()
    return {
        "clusters":      {str(k): v for k, v in cluster_sizes.items()},
        "n_clusters":    len(set(labels)) - (1 if -1 in labels else 0),
        "rows_clustered": len(df),
        "sample":        df_orig.head(100).to_dict(orient="records"),
    }


# ── Temporal Analysis ─────────────────────────────────────────────────────────

@app.post("/temporal/analyse")
async def temporal_analyse(req: TimeSeriesInput):
    ts = pd.Series(req.values, index=pd.to_datetime(req.timestamps))
    ts = ts.sort_index()

    rolling_mean = ts.rolling(window=7, min_periods=1).mean()
    z_scores = np.abs(stats.zscore(ts.values))
    anomalies = ts[z_scores > 3].index.tolist()

    return {
        "label":        req.label,
        "length":       len(ts),
        "start":        str(ts.index.min()),
        "end":          str(ts.index.max()),
        "mean":         float(ts.mean()),
        "trend":        "up" if ts.iloc[-1] > ts.iloc[0] else "down",
        "anomalies":    [str(a) for a in anomalies],
        "rolling_mean": [{"t": str(t), "v": float(v)} for t, v in rolling_mean.items()],
    }

@app.post("/temporal/events/correlate")
async def correlate_events(events_a: List[str], events_b: List[str], window_hours: int = 24):
    ta = set(pd.to_datetime(events_a))
    tb = set(pd.to_datetime(events_b))
    window = pd.Timedelta(hours=window_hours)
    cooccurrences = sum(1 for a in ta if any(abs(a - b) <= window for b in tb))
    return {"cooccurrences": cooccurrences, "window_hours": window_hours, "total_a": len(ta), "total_b": len(tb)}


# ── Anomaly Detection ─────────────────────────────────────────────────────────

@app.post("/anomalies/detect")
async def detect_anomalies(data: List[float], threshold: float = 3.0):
    arr = np.array(data)
    z = np.abs(stats.zscore(arr))
    anomaly_indices = list(np.where(z > threshold)[0])
    return {
        "count":   len(anomaly_indices),
        "indices": [int(i) for i in anomaly_indices],
        "values":  [float(arr[i]) for i in anomaly_indices],
        "z_scores":[float(z[i]) for i in anomaly_indices],
    }


# ── Pattern Detection ─────────────────────────────────────────────────────────

@app.post("/patterns/frequency")
async def frequency_patterns(data: List[str], top_n: int = 20):
    from collections import Counter
    counts = Counter(data)
    return [{"value": k, "count": v} for k, v in counts.most_common(top_n)]


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "healthy", "service": "analytics"}
