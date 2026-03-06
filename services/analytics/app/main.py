"""
DataLink – Analytics Service
Full implementation: descriptive stats, correlation, clustering, anomaly detection,
time-series analysis, pattern mining, outlier detection, co-occurrence analysis.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(
    title="DataLink Analytics Service",
    description="Statistical analytics: descriptive, correlation, clustering, time-series, anomaly",
    version="1.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Models ───────────────────────────────────────────────────────────────────
class DescribeRequest(BaseModel):
    data:     List[Dict[str, Any]]
    columns:  Optional[List[str]] = None

class CorrelationRequest(BaseModel):
    data:    List[Dict[str, Any]]
    columns: Optional[List[str]] = None
    method:  str = "pearson"    # pearson | spearman | kendall

class ClusterRequest(BaseModel):
    data:       List[Dict[str, Any]]
    columns:    List[str]
    algorithm:  str = "kmeans"   # kmeans | dbscan | hierarchical
    n_clusters: int = 3
    eps:        float = 0.5
    min_samples: int = 5

class AnomalyRequest(BaseModel):
    data:      List[float]
    method:    str = "zscore"   # zscore | iqr
    threshold: float = 3.0

class TemporalRequest(BaseModel):
    data:        List[Dict[str, Any]]
    time_field:  str
    value_field: str
    window:      int = 7
    freq:        str = "D"     # D | H | W | M

class FrequencyRequest(BaseModel):
    data:   List[Dict[str, Any]]
    field:  str
    top_n:  int = 20

class CoOccurrenceRequest(BaseModel):
    data:        List[Dict[str, Any]]
    entity_field: str = "entity_id"
    event_field:  str = "event_id"
    top_n:        int = 20

class RegressionRequest(BaseModel):
    data:    List[Dict[str, Any]]
    x_col:  str
    y_col:  str

# ── Helpers ──────────────────────────────────────────────────────────────────
def _to_dataframe(data: List[dict], columns: Optional[List[str]] = None):
    try:
        import pandas as pd
        df = pd.DataFrame(data)
        if columns:
            df = df[columns]
        return df
    except ImportError:
        raise HTTPException(503, "pandas not available")

def _numeric_cols(df) -> list:
    return df.select_dtypes(include=[np.number]).columns.tolist()

# ── Descriptive Statistics ────────────────────────────────────────────────────
@app.post("/stats/describe")
async def describe(body: DescribeRequest):
    df = _to_dataframe(body.data, body.columns)
    num = df.select_dtypes(include=[np.number])
    if num.empty:
        raise HTTPException(400, "No numeric columns found")
    desc = num.describe().to_dict()
    result = {}
    for col, stats in desc.items():
        result[col] = {k: round(float(v), 6) if v == v else None for k, v in stats.items()}
        import pandas as pd
        col_data = num[col].dropna()
        result[col]["median"]   = round(float(col_data.median()), 6)
        result[col]["variance"] = round(float(col_data.var()),    6)
        result[col]["skewness"] = round(float(col_data.skew()),   6)
        result[col]["kurtosis"] = round(float(col_data.kurt()),   6)
        result[col]["missing"]  = int(df[col].isna().sum())
    return {"columns": list(result.keys()), "stats": result}

@app.post("/stats/frequency")
async def frequency(body: FrequencyRequest):
    import pandas as pd
    df = pd.DataFrame(body.data)
    if body.field not in df.columns:
        raise HTTPException(400, f"Field '{body.field}' not found")
    counts = df[body.field].value_counts().head(body.top_n)
    total  = len(df)
    return {
        "field":   body.field,
        "total":   total,
        "buckets": [{"value": str(k), "count": int(v), "pct": round(v / total * 100, 2)} for k, v in counts.items()],
    }

# ── Correlation ───────────────────────────────────────────────────────────────
@app.post("/stats/correlation")
async def correlation(body: CorrelationRequest):
    df  = _to_dataframe(body.data, body.columns)
    num = df.select_dtypes(include=[np.number])
    if num.shape[1] < 2:
        raise HTTPException(400, "At least 2 numeric columns required")

    if body.method == "spearman":
        matrix = num.corr(method="spearman")
    elif body.method == "kendall":
        matrix = num.corr(method="kendall")
    else:
        matrix = num.corr(method="pearson")

    return {
        "method":  body.method,
        "columns": list(matrix.columns),
        "matrix":  [[round(float(v), 6) if v == v else None for v in row] for row in matrix.values],
    }

# ── Clustering ────────────────────────────────────────────────────────────────
@app.post("/cluster")
async def cluster(body: ClusterRequest):
    try:
        import pandas as pd
        from sklearn.preprocessing import StandardScaler
        from sklearn.cluster import KMeans, DBSCAN, AgglomerativeClustering
    except ImportError:
        raise HTTPException(503, "scikit-learn not available")

    df = pd.DataFrame(body.data)[body.columns].dropna()
    if len(df) < 2:
        raise HTTPException(400, "Not enough data points for clustering")

    X = StandardScaler().fit_transform(df.values)

    if body.algorithm == "dbscan":
        model  = DBSCAN(eps=body.eps, min_samples=body.min_samples)
        labels = model.fit_predict(X)
        n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
    elif body.algorithm == "hierarchical":
        n = min(body.n_clusters, len(df))
        model  = AgglomerativeClustering(n_clusters=n)
        labels = model.fit_predict(X)
        n_clusters = n
    else:
        n = min(body.n_clusters, len(df))
        model  = KMeans(n_clusters=n, n_init=10, random_state=42)
        labels = model.fit_predict(X)
        n_clusters = n

    cluster_sizes = {int(i): int((labels == i).sum()) for i in set(labels)}
    result_rows   = []
    for i, row in enumerate(body.data[:len(df)]):
        result_rows.append({**row, "cluster": int(labels[i])})

    return {
        "algorithm":   body.algorithm,
        "n_clusters":  n_clusters,
        "cluster_sizes": cluster_sizes,
        "total_points": len(df),
        "rows":         result_rows,
    }

# ── Anomaly Detection ─────────────────────────────────────────────────────────
@app.post("/anomalies/detect")
async def detect_anomalies(body: AnomalyRequest):
    arr = np.array(body.data, dtype=float)
    if len(arr) == 0:
        raise HTTPException(400, "Empty data array")

    if body.method == "iqr":
        q1, q3 = float(np.percentile(arr, 25)), float(np.percentile(arr, 75))
        iqr = q3 - q1
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        mask = (arr < low) | (arr > high)
    else:  # zscore
        mean, std = float(arr.mean()), float(arr.std())
        if std == 0:
            mask = np.zeros(len(arr), dtype=bool)
        else:
            z = np.abs((arr - mean) / std)
            mask = z > body.threshold

    anomaly_indices = [int(i) for i in np.where(mask)[0]]
    anomaly_values  = [float(arr[i]) for i in anomaly_indices]

    return {
        "method":     body.method,
        "threshold":  body.threshold,
        "total":      len(arr),
        "anomalies":  len(anomaly_indices),
        "pct_anomaly": round(len(anomaly_indices) / len(arr) * 100, 2),
        "indices":    anomaly_indices,
        "values":     anomaly_values,
        "stats": {
            "mean":   round(float(arr.mean()), 6),
            "std":    round(float(arr.std()),  6),
            "min":    round(float(arr.min()),  6),
            "max":    round(float(arr.max()),  6),
        },
    }

# ── Time-Series ───────────────────────────────────────────────────────────────
@app.post("/temporal/analyse")
async def temporal_analyse(body: TemporalRequest):
    try:
        import pandas as pd
    except ImportError:
        raise HTTPException(503, "pandas not available")

    df = pd.DataFrame(body.data)
    if body.time_field not in df.columns:
        raise HTTPException(400, f"Field '{body.time_field}' not found")
    if body.value_field not in df.columns:
        raise HTTPException(400, f"Field '{body.value_field}' not found")

    df[body.time_field]  = pd.to_datetime(df[body.time_field], errors="coerce")
    df[body.value_field] = pd.to_numeric(df[body.value_field], errors="coerce")
    df = df.dropna(subset=[body.time_field, body.value_field])
    df = df.sort_values(body.time_field)

    if len(df) < 2:
        raise HTTPException(400, "Not enough valid data points")

    ts      = df.set_index(body.time_field)[body.value_field]
    rolling = ts.rolling(window=body.window, min_periods=1)
    roll_mean = rolling.mean()
    roll_std  = rolling.std(ddof=0).fillna(0)

    # Z-score anomalies on rolling window
    zscore = ((ts - roll_mean) / roll_std.replace(0, 1)).fillna(0)
    anomalies = ts[zscore.abs() > 3].index.strftime("%Y-%m-%dT%H:%M:%SZ").tolist()

    # Trend: linear regression on time index
    x = np.arange(len(ts), dtype=float)
    y = ts.values.astype(float)
    m, b = float(np.polyfit(x, y, 1))

    return {
        "time_field":  body.time_field,
        "value_field": body.value_field,
        "n_points":    len(ts),
        "rolling_window": body.window,
        "trend":       {"slope": round(m, 6), "intercept": round(b, 6), "direction": "up" if m > 0 else "down"},
        "anomaly_timestamps": anomalies,
        "series": [
            {
                "time":         str(idx),
                "value":        round(float(v), 6) if v == v else None,
                "rolling_mean": round(float(roll_mean.loc[idx]), 6),
                "rolling_std":  round(float(roll_std.loc[idx]), 6),
            }
            for idx, v in ts.items()
        ],
    }

@app.post("/temporal/resample")
async def temporal_resample(
    data: List[Dict[str, Any]],
    time_field: str,
    value_field: str,
    freq: str = "D",
    agg: str = "mean",
):
    try:
        import pandas as pd
    except ImportError:
        raise HTTPException(503, "pandas not available")

    df = pd.DataFrame(data)
    df[time_field]  = pd.to_datetime(df[time_field], errors="coerce")
    df[value_field] = pd.to_numeric(df[value_field], errors="coerce")
    df = df.dropna().set_index(time_field)

    resampled = getattr(df[value_field].resample(freq), agg)()
    return {
        "freq":   freq,
        "agg":    agg,
        "points": [{"time": str(idx), "value": round(float(v), 6) if v == v else None}
                   for idx, v in resampled.items()],
    }

# ── Co-occurrence ─────────────────────────────────────────────────────────────
@app.post("/cooccurrence")
async def cooccurrence(body: CoOccurrenceRequest):
    try:
        import pandas as pd
    except ImportError:
        raise HTTPException(503, "pandas not available")

    df = pd.DataFrame(body.data)
    if body.entity_field not in df.columns or body.event_field not in df.columns:
        raise HTTPException(400, "Required fields not found in data")

    pairs: Dict[tuple, int] = {}
    for event_id, group in df.groupby(body.event_field):
        entities = list(group[body.entity_field].unique())
        for i in range(len(entities)):
            for j in range(i + 1, len(entities)):
                key = tuple(sorted([str(entities[i]), str(entities[j])]))
                pairs[key] = pairs.get(key, 0) + 1

    sorted_pairs = sorted(pairs.items(), key=lambda x: -x[1])[:body.top_n]
    return {
        "pairs": [{"entity_a": k[0], "entity_b": k[1], "count": v} for k, v in sorted_pairs]
    }

# ── Regression ────────────────────────────────────────────────────────────────
@app.post("/regression/linear")
async def linear_regression(body: RegressionRequest):
    try:
        import pandas as pd
        from sklearn.linear_model import LinearRegression
        from sklearn.metrics import r2_score, mean_squared_error
    except ImportError:
        raise HTTPException(503, "scikit-learn not available")

    df = pd.DataFrame(body.data)
    df[body.x_col] = pd.to_numeric(df[body.x_col], errors="coerce")
    df[body.y_col] = pd.to_numeric(df[body.y_col], errors="coerce")
    df = df.dropna()

    if len(df) < 2:
        raise HTTPException(400, "Not enough data points")

    X = df[[body.x_col]].values
    y = df[body.y_col].values
    model = LinearRegression().fit(X, y)
    y_pred = model.predict(X)

    return {
        "x_col":     body.x_col,
        "y_col":     body.y_col,
        "intercept": round(float(model.intercept_), 6),
        "slope":     round(float(model.coef_[0]),   6),
        "r2":        round(float(r2_score(y, y_pred)), 6),
        "rmse":      round(float(np.sqrt(mean_squared_error(y, y_pred))), 6),
        "n":         len(df),
    }

# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    libs = {}
    for lib in ["pandas", "numpy", "sklearn", "scipy"]:
        try:
            __import__(lib if lib != "sklearn" else "sklearn")
            libs[lib] = "available"
        except ImportError:
            libs[lib] = "missing"
    return {"status": "healthy", "service": "analytics", "libraries": libs, "timestamp": datetime.utcnow().isoformat()}

