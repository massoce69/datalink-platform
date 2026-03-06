"""
DataLink — ML / AI Service
Machine learning: classification, clustering, NLP preprocessing, model registry.
"""
from __future__ import annotations

import io
import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from sklearn.ensemble import (IsolationForest, RandomForestClassifier,
                               GradientBoostingClassifier)
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler

load_dotenv()
log = structlog.get_logger()

app = FastAPI(title="DataLink ML Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)

# In-memory model registry (use MLflow/S3 in production)
model_registry: Dict[str, Dict[str, Any]] = {}


# ── Models ────────────────────────────────────────────────────────────────────

class TrainRequest(BaseModel):
    data: List[Dict[str, Any]]
    feature_columns: List[str]
    label_column: str
    algorithm: str = "random_forest"  # random_forest | logistic_regression | gradient_boosting
    model_name: str = "model"
    test_size: float = 0.2

class PredictRequest(BaseModel):
    model_id: str
    data: List[Dict[str, Any]]

class AnomalyRequest(BaseModel):
    data: List[Dict[str, Any]]
    columns: List[str]
    contamination: float = 0.05

class NLPRequest(BaseModel):
    texts: List[str]
    task: str = "classify"  # classify | extract_keywords | vectorize


# ── Training ──────────────────────────────────────────────────────────────────

@app.post("/train", status_code=201)
async def train_model(req: TrainRequest):
    df = pd.DataFrame(req.data)[req.feature_columns + [req.label_column]].dropna()
    X = df[req.feature_columns].select_dtypes(include="number").fillna(0)
    y = LabelEncoder().fit_transform(df[req.label_column])

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=req.test_size, random_state=42)

    algo_map = {
        "random_forest":        RandomForestClassifier(n_estimators=100, random_state=42),
        "logistic_regression":  LogisticRegression(max_iter=500),
        "gradient_boosting":    GradientBoostingClassifier(random_state=42),
    }
    clf = algo_map.get(req.algorithm)
    if not clf:
        raise HTTPException(400, f"Unknown algorithm: {req.algorithm}")

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    clf.fit(X_train_s, y_train)
    report = classification_report(y_test, clf.predict(X_test_s), output_dict=True)

    model_id = str(uuid.uuid4())
    model_registry[model_id] = {
        "id": model_id,
        "name": req.model_name,
        "algorithm": req.algorithm,
        "features": req.feature_columns,
        "label": req.label_column,
        "model": clf,
        "scaler": scaler,
        "trained_at": datetime.utcnow().isoformat(),
        "samples": len(df),
        "metrics": report,
    }
    log.info("model_trained", id=model_id, algorithm=req.algorithm, accuracy=report.get("accuracy", 0))
    return {
        "model_id": model_id,
        "name": req.model_name,
        "algorithm": req.algorithm,
        "samples": len(df),
        "metrics": {"accuracy": report.get("accuracy", 0), "report": report},
    }


# ── Inference ─────────────────────────────────────────────────────────────────

@app.post("/predict")
async def predict(req: PredictRequest):
    entry = model_registry.get(req.model_id)
    if not entry:
        raise HTTPException(404, "Model not found")

    df = pd.DataFrame(req.data)[entry["features"]].fillna(0)
    X  = entry["scaler"].transform(df.values)
    predictions = entry["model"].predict(X).tolist()
    probas_raw  = getattr(entry["model"], "predict_proba", None)
    probas = probas_raw(X).tolist() if probas_raw else None
    return {"model_id": req.model_id, "predictions": predictions, "probabilities": probas}


# ── Anomaly Detection ─────────────────────────────────────────────────────────

@app.post("/anomalies")
async def detect_anomalies(req: AnomalyRequest):
    df = pd.DataFrame(req.data)[req.columns].dropna()
    scaler = StandardScaler()
    X = scaler.fit_transform(df.values)

    iso = IsolationForest(contamination=req.contamination, random_state=42)
    labels = iso.fit_predict(X)  # -1 = anomaly, 1 = normal
    anomaly_idx = list(np.where(labels == -1)[0])

    return {
        "total":     len(df),
        "anomalies": len(anomaly_idx),
        "indices":   anomaly_idx,
        "rows":      df.iloc[anomaly_idx].to_dict(orient="records"),
    }


# ── NLP ───────────────────────────────────────────────────────────────────────

@app.post("/nlp/keywords")
async def extract_keywords(req: NLPRequest):
    vectorizer = TfidfVectorizer(max_features=50, stop_words="english")
    try:
        matrix = vectorizer.fit_transform(req.texts)
    except ValueError:
        return {"keywords": []}
    feature_names = vectorizer.get_feature_names_out()
    scores = np.asarray(matrix.mean(axis=0)).flatten()
    top = sorted(zip(feature_names, scores), key=lambda x: -x[1])[:20]
    return {"keywords": [{"word": w, "score": float(s)} for w, s in top]}

@app.post("/nlp/vectorize")
async def vectorize_texts(req: NLPRequest):
    vectorizer = TfidfVectorizer(max_features=100, stop_words="english")
    matrix = vectorizer.fit_transform(req.texts)
    return {"vectors": matrix.toarray().tolist(), "features": vectorizer.get_feature_names_out().tolist()}


# ── Model Registry ────────────────────────────────────────────────────────────

@app.get("/models")
async def list_models():
    return [
        {k: v for k, v in m.items() if k not in ("model", "scaler")}
        for m in model_registry.values()
    ]

@app.get("/models/{model_id}")
async def get_model_info(model_id: str):
    entry = model_registry.get(model_id)
    if not entry:
        raise HTTPException(404, "Model not found")
    return {k: v for k, v in entry.items() if k not in ("model", "scaler")}

@app.delete("/models/{model_id}", status_code=204)
async def delete_model(model_id: str):
    if model_id not in model_registry:
        raise HTTPException(404, "Model not found")
    del model_registry[model_id]


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "healthy", "service": "ml", "models_loaded": len(model_registry)}
