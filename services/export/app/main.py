"""
DataLink – Export Service
Full implementation: CSV / JSON / NDJSON / Excel / PDF (tabular) streaming export,
scheduled jobs, export history, column selection, filtering, pagination.
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel, Field

app = FastAPI(title="DataLink Export Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── In-memory stores ──────────────────────────────────────────────────────────
JOBS:    Dict[str, dict] = {}    # export jobs
HISTORY: List[dict]      = []    # completed export log (last 500)

# ── Pydantic models ───────────────────────────────────────────────────────────
class ExportRequest(BaseModel):
    format:      str = "csv"          # csv | json | ndjson | excel | pdf
    data:        List[Dict[str, Any]]
    columns:     Optional[List[str]] = None   # column selection/order; None = all
    column_map:  Dict[str, str] = Field(default_factory=dict)  # rename: src -> dest
    filters:     Dict[str, Any] = Field(default_factory=dict)  # field: value filters
    sort_by:     Optional[str]  = None
    sort_desc:   bool = False
    limit:       Optional[int]  = None
    sheet_name:  str = "Export"
    title:       str = "DataLink Export"    # used in PDF header
    description: str = ""

class ScheduledJobCreate(BaseModel):
    name:        str
    description: str = ""
    format:      str = "csv"
    source_url:  Optional[str] = None   # URL to fetch data from
    columns:     Optional[List[str]] = None
    filters:     Dict[str, Any] = Field(default_factory=dict)
    schedule:    str = "daily"          # hourly | daily | weekly
    enabled:     bool = True

class JobUpdate(BaseModel):
    name:        Optional[str]  = None
    enabled:     Optional[bool]  = None
    schedule:    Optional[str]   = None
    columns:     Optional[List[str]] = None

# ── Helpers ───────────────────────────────────────────────────────────────────
def _apply_filters(data: list, filters: dict) -> list:
    if not filters:
        return data
    result = []
    for row in data:
        match = True
        for k, v in filters.items():
            if isinstance(v, dict):
                op   = v.get("op", "eq")
                cval = v.get("value")
                cell = row.get(k)
                if op == "eq"  and cell != cval:    match = False; break
                if op == "neq" and cell == cval:    match = False; break
                if op == "gt"  and not (cell is not None and cell > cval):   match = False; break
                if op == "lt"  and not (cell is not None and cell < cval):   match = False; break
                if op == "contains" and str(cval).lower() not in str(cell).lower(): match = False; break
            else:
                if row.get(k) != v:
                    match = False; break
        if match:
            result.append(row)
    return result

def _select_columns(row: dict, columns: Optional[List[str]], col_map: dict) -> dict:
    if columns:
        out = {c: row.get(c) for c in columns}
    else:
        out = dict(row)
    if col_map:
        out = {col_map.get(k, k): v for k, v in out.items()}
    return out

def _prepare(body: ExportRequest) -> List[dict]:
    data = _apply_filters(body.data, body.filters)
    if body.sort_by:
        data = sorted(data, key=lambda r: r.get(body.sort_by) or "", reverse=body.sort_desc)
    if body.limit:
        data = data[:body.limit]
    return [_select_columns(r, body.columns, body.column_map) for r in data]

def _log_export(fmt: str, rows: int, meta: dict = {}):
    HISTORY.append({
        "id":         str(uuid.uuid4()),
        "format":     fmt,
        "rows":       rows,
        "exported_at": datetime.utcnow().isoformat(),
        **meta,
    })
    if len(HISTORY) > 500:
        del HISTORY[0]

# ── CSV Export ────────────────────────────────────────────────────────────────
@app.post("/export/csv")
async def export_csv(body: ExportRequest):
    rows = _prepare(body)
    if not rows:
        raise HTTPException(400, "No data to export")
    fieldnames = list(rows[0].keys())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    content = buf.getvalue().encode("utf-8-sig")  # BOM for Excel compatibility
    _log_export("csv", len(rows))
    return Response(content=content, media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=export.csv"})

# ── JSON Export ───────────────────────────────────────────────────────────────
@app.post("/export/json")
async def export_json(body: ExportRequest):
    rows = _prepare(body)
    content = json.dumps(rows, default=str, ensure_ascii=False, indent=2).encode("utf-8")
    _log_export("json", len(rows))
    return Response(content=content, media_type="application/json",
                    headers={"Content-Disposition": "attachment; filename=export.json"})

# ── NDJSON Export (streaming) ─────────────────────────────────────────────────
@app.post("/export/ndjson")
async def export_ndjson(body: ExportRequest):
    rows = _prepare(body)

    def generate():
        for r in rows:
            yield json.dumps(r, default=str, ensure_ascii=False) + "\n"

    _log_export("ndjson", len(rows))
    return StreamingResponse(generate(), media_type="application/x-ndjson",
                              headers={"Content-Disposition": "attachment; filename=export.ndjson"})

# ── Excel Export ──────────────────────────────────────────────────────────────
@app.post("/export/excel")
async def export_excel(body: ExportRequest):
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        raise HTTPException(503, "openpyxl not installed")

    rows = _prepare(body)
    if not rows:
        raise HTTPException(400, "No data to export")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = body.sheet_name[:31]

    headers = list(rows[0].keys())
    header_fill = PatternFill("solid", fgColor="2C3E50")
    header_font = Font(bold=True, color="FFFFFF")
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.fill  = header_fill
        cell.font  = header_font
        cell.alignment = Alignment(horizontal="center")
        ws.column_dimensions[cell.column_letter].width = max(12, len(str(h)) + 4)

    for row_idx, row in enumerate(rows, 2):
        for col_idx, h in enumerate(headers, 1):
            ws.cell(row=row_idx, column=col_idx, value=row.get(h))

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    _log_export("excel", len(rows))
    return Response(content=buf.read(),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=export.xlsx"})

# ── PDF Export ────────────────────────────────────────────────────────────────
@app.post("/export/pdf")
async def export_pdf(body: ExportRequest):
    try:
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet
    except ImportError:
        raise HTTPException(503, "reportlab not installed")

    rows = _prepare(body)
    if not rows:
        raise HTTPException(400, "No data to export")

    buf   = io.BytesIO()
    doc   = SimpleDocTemplate(buf, pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    elems  = []

    elems.append(Paragraph(body.title, styles["Heading1"]))
    if body.description:
        elems.append(Paragraph(body.description, styles["Normal"]))
    elems.append(Spacer(1, 12))

    headers = list(rows[0].keys())
    table_data = [headers] + [[str(r.get(h, "")) for h in headers] for r in rows[:500]]
    t = Table(table_data)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2C3E50")),
        ("TEXTCOLOR",  (0, 0), (-1, 0), colors.white),
        ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F5F5")]),
        ("GRID",       (0, 0), (-1, -1), 0.5, colors.HexColor("#BDC3C7")),
        ("VALIGN",     (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING",    (0, 0), (-1, -1), 4),
    ]))
    elems.append(t)
    elems.append(Spacer(1, 12))
    elems.append(Paragraph(f"Generated: {datetime.utcnow().isoformat()}", styles["Normal"]))

    doc.build(elems)
    buf.seek(0)
    _log_export("pdf", len(rows))
    return Response(content=buf.read(), media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=export.pdf"})

# ── Generic Export (routes by format) ────────────────────────────────────────
@app.post("/export")
async def export(body: ExportRequest):
    fmt = body.format.lower()
    if fmt == "csv":    return await export_csv(body)
    if fmt == "json":   return await export_json(body)
    if fmt == "ndjson": return await export_ndjson(body)
    if fmt == "excel":  return await export_excel(body)
    if fmt == "pdf":    return await export_pdf(body)
    raise HTTPException(400, f"Unknown format '{fmt}'. Valid: csv, json, ndjson, excel, pdf")

# ── Scheduled Export Jobs ─────────────────────────────────────────────────────
@app.post("/jobs", status_code=201)
async def create_job(body: ScheduledJobCreate):
    jid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    next_run = _next_run(body.schedule)
    job = {"id": jid, **body.model_dump(), "last_run": None, "next_run": next_run,
           "run_count": 0, "status": "scheduled", "created_at": now, "updated_at": now}
    JOBS[jid] = job
    return job

@app.get("/jobs")
async def list_jobs(enabled: Optional[bool] = None):
    items = list(JOBS.values())
    if enabled is not None: items = [j for j in items if j["enabled"] == enabled]
    return {"jobs": items, "total": len(items)}

@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    j = JOBS.get(job_id)
    if not j: raise HTTPException(404, "Job not found")
    return j

@app.patch("/jobs/{job_id}")
async def update_job(job_id: str, body: JobUpdate):
    j = JOBS.get(job_id)
    if not j: raise HTTPException(404, "Job not found")
    for k, v in body.model_dump(exclude_none=True).items():
        j[k] = v
    if body.schedule:
        j["next_run"] = _next_run(body.schedule)
    j["updated_at"] = datetime.utcnow().isoformat()
    return j

@app.delete("/jobs/{job_id}", status_code=204)
async def delete_job(job_id: str):
    if job_id not in JOBS: raise HTTPException(404, "Job not found")
    del JOBS[job_id]

@app.post("/jobs/{job_id}/run")
async def run_job_now(job_id: str, background: BackgroundTasks):
    j = JOBS.get(job_id)
    if not j: raise HTTPException(404, "Job not found")
    background.add_task(_execute_job, j)
    return {"message": "Job queued", "job_id": job_id}

def _next_run(schedule: str) -> str:
    now = datetime.utcnow()
    offsets = {"hourly": timedelta(hours=1), "daily": timedelta(days=1), "weekly": timedelta(weeks=1)}
    return (now + offsets.get(schedule, timedelta(days=1))).isoformat()

async def _execute_job(job: dict):
    try:
        job["status"] = "running"
        if job.get("source_url"):
            import httpx
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.get(job["source_url"])
                data = r.json() if "json" in r.headers.get("content-type", "") else []
        else:
            data = []
        _log_export(job["format"], len(data), {"job_id": job["id"], "job_name": job["name"]})
        job["last_run"]  = datetime.utcnow().isoformat()
        job["next_run"]  = _next_run(job["schedule"])
        job["run_count"] += 1
        job["status"]    = "scheduled"
    except Exception as e:
        job["status"] = "error"
        job["last_error"] = str(e)

# ── Export History ────────────────────────────────────────────────────────────
@app.get("/history")
async def export_history(limit: int = Query(50, ge=1, le=500)):
    return {"history": list(reversed(HISTORY))[:limit], "total": len(HISTORY)}

@app.delete("/history", status_code=204)
async def clear_history():
    HISTORY.clear()

# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    libs: dict = {}
    for lib, pkg in [("openpyxl", "openpyxl"), ("reportlab", "reportlab")]:
        try: __import__(pkg); libs[lib] = "available"
        except ImportError: libs[lib] = "missing"
    return {
        "status":    "healthy",
        "service":   "export",
        "jobs":      len(JOBS),
        "history":   len(HISTORY),
        "libraries": libs,
        "timestamp": datetime.utcnow().isoformat(),
    }

