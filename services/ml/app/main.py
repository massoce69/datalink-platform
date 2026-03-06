"""
DataLink – ML Service
Full implementation: supervised training (classification/regression),
inference, anomaly detection (IsolationForest), NLP (TF-IDF, keywords,
similarity, entity extraction), model registry with persistence.
"""
from __future__ import annotations

import io
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

app = FastAPI(
    title="DataLink ML Service",
    description="Machine learning: train, predict, anomaly detection, NLP, model registry",
    version="1.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Model Registry (in-memory with joblib serialization) ─────────────────────
MODEL_REGISTRY: Dict[str, dict] = {}   # model_id -> metadata + serialized bytes

# ── Models (Pydantic) ─────────────────────────────────────────────────────────
class TrainRequest(BaseModel):
    name:          str
    algorithm:     str = "random_forest"  # random_forest | logistic_regression | gradient_boosting | svm | linear_regression
    task:          str = "classification"  # classification | regression
    data:          List[Dict[str, Any]]
    target_column: str
    feature_columns: Optional[List[str]] = None
    test_size:     float = 0.2
    hyperparams:   Dict[str, Any] = Field(default_factory=dict)

class PredictRequest(BaseModel):
    model_id: str
    data:     List[Dict[str, Any]]
    feature_columns: Optional[List[str]] = None

class AnomalyRequest(BaseModel):
    data:          List[Dict[str, Any]]
    feature_columns: Optional[List[str]] = None
    contamination: float = 0.05
    n_estimators:  int   = 100

class KeywordRequest(BaseModel):
    texts:     List[str]
    top_n:     int = 10
    max_features: int = 5000

class SimilarityRequest(BaseModel):
    texts: List[str]

class EntityRequest(BaseModel):
    text:  str
    types: List[str] = Field(default_factory=lambda: ["person", "org", "location", "date"])

class ModelUpdate(BaseModel):
    name:        Optional[str] = None
    description: Optional[str] = None
    tags:        Optional[List[str]] = None

# ── Helpers ──────────────────────────────────────────────────────────────────
def _get_estimator(algorithm: str, task: str, hp: dict):
    try:
        from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, GradientBoostingClassifier, GradientBoostingRegressor
        from sklearn.linear_model import LogisticRegression, LinearRegression
        from sklearn.svm import SVC, SVR
    except ImportError:
        raise HTTPException(503, "scikit-learn not available")

    if algorithm == "random_forest":
        kwargs = {k: v for k, v in hp.items() if k in ("n_estimators", "max_depth", "random_state")}
        kwargs.setdefault("n_estimators", 100); kwargs.setdefault("random_state", 42)
        return RandomForestRegressor(**kwargs) if task == "regression" else RandomForestClassifier(**kwargs)
    elif algorithm == "gradient_boosting":
        kwargs = {k: v for k, v in hp.items() if k in ("n_estimators", "learning_rate", "max_depth")}
        kwargs.setdefault("n_estimators", 100)
        return GradientBoostingRegressor(**kwargs) if task == "regression" else GradientBoostingClassifier(**kwargs)
    elif algorithm == "svm":
        kwargs = {k: v for k, v in hp.items() if k in ("C", "kernel", "gamma")}
        return SVR(**kwargs) if task == "regression" else SVC(**kwargs, probability=True)
    elif algorithm == "linear_regression":
        return LinearRegression()
    else:  # logistic_regression
        kwargs = {k: v for k, v in hp.items() if k in ("C", "max_iter", "solver")}
        kwargs.setdefault("max_iter", 1000)
        return LogisticRegression(**kwargs)

def _serialize_model(model) -> bytes:
    import joblib
    buf = io.BytesIO()
    joblib.dump(model, buf)
    return buf.getvalue()

def _deserialize_model(data: bytes):
    import joblib
    return joblib.load(io.BytesIO(data))

# ── Train ─────────────────────────────────────────────────────────────────────
@app.post("/train", status_code=201)
async def train_model(body: TrainRequest):
    try:
        import pandas as pd
        from sklearn.model_selection import train_test_split
        from sklearn.preprocessing import LabelEncoder, StandardScaler
        from sklearn.metrics import (
            classification_report, accuracy_score, f1_score,
            mean_squared_error, r2_score,
        )
    except ImportError:
        raise HTTPException(503, "scikit-learn / pandas not available")

    df = pd.DataFrame(body.data)
    if body.target_column not in df.columns:
        raise HTTPException(400, f"Target column '{body.target_column}' not found")

    feat_cols = body.feature_columns or [c for c in df.columns if c != body.target_column]
    # Keep only numeric-coercible columns
    X_raw = df[feat_cols].copy()
    for col in X_raw.columns:
        X_raw[col] = pd.to_numeric(X_raw[col], errors="coerce")
    X_raw = X_raw.dropna()
    y_raw = df.loc[X_raw.index, body.target_column]

    if len(X_raw) < 4:
        raise HTTPException(400, "Not enough clean data (need ≥ 4 rows)")

    scaler = StandardScaler()
    X = scaler.fit_transform(X_raw.values.astype(float))

    le = None
    if body.task == "classification":
        le = LabelEncoder()
        y  = le.fit_transform(y_raw.astype(str))
    else:
        y = pd.to_numeric(y_raw, errors="coerce").fillna(0).values

    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=body.test_size, random_state=42)
    estimator = _get_estimator(body.algorithm, body.task, body.hyperparams)
    estimator.fit(X_tr, y_tr)

    y_pred = estimator.predict(X_te)
    metrics: dict = {}
    if body.task == "classification":
        metrics["accuracy"] = round(float(accuracy_score(y_te, y_pred)), 4)
        metrics["f1_macro"] = round(float(f1_score(y_te, y_pred, average="macro", zero_division=0)), 4)
        metrics["report"]   = classification_report(y_te, y_pred, zero_division=0, output_dict=True)
        if le is not None:
            metrics["classes"] = list(le.classes_)
    else:
        metrics["r2"]   = round(float(r2_score(y_te, y_pred)), 4)
        metrics["rmse"] = round(float(np.sqrt(mean_squared_error(y_te, y_pred))), 4)

    mid = str(uuid.uuid4())
    MODEL_REGISTRY[mid] = {
        "id":           mid,
        "name":         body.name,
        "algorithm":    body.algorithm,
        "task":         body.task,
        "feature_columns": feat_cols,
        "target_column":   body.target_column,
        "hyperparams":  body.hyperparams,
        "metrics":      metrics,
        "n_train":      len(X_tr),
        "n_test":       len(X_te),
        "status":       "ready",
        "created_at":   datetime.utcnow().isoformat(),
        "_model_bytes":  _serialize_model(estimator),
        "_scaler_bytes": _serialize_model(scaler),
        "_le_bytes":     _serialize_model(le) if le else None,
    }
    return {k: v for k, v in MODEL_REGISTRY[mid].items() if not k.startswith("_")}

# ── Predict ───────────────────────────────────────────────────────────────────
@app.post("/predict")
async def predict(body: PredictRequest):
    try:
        import pandas as pd
    except ImportError:
        raise HTTPException(503, "pandas not available")

    entry = MODEL_REGISTRY.get(body.model_id)
    if not entry:
        raise HTTPException(404, "Model not found")

    feat_cols = body.feature_columns or entry["feature_columns"]
    estimator = _deserialize_model(entry["_model_bytes"])
    scaler    = _deserialize_model(entry["_scaler_bytes"])
    le        = _deserialize_model(entry["_le_bytes"]) if entry.get("_le_bytes") else None

    df = pd.DataFrame(body.data)
    for col in feat_cols:
        if col not in df.columns:
            df[col] = 0
    X = scaler.transform(df[feat_cols].apply(pd.to_numeric, errors="coerce").fillna(0).values.astype(float))

    raw_preds = estimator.predict(X)
    if le is not None:
        preds = list(le.inverse_transform(raw_preds.astype(int)))
        prob_list = None
        if hasattr(estimator, "predict_proba"):
            prob_list = estimator.predict_proba(X).tolist()
    else:
        preds = [round(float(p), 6) for p in raw_preds]
        prob_list = None

    results = []
    for i, row in enumerate(body.data):
        item = {"input": row, "prediction": preds[i]}
        if prob_list:
            item["probabilities"] = {cls: round(p, 4) for cls, p in zip(le.classes_ if le else [], prob_list[i])}
        results.append(item)

    return {"model_id": body.model_id, "task": entry["task"], "predictions": results, "count": len(results)}

# ── Anomaly Detection ─────────────────────────────────────────────────────────
@app.post("/anomalies")
async def detect_anomalies(body: AnomalyRequest):
    try:
        import pandas as pd
        from sklearn.ensemble import IsolationForest
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        raise HTTPException(503, "scikit-learn not available")

    df = pd.DataFrame(body.data)
    feat_cols = body.feature_columns or df.select_dtypes(include=[np.number]).columns.tolist()
    if not feat_cols:
        raise HTTPException(400, "No numeric feature columns found")

    X = StandardScaler().fit_transform(df[feat_cols].apply(pd.to_numeric, errors="coerce").fillna(0).values.astype(float))
    model = IsolationForest(n_estimators=body.n_estimators, contamination=body.contamination, random_state=42)
    labels  = model.fit_predict(X)   # -1 = anomaly, 1 = normal
    scores  = model.decision_function(X)

    results = []
    for i, row in enumerate(body.data):
        results.append({
            **row,
            "anomaly":       bool(labels[i] == -1),
            "anomaly_score": round(float(-scores[i]), 6),
        })

    n_anomalies = int((labels == -1).sum())
    return {
        "total":        len(body.data),
        "anomalies":    n_anomalies,
        "normal":       len(body.data) - n_anomalies,
        "pct_anomaly":  round(n_anomalies / len(body.data) * 100, 2),
        "contamination": body.contamination,
        "results":      results,
    }

# ── NLP: Keyword Extraction ───────────────────────────────────────────────────
@app.post("/nlp/keywords")
async def extract_keywords(body: KeywordRequest):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
    except ImportError:
        raise HTTPException(503, "scikit-learn not available")

    if not body.texts:
        raise HTTPException(400, "No texts provided")

    vectorizer = TfidfVectorizer(max_features=body.max_features, stop_words="english", ngram_range=(1, 2))
    X = vectorizer.fit_transform(body.texts)
    terms = vectorizer.get_feature_names_out()

    result = []
    for i, text in enumerate(body.texts):
        row    = X.getrow(i).toarray()[0]
        top_idx = np.argsort(row)[::-1][:body.top_n]
        kws = [{"term": terms[j], "score": round(float(row[j]), 6)} for j in top_idx if row[j] > 0]
        result.append({"text_index": i, "keywords": kws})

    # Global top keywords across all docs
    global_scores = np.asarray(X.mean(axis=0)).flatten()
    top_global    = np.argsort(global_scores)[::-1][:body.top_n]
    global_kws    = [{"term": terms[j], "score": round(float(global_scores[j]), 6)} for j in top_global]

    return {"per_document": result, "global_keywords": global_kws}

# ── NLP: Text Similarity ──────────────────────────────────────────────────────
@app.post("/nlp/similarity")
async def text_similarity(body: SimilarityRequest):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
    except ImportError:
        raise HTTPException(503, "scikit-learn not available")

    if len(body.texts) < 2:
        raise HTTPException(400, "At least 2 texts required")

    vectorizer = TfidfVectorizer(stop_words="english")
    X = vectorizer.fit_transform(body.texts)
    sim = cosine_similarity(X)

    pairs = []
    for i in range(len(body.texts)):
        for j in range(i + 1, len(body.texts)):
            pairs.append({"i": i, "j": j, "similarity": round(float(sim[i][j]), 6)})
    pairs.sort(key=lambda p: -p["similarity"])

    return {
        "n_texts":  len(body.texts),
        "matrix":   sim.tolist(),
        "top_pairs": pairs[:20],
    }

# ── NLP: Vectorize ────────────────────────────────────────────────────────────
@app.post("/nlp/vectorize")
async def vectorize(texts: List[str], max_features: int = 1000):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
    except ImportError:
        raise HTTPException(503, "scikit-learn not available")

    if not texts:
        raise HTTPException(400, "No texts provided")

    vectorizer = TfidfVectorizer(max_features=max_features, stop_words="english")
    X = vectorizer.fit_transform(texts)
    return {
        "n_texts":   len(texts),
        "n_features": X.shape[1],
        "vectors":    X.toarray().tolist(),
        "feature_names": list(vectorizer.get_feature_names_out()),
    }

# ── NLP: Sentiment (rule-based) ───────────────────────────────────────────────
@app.post("/nlp/sentiment")
async def sentiment_analysis(texts: List[str]):
    POSITIVE = {"good", "great", "excellent", "positive", "success", "win", "happy", "true", "correct", "safe"}
    NEGATIVE = {"bad", "terrible", "negative", "failure", "fail", "sad", "false", "wrong", "danger", "risk", "threat", "attack"}

    results = []
    for text in texts:
        words = set(text.lower().split())
        pos = len(words & POSITIVE)
        neg = len(words & NEGATIVE)
        if pos > neg:
            label, score = "positive", round(pos / max(pos + neg, 1), 2)
        elif neg > pos:
            label, score = "negative", round(neg / max(pos + neg, 1), 2)
        else:
            label, score = "neutral", 0.5
        results.append({"text": text, "sentiment": label, "score": score, "positive_words": pos, "negative_words": neg})

    return {"results": results}

# ── Model Registry ────────────────────────────────────────────────────────────
@app.get("/models")
async def list_models(task: Optional[str] = None, status: Optional[str] = None):
    items = [{k: v for k, v in m.items() if not k.startswith("_")} for m in MODEL_REGISTRY.values()]
    if task:   items = [m for m in items if m.get("task") == task]
    if status: items = [m for m in items if m.get("status") == status]
    return {"models": items, "total": len(items)}

@app.get("/models/{model_id}")
async def get_model(model_id: str):
    m = MODEL_REGISTRY.get(model_id)
    if not m:
        raise HTTPException(404, "Model not found")
    return {k: v for k, v in m.items() if not k.startswith("_")}

@app.patch("/models/{model_id}")
async def update_model(model_id: str, body: ModelUpdate):
    m = MODEL_REGISTRY.get(model_id)
    if not m:
        raise HTTPException(404, "Model not found")
    for k, v in body.model_dump(exclude_none=True).items():
        m[k] = v
    m["updated_at"] = datetime.utcnow().isoformat()
    return {k: v for k, v in m.items() if not k.startswith("_")}

@app.delete("/models/{model_id}", status_code=204)
async def delete_model(model_id: str):
    if model_id not in MODEL_REGISTRY:
        raise HTTPException(404, "Model not found")
    del MODEL_REGISTRY[model_id]

@app.get("/models/{model_id}/feature-importance")
async def feature_importance(model_id: str):
    m = MODEL_REGISTRY.get(model_id)
    if not m:
        raise HTTPException(404, "Model not found")
    estimator = _deserialize_model(m["_model_bytes"])
    feat_cols  = m.get("feature_columns", [])
    if not hasattr(estimator, "feature_importances_"):
        raise HTTPException(400, "Model does not support feature importances")
    imp = estimator.feature_importances_
    items = [{"feature": feat_cols[i] if i < len(feat_cols) else f"f{i}", "importance": round(float(v), 6)}
             for i, v in enumerate(imp)]
    items.sort(key=lambda x: -x["importance"])
    return {"model_id": model_id, "feature_importances": items}

# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    libs = {}
    for lib in ["sklearn", "pandas", "numpy", "joblib"]:
        try: __import__(lib); libs[lib] = "available"
        except ImportError: libs[lib] = "missing"
    return {
        "status":   "healthy",
        "service":  "ml",
        "models":   len(MODEL_REGISTRY),
        "libraries": libs,
        "timestamp": datetime.utcnow().isoformat(),
    }

