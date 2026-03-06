"""
DataLink — Export Service
Generate PDF reports, CSV exports, and JSON data packages.
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

load_dotenv()
log = structlog.get_logger()

app = FastAPI(title="DataLink Export Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)


class ExportRequest(BaseModel):
    data:     List[Dict[str, Any]]
    format:   str = "csv"   # csv | json | ndjson
    filename: str = "export"
    columns:  Optional[List[str]] = None


@app.post("/export")
async def export_data(req: ExportRequest):
    data = req.data
    if req.columns:
        data = [{k: row.get(k) for k in req.columns} for row in data]

    if req.format == "csv":
        if not data:
            raise HTTPException(400, "No data to export")
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(data[0].keys()))
        writer.writeheader()
        writer.writerows(data)
        buf.seek(0)
        return StreamingResponse(
            io.BytesIO(buf.read().encode()),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{req.filename}.csv"'},
        )

    elif req.format == "json":
        payload = json.dumps(data, default=str, indent=2).encode()
        return StreamingResponse(
            io.BytesIO(payload),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{req.filename}.json"'},
        )

    elif req.format == "ndjson":
        lines = "\n".join(json.dumps(row, default=str) for row in data).encode()
        return StreamingResponse(
            io.BytesIO(lines),
            media_type="application/x-ndjson",
            headers={"Content-Disposition": f'attachment; filename="{req.filename}.ndjson"'},
        )

    raise HTTPException(400, f"Unsupported format: {req.format}")


@app.get("/health")
def health():
    return {"status": "healthy", "service": "export"}
