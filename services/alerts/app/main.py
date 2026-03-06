"""
DataLink – Alerts Service
Full implementation: rule engine (threshold / rate-change / pattern / ML /
geo-entry / relation), full alert lifecycle, suppression, channels,
aggregation, statistics, bulk operations.
"""
from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="DataLink Alerts Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Enums (plain strings) ─────────────────────────────────────────────────────
SEVERITIES  = {"critical", "high", "medium", "low", "info"}
STATUSES    = {"open", "acknowledged", "resolved", "suppressed", "false_positive"}
CONDITIONS  = {"threshold", "rate_change", "pattern", "ml_anomaly", "geo_entry", "relation", "missing_data"}

# ── In-memory stores ──────────────────────────────────────────────────────────
RULES:        Dict[str, dict] = {}
ALERTS:       Dict[str, dict] = {}
CHANNELS:     Dict[str, dict] = {}     # notification channels
SUPPRESSION:  List[dict]      = []     # suppression windows
RATE_BUFFER:  Dict[str, list] = defaultdict(list)  # field -> [(ts, value)]

# ── Pydantic models ───────────────────────────────────────────────────────────
class RuleCreate(BaseModel):
    name:        str
    description: str = ""
    condition:   str = "threshold"
    parameters:  Dict[str, Any] = Field(default_factory=dict)
    severity:    str = "medium"
    enabled:     bool = True
    tags:        List[str] = Field(default_factory=list)
    channel_ids: List[str] = Field(default_factory=list)
    cooldown_minutes: int = 5          # minimum minutes between repeated triggers

class RuleUpdate(BaseModel):
    name:        Optional[str]  = None
    description: Optional[str]  = None
    enabled:     Optional[bool]  = None
    severity:    Optional[str]   = None
    parameters:  Optional[Dict[str, Any]] = None
    channel_ids: Optional[List[str]] = None
    cooldown_minutes: Optional[int]  = None

class AlertCreate(BaseModel):
    rule_id:    Optional[str]  = None
    title:      str
    description: str = ""
    severity:   str = "medium"
    entity_ids: List[str] = Field(default_factory=list)
    source:     str = "manual"
    metadata:   Dict[str, Any] = Field(default_factory=dict)

class AlertUpdate(BaseModel):
    status:      Optional[str]  = None
    assigned_to: Optional[str]  = None
    resolution:  Optional[str]  = None
    notes:       Optional[str]  = None

class ChannelCreate(BaseModel):
    name:     str
    type:     str  # webhook | email | slack | pagerduty | teams
    config:   Dict[str, Any] = Field(default_factory=dict)
    enabled:  bool = True

class SuppressionCreate(BaseModel):
    reason:     str
    rule_ids:   List[str] = Field(default_factory=list)  # empty = all rules
    tags:       List[str] = Field(default_factory=list)
    start_at:   Optional[datetime] = None
    end_at:     Optional[datetime] = None
    duration_minutes: Optional[int] = None

class BulkUpdate(BaseModel):
    alert_ids: List[str]
    status:    str

# ── Helpers ───────────────────────────────────────────────────────────────────
def _mk_alert(rule_id: Optional[str], title: str, desc: str, severity: str,
              source: str, entity_ids: List[str], metadata: dict) -> dict:
    now = datetime.utcnow().isoformat()
    return {
        "id":          str(uuid.uuid4()),
        "rule_id":     rule_id,
        "title":       title,
        "description": desc,
        "severity":    severity,
        "status":      "open",
        "entity_ids":  entity_ids,
        "source":      source,
        "metadata":    metadata,
        "assigned_to": None,
        "notes":       None,
        "resolution":  None,
        "resolved_at": None,
        "created_at":  now,
        "updated_at":  now,
    }

def _is_suppressed(rule: dict) -> bool:
    now = datetime.utcnow()
    for sup in SUPPRESSION:
        if sup.get("end_at") and datetime.fromisoformat(sup["end_at"]) < now:
            continue
        if sup.get("start_at") and datetime.fromisoformat(sup["start_at"]) > now:
            continue
        rule_ids = sup.get("rule_ids", [])
        sup_tags = sup.get("tags", [])
        if not rule_ids and not sup_tags:
            return True  # blanket suppression
        if rule.get("id") in rule_ids:
            return True
        if any(t in rule.get("tags", []) for t in sup_tags):
            return True
    return False

def _in_cooldown(rule: dict) -> bool:
    cooldown = rule.get("cooldown_minutes", 5)
    if cooldown <= 0:
        return False
    cutoff = datetime.utcnow() - timedelta(minutes=cooldown)
    for a in ALERTS.values():
        if a.get("rule_id") == rule["id"] and a.get("status") != "false_positive":
            created = datetime.fromisoformat(a["created_at"])
            if created > cutoff:
                return True
    return False

def _evaluate_condition(rule: dict, event: dict) -> bool:
    cond   = rule.get("condition", "threshold")
    params = rule.get("parameters", {})

    if cond == "threshold":
        field    = params.get("field", "value")
        operator = params.get("operator", "gt")
        thresh   = float(params.get("threshold", 0))
        try:
            val = float(event.get(field, 0))
        except (TypeError, ValueError):
            return False
        return {"gt": val > thresh, "lt": val < thresh,
                "gte": val >= thresh, "lte": val <= thresh,
                "eq": val == thresh, "neq": val != thresh}.get(operator, False)

    elif cond == "rate_change":
        field    = params.get("field", "value")
        pct      = float(params.get("pct_change", 20))
        window   = int(params.get("window_seconds", 60))
        try:
            val = float(event.get(field, 0))
        except (TypeError, ValueError):
            return False
        buf = RATE_BUFFER[field]
        now = datetime.utcnow().timestamp()
        buf.append((now, val))
        cutoff = now - window
        buf[:] = [(t, v) for t, v in buf if t >= cutoff]
        if len(buf) < 2:
            return False
        baseline = buf[0][1]
        if baseline == 0:
            return False
        change = abs((val - baseline) / baseline * 100)
        return change >= pct

    elif cond == "pattern":
        field   = params.get("field", "message")
        pattern = params.get("pattern", "")
        text    = str(event.get(field, ""))
        flags   = re.IGNORECASE if params.get("case_insensitive", True) else 0
        try:
            return bool(re.search(pattern, text, flags))
        except re.error:
            return False

    elif cond == "missing_data":
        field = params.get("field", "value")
        return field not in event or event[field] is None

    elif cond == "geo_entry":
        # expects event to have lat/lon and rule parameters to have zone polygon
        lat = event.get("lat") or event.get("latitude")
        lon = event.get("lon") or event.get("longitude")
        if lat is None or lon is None:
            return False
        zone = params.get("zone", {})
        polygon = zone.get("polygon", [])
        if not polygon:
            return False
        return _point_in_polygon(float(lat), float(lon), polygon)

    elif cond == "relation":
        # triggers when a new relation of a given type is detected
        rel_type = params.get("type", "")
        event_type = event.get("relation_type", event.get("type", ""))
        return rel_type.lower() in event_type.lower() if rel_type else True

    elif cond == "ml_anomaly":
        # expects event to have an "anomaly_score" or "is_anomaly" field
        score_field = params.get("score_field", "anomaly_score")
        threshold   = float(params.get("threshold", 0.5))
        score = event.get(score_field, event.get("is_anomaly", 0))
        return float(score) >= threshold

    return False

def _point_in_polygon(lat: float, lon: float, polygon: list) -> bool:
    """Ray-casting point-in-polygon."""
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside

async def _dispatch(alert: dict):
    rule = RULES.get(alert.get("rule_id", ""), {})
    for cid in rule.get("channel_ids", []):
        ch = CHANNELS.get(cid)
        if not ch or not ch.get("enabled"):
            continue
        if ch["type"] == "webhook":
            try:
                import httpx
                async with httpx.AsyncClient(timeout=5) as client:
                    await client.post(ch["config"].get("url", ""), json=alert)
            except Exception:
                pass

# ── Rules CRUD ────────────────────────────────────────────────────────────────
@app.post("/rules", status_code=201)
async def create_rule(body: RuleCreate):
    if body.condition not in CONDITIONS:
        raise HTTPException(400, f"Unknown condition. Valid: {sorted(CONDITIONS)}")
    if body.severity not in SEVERITIES:
        raise HTTPException(400, f"Unknown severity. Valid: {sorted(SEVERITIES)}")
    rid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    rule = {"id": rid, **body.model_dump(), "created_at": now, "updated_at": now}
    RULES[rid] = rule
    return rule

@app.get("/rules")
async def list_rules(enabled: Optional[bool] = None, tag: Optional[str] = None,
                     limit: int = Query(100, ge=1, le=500), offset: int = 0):
    items = list(RULES.values())
    if enabled is not None: items = [r for r in items if r["enabled"] == enabled]
    if tag: items = [r for r in items if tag in r.get("tags", [])]
    items.sort(key=lambda r: r["created_at"], reverse=True)
    return {"rules": items[offset:offset + limit], "total": len(items)}

@app.get("/rules/{rule_id}")
async def get_rule(rule_id: str):
    r = RULES.get(rule_id)
    if not r: raise HTTPException(404, "Rule not found")
    return r

@app.patch("/rules/{rule_id}")
async def update_rule(rule_id: str, body: RuleUpdate):
    r = RULES.get(rule_id)
    if not r: raise HTTPException(404, "Rule not found")
    for k, v in body.model_dump(exclude_none=True).items():
        r[k] = v
    r["updated_at"] = datetime.utcnow().isoformat()
    return r

@app.delete("/rules/{rule_id}", status_code=204)
async def delete_rule(rule_id: str):
    if rule_id not in RULES: raise HTTPException(404, "Rule not found")
    del RULES[rule_id]

# ── Alerts CRUD ───────────────────────────────────────────────────────────────
@app.post("/alerts", status_code=201)
async def create_alert(body: AlertCreate, background: BackgroundTasks):
    if body.severity not in SEVERITIES:
        raise HTTPException(400, f"Unknown severity. Valid: {sorted(SEVERITIES)}")
    a = _mk_alert(body.rule_id, body.title, body.description, body.severity,
                  body.source, body.entity_ids, body.metadata)
    ALERTS[a["id"]] = a
    background.add_task(_dispatch, a)
    return a

@app.get("/alerts")
async def list_alerts(status: Optional[str] = None, severity: Optional[str] = None,
                      rule_id: Optional[str] = None, entity_id: Optional[str] = None,
                      since: Optional[datetime] = None,
                      limit: int = Query(50, ge=1, le=500), offset: int = 0):
    items = list(ALERTS.values())
    if status:    items = [a for a in items if a["status"] == status]
    if severity:  items = [a for a in items if a["severity"] == severity]
    if rule_id:   items = [a for a in items if a["rule_id"] == rule_id]
    if entity_id: items = [a for a in items if entity_id in a.get("entity_ids", [])]
    if since:     items = [a for a in items if datetime.fromisoformat(a["created_at"]) >= since]
    items.sort(key=lambda a: a["created_at"], reverse=True)
    return {"alerts": items[offset:offset + limit], "total": len(items)}

@app.get("/alerts/{alert_id}")
async def get_alert(alert_id: str):
    a = ALERTS.get(alert_id)
    if not a: raise HTTPException(404, "Alert not found")
    return a

@app.patch("/alerts/{alert_id}")
async def update_alert(alert_id: str, body: AlertUpdate):
    a = ALERTS.get(alert_id)
    if not a: raise HTTPException(404, "Alert not found")
    if body.status:
        if body.status not in STATUSES:
            raise HTTPException(400, f"Unknown status. Valid: {sorted(STATUSES)}")
        a["status"] = body.status
        if body.status == "resolved": a["resolved_at"] = datetime.utcnow().isoformat()
    for field in ("assigned_to", "resolution", "notes"):
        val = getattr(body, field, None)
        if val is not None: a[field] = val
    a["updated_at"] = datetime.utcnow().isoformat()
    return a

@app.delete("/alerts/{alert_id}", status_code=204)
async def delete_alert(alert_id: str):
    if alert_id not in ALERTS: raise HTTPException(404, "Alert not found")
    del ALERTS[alert_id]

@app.post("/alerts/bulk-update")
async def bulk_update(body: BulkUpdate):
    if body.status not in STATUSES:
        raise HTTPException(400, f"Unknown status. Valid: {sorted(STATUSES)}")
    updated = []
    now = datetime.utcnow().isoformat()
    for aid in body.alert_ids:
        a = ALERTS.get(aid)
        if a:
            a["status"] = body.status
            a["updated_at"] = now
            if body.status == "resolved": a["resolved_at"] = now
            updated.append(aid)
    return {"updated": len(updated), "not_found": len(body.alert_ids) - len(updated)}

# ── Event Evaluation ──────────────────────────────────────────────────────────
@app.post("/evaluate")
async def evaluate_event(event: Dict[str, Any], background: BackgroundTasks):
    triggered = []
    for rule in RULES.values():
        if not rule.get("enabled", True):
            continue
        if _is_suppressed(rule):
            continue
        if _in_cooldown(rule):
            continue
        if _evaluate_condition(rule, event):
            a = _mk_alert(
                rule_id=rule["id"],
                title=f"Rule triggered: {rule['name']}",
                desc=rule.get("description", ""),
                severity=rule.get("severity", "medium"),
                source="engine",
                entity_ids=event.get("entity_ids", []),
                metadata={"event": event, "rule": rule["name"]},
            )
            ALERTS[a["id"]] = a
            background.add_task(_dispatch, a)
            triggered.append({"alert_id": a["id"], "rule_id": rule["id"], "rule_name": rule["name"]})
    return {"triggered": len(triggered), "rules_evaluated": len(RULES), "details": triggered}

# ── Suppression ───────────────────────────────────────────────────────────────
@app.post("/suppressions", status_code=201)
async def create_suppression(body: SuppressionCreate):
    sid = str(uuid.uuid4())
    now_ts = datetime.utcnow()
    end_at = body.end_at
    if body.duration_minutes and not end_at:
        end_at = now_ts + timedelta(minutes=body.duration_minutes)
    entry = {
        "id":       sid,
        "reason":   body.reason,
        "rule_ids": body.rule_ids,
        "tags":     body.tags,
        "start_at": (body.start_at or now_ts).isoformat(),
        "end_at":   end_at.isoformat() if end_at else None,
        "created_at": now_ts.isoformat(),
    }
    SUPPRESSION.append(entry)
    return entry

@app.get("/suppressions")
async def list_suppressions(active_only: bool = False):
    items = SUPPRESSION
    if active_only:
        now = datetime.utcnow()
        items = [s for s in items if not s.get("end_at") or datetime.fromisoformat(s["end_at"]) > now]
    return {"suppressions": items, "total": len(items)}

@app.delete("/suppressions/{sup_id}", status_code=204)
async def delete_suppression(sup_id: str):
    global SUPPRESSION
    before = len(SUPPRESSION)
    SUPPRESSION = [s for s in SUPPRESSION if s["id"] != sup_id]
    if len(SUPPRESSION) == before:
        raise HTTPException(404, "Suppression not found")

# ── Channels ──────────────────────────────────────────────────────────────────
@app.post("/channels", status_code=201)
async def create_channel(body: ChannelCreate):
    cid = str(uuid.uuid4())
    ch = {"id": cid, **body.model_dump(), "created_at": datetime.utcnow().isoformat()}
    CHANNELS[cid] = ch
    return ch

@app.get("/channels")
async def list_channels():
    return {"channels": list(CHANNELS.values()), "total": len(CHANNELS)}

@app.delete("/channels/{channel_id}", status_code=204)
async def delete_channel(channel_id: str):
    if channel_id not in CHANNELS: raise HTTPException(404, "Channel not found")
    del CHANNELS[channel_id]

# ── Statistics ────────────────────────────────────────────────────────────────
@app.get("/stats")
async def alert_stats():
    by_status:   Dict[str, int] = defaultdict(int)
    by_severity: Dict[str, int] = defaultdict(int)
    by_rule:     Dict[str, int] = defaultdict(int)
    by_hour:     Dict[str, int] = defaultdict(int)
    for a in ALERTS.values():
        by_status[a["status"]]     += 1
        by_severity[a["severity"]] += 1
        if a.get("rule_id"): by_rule[a["rule_id"]] += 1
        hour = a["created_at"][:13]
        by_hour[hour] += 1

    top_rules = sorted(by_rule.items(), key=lambda x: -x[1])[:5]
    timeline  = [{"hour": h, "count": c} for h, c in sorted(by_hour.items())]
    return {
        "total":       len(ALERTS),
        "by_status":   dict(by_status),
        "by_severity": dict(by_severity),
        "top_rules":   [{"rule_id": r, "count": c, "name": RULES.get(r, {}).get("name", "?")} for r, c in top_rules],
        "hourly_timeline": timeline[-24:],
        "rules":       len(RULES),
        "channels":    len(CHANNELS),
    }

# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {
        "status":      "healthy",
        "service":     "alerts",
        "rules":       len(RULES),
        "alerts":      len(ALERTS),
        "channels":    len(CHANNELS),
        "suppressions": len(SUPPRESSION),
        "timestamp":   datetime.utcnow().isoformat(),
    }

