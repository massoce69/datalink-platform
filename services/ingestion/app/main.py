"""
DataLink — Data Ingestion Service
Handles multi-source ingestion: REST connectors, file uploads, streaming, scheduled sync.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

import structlog
from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from prometheus_fastapi_instrumentator import Instrumentator

load_dotenv()

log = structlog.get_logger()

app = FastAPI(
    title="DataLink Ingestion Service",
    description="Multi-source data ingestion: REST, file, stream, scheduled batch",
    version="1.0.0",
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)


# ── Models ────────────────────────────────────────────────────────────────────

class SourceType(str, Enum):
    REST_API   = "rest_api"
    DATABASE   = "database"
    CSV        = "csv"
    JSON_FILE  = "json_file"
    KAFKA      = "kafka"
    IOT_STREAM = "iot_stream"
    GEO_DATA   = "geo_data"
    DOCUMENT   = "document"
    PUBLIC_DS  = "public_dataset"

class ConnectorConfig(BaseModel):
    name: str = Field(..., description="Human-readable connector name")
    source_type: SourceType
    connection_url: Optional[str] = None
    credentials: Optional[Dict[str, str]] = Field(default_factory=dict)
    schedule_cron: Optional[str] = None  # e.g. "0 */6 * * *"
    transform_rules: Optional[Dict[str, Any]] = Field(default_factory=dict)
    enabled: bool = True

class IngestionJob(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    connector_id: str
    status: str = "pending"
    records_processed: int = 0
    errors: List[str] = Field(default_factory=list)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

class IngestionRecord(BaseModel):
    source_id: str
    source_type: SourceType
    raw_data: Dict[str, Any]
    normalised_data: Optional[Dict[str, Any]] = None
    entity_type: Optional[str] = None
    ingested_at: datetime = Field(default_factory=datetime.utcnow)
    schema_version: str = "1.0"

# In-memory store (replace with MongoDB/PostgreSQL in production)
connectors: Dict[str, ConnectorConfig] = {}
jobs: Dict[str, IngestionJob] = {}


# ── Connectors ────────────────────────────────────────────────────────────────

@app.post("/connectors", response_model=dict, status_code=201)
async def create_connector(cfg: ConnectorConfig):
    cid = str(uuid.uuid4())
    connectors[cid] = cfg
    log.info("connector_created", id=cid, name=cfg.name, type=cfg.source_type)
    return {"id": cid, **cfg.model_dump()}

@app.get("/connectors")
async def list_connectors():
    return [{"id": k, **v.model_dump()} for k, v in connectors.items()]

@app.get("/connectors/{connector_id}")
async def get_connector(connector_id: str):
    cfg = connectors.get(connector_id)
    if not cfg:
        raise HTTPException(404, "Connector not found")
    return {"id": connector_id, **cfg.model_dump()}

@app.delete("/connectors/{connector_id}", status_code=204)
async def delete_connector(connector_id: str):
    if connector_id not in connectors:
        raise HTTPException(404, "Connector not found")
    del connectors[connector_id]


# ── Ingestion Jobs ────────────────────────────────────────────────────────────

@app.post("/jobs", response_model=IngestionJob, status_code=202)
async def trigger_job(connector_id: str, background: BackgroundTasks):
    if connector_id not in connectors:
        raise HTTPException(404, "Connector not found")
    job = IngestionJob(connector_id=connector_id, status="running", started_at=datetime.utcnow())
    jobs[job.id] = job
    background.add_task(_run_job, job.id)
    return job

@app.get("/jobs")
async def list_jobs(connector_id: Optional[str] = None):
    result = list(jobs.values())
    if connector_id:
        result = [j for j in result if j.connector_id == connector_id]
    return result

@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


# ── File Upload ───────────────────────────────────────────────────────────────

@app.post("/upload")
async def upload_file(file: UploadFile = File(...), entity_type: str = "unknown"):
    content = await file.read()
    records = []

    if file.filename and file.filename.endswith(".csv"):
        import csv, io
        reader = csv.DictReader(io.StringIO(content.decode()))
        records = [dict(row) for row in reader]
    elif file.filename and file.filename.endswith(".json"):
        data = json.loads(content)
        records = data if isinstance(data, list) else [data]
    else:
        raise HTTPException(400, "Only CSV and JSON files are supported")

    processed = [
        IngestionRecord(
            source_id=str(uuid.uuid4()),
            source_type=SourceType.JSON_FILE,
            raw_data=r,
            entity_type=entity_type,
        )
        for r in records
    ]
    log.info("file_uploaded", filename=file.filename, records=len(processed))
    return {"filename": file.filename, "records_ingested": len(processed), "entity_type": entity_type}


# ── Stream Endpoint ───────────────────────────────────────────────────────────

@app.post("/stream")
async def ingest_stream(records: List[Dict[str, Any]], source_id: str, entity_type: str = "event"):
    ingested = []
    for r in records:
        rec = IngestionRecord(
            source_id=source_id,
            source_type=SourceType.IOT_STREAM,
            raw_data=r,
            entity_type=entity_type,
        )
        ingested.append(rec.model_dump())
    log.info("stream_ingested", source_id=source_id, count=len(ingested))
    return {"ingested": len(ingested), "source_id": source_id}


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "healthy", "service": "ingestion", "connectors": len(connectors), "jobs": len(jobs)}


# ── Background task ───────────────────────────────────────────────────────────

async def _run_job(job_id: str):
    job = jobs[job_id]
    try:
        await asyncio.sleep(0.5)  # Simulate ingestion
        job.records_processed = 100
        job.status = "completed"
        job.completed_at = datetime.utcnow()
        log.info("job_completed", job_id=job_id)
    except Exception as exc:
        job.status = "failed"
        job.errors.append(str(exc))
        log.error("job_failed", job_id=job_id, error=str(exc))
