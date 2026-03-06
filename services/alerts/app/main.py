"""
DataLink — Alerts Service
Real-time rule-based alerts, anomaly alerts, threshold monitoring and notification dispatch.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

load_dotenv()
log = structlog.get_logger()

app = FastAPI(title="DataLink Alerts Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)

# ── Enums ──────────────────────────────────────────────────────────────────────

class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH     = "high"
    MEDIUM   = "medium"
    LOW      = "low"
    INFO     = "info"

class AlertStatus(str, Enum):
    OPEN       = "open"
    ACKD       = "acknowledged"
    RESOLVED   = "resolved"
    SUPPRESSED = "suppressed"

class RuleCondition(str, Enum):
    THRESHOLD   = "threshold"      # value > X
    RATE_CHANGE = "rate_change"    # % change
    PATTERN     = "pattern"        # regex match
    ML_ANOMALY  = "ml_anomaly"     # ML model score
    GEO_ENTRY   = "geo_entry"      # entity entered zone
    RELATION     = "relation"      # new graph relation

# ── Models ────────────────────────────────────────────────────────────────────

class AlertRule(BaseModel):
    name:        str
    description: str = ""
    condition:   RuleCondition
    parameters:  Dict[str, Any] = Field(default_factory=dict)
    severity:    Severity = Severity.MEDIUM
    enabled:     bool = True
    tags:        List[str] = Field(default_factory=list)

class Alert(BaseModel):
    id:          str = Field(default_factory=lambda: str(uuid.uuid4()))
    rule_id:     Optional[str] = None
    title:       str
    description: str = ""
    severity:    Severity = Severity.MEDIUM
    status:      AlertStatus = AlertStatus.OPEN
    entity_ids:  List[str]     = Field(default_factory=list)
    source:      str = "system"
    metadata:    Dict[str, Any] = Field(default_factory=dict)
    created_at:  datetime       = Field(default_factory=datetime.utcnow)
    updated_at:  datetime       = Field(default_factory=datetime.utcnow)
    resolved_at: Optional[datetime] = None
    assigned_to: Optional[str]  = None

class AlertUpdate(BaseModel):
    status:      Optional[AlertStatus] = None
    assigned_to: Optional[str]         = None
    notes:       Optional[str]         = None

# In-memory stores
rules: Dict[str, AlertRule] = {}
alerts: Dict[str, Alert]    = {}

# ── Rules CRUD ────────────────────────────────────────────────────────────────

@app.post("/rules", status_code=201)
async def create_rule(rule: AlertRule):
    rid = str(uuid.uuid4())
    rules[rid] = rule
    log.info("rule_created", id=rid, name=rule.name)
    return {"id": rid, **rule.model_dump()}

@app.get("/rules")
async def list_rules(enabled: Optional[bool] = None):
    result = [{"id": k, **v.model_dump()} for k, v in rules.items()]
    if enabled is not None:
        result = [r for r in result if r["enabled"] == enabled]
    return result

@app.get("/rules/{rule_id}")
async def get_rule(rule_id: str):
    r = rules.get(rule_id)
    if not r: raise HTTPException(404, "Rule not found")
    return {"id": rule_id, **r.model_dump()}

@app.put("/rules/{rule_id}")
async def update_rule(rule_id: str, rule: AlertRule):
    if rule_id not in rules: raise HTTPException(404, "Rule not found")
    rules[rule_id] = rule
    return {"id": rule_id, **rule.model_dump()}

@app.delete("/rules/{rule_id}", status_code=204)
async def delete_rule(rule_id: str):
    if rule_id not in rules: raise HTTPException(404, "Rule not found")
    del rules[rule_id]

# ── Alerts CRUD ───────────────────────────────────────────────────────────────

@app.post("/alerts", status_code=201)
async def create_alert(alert: Alert, background: BackgroundTasks):
    alerts[alert.id] = alert
    background.add_task(_dispatch_alert, alert)
    log.info("alert_created", id=alert.id, severity=alert.severity, title=alert.title)
    return alert

@app.get("/alerts")
async def list_alerts(
    status: Optional[AlertStatus] = None,
    severity: Optional[Severity]  = None,
    limit: int = 50,
):
    result = list(alerts.values())
    if status:   result = [a for a in result if a.status == status]
    if severity: result = [a for a in result if a.severity == severity]
    result.sort(key=lambda a: a.created_at, reverse=True)
    return result[:limit]

@app.get("/alerts/{alert_id}")
async def get_alert(alert_id: str):
    a = alerts.get(alert_id)
    if not a: raise HTTPException(404, "Alert not found")
    return a

@app.patch("/alerts/{alert_id}")
async def update_alert(alert_id: str, update: AlertUpdate):
    a = alerts.get(alert_id)
    if not a: raise HTTPException(404, "Alert not found")
    if update.status:
        a.status = update.status
        if update.status == AlertStatus.RESOLVED:
            a.resolved_at = datetime.utcnow()
    if update.assigned_to: a.assigned_to = update.assigned_to
    a.updated_at = datetime.utcnow()
    return a

@app.get("/alerts/stats/summary")
async def alert_stats():
    by_status   = {}
    by_severity = {}
    for a in alerts.values():
        by_status[a.status]     = by_status.get(a.status, 0) + 1
        by_severity[a.severity] = by_severity.get(a.severity, 0) + 1
    return {"total": len(alerts), "by_status": by_status, "by_severity": by_severity}

# ── Event Evaluation ─────────────────────────────────────────────────────────

@app.post("/evaluate")
async def evaluate_event(event: Dict[str, Any], background: BackgroundTasks):
    """Evaluate an incoming event against all active rules"""
    triggered = []
    for rid, rule in rules.items():
        if not rule.enabled: continue
        if _matches(rule, event):
            alert = Alert(
                rule_id=rid,
                title=f"Rule triggered: {rule.name}",
                description=rule.description,
                severity=rule.severity,
                source="engine",
                metadata={"event": event},
            )
            alerts[alert.id] = alert
            background.add_task(_dispatch_alert, alert)
            triggered.append(alert.id)
    return {"triggered_alerts": triggered, "rules_evaluated": len(rules)}

def _matches(rule: AlertRule, event: Dict[str, Any]) -> bool:
    """Simple threshold evaluation"""
    if rule.condition == RuleCondition.THRESHOLD:
        field     = rule.parameters.get("field")
        threshold = rule.parameters.get("threshold", 0)
        operator  = rule.parameters.get("operator", "gt")
        value     = event.get(field, 0) if field else 0
        if operator == "gt":  return float(value) >  float(threshold)
        if operator == "lt":  return float(value) <  float(threshold)
        if operator == "gte": return float(value) >= float(threshold)
        if operator == "lte": return float(value) <= float(threshold)
    return False

async def _dispatch_alert(alert: Alert):
    log.info("alert_dispatched", id=alert.id, severity=alert.severity)
    # Hook: publish to Kafka, call notification service, etc.

# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "healthy", "service": "alerts", "rules": len(rules), "alerts": len(alerts)}
