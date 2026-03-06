"""
Datalink – Notification Service
Handles email / webhook / in-app notification dispatch.
"""
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
import uuid, httpx, os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl

app = FastAPI(title="Datalink Notification Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── In-memory stores ─────────────────────────────────────────────────────────
NOTIFICATIONS: Dict[str, "Notification"]       = {}
CHANNELS:      Dict[str, "NotificationChannel"] = {}
TEMPLATES:     Dict[str, "NotificationTemplate"] = {}

# ── Enums ────────────────────────────────────────────────────────────────────
class ChannelType(str, Enum):
    EMAIL   = "email"
    WEBHOOK = "webhook"
    SLACK   = "slack"
    TEAMS   = "teams"
    IN_APP  = "in_app"

class NStatus(str, Enum):
    PENDING   = "pending"
    SENT      = "sent"
    FAILED    = "failed"
    DELIVERED = "delivered"

# ── Models ───────────────────────────────────────────────────────────────────
class NotificationChannel(BaseModel):
    id:          str = ""
    name:        str
    type:        ChannelType
    config:      Dict[str, Any] = {}     # url / email / token etc.
    enabled:     bool = True
    created_at:  str = ""

class NotificationTemplate(BaseModel):
    id:       str = ""
    name:     str
    subject:  str
    body:     str                        # Jinja2 template
    channel_type: ChannelType

class NotificationRequest(BaseModel):
    channel_id:   str
    template_id:  Optional[str] = None
    subject:      str = ""
    body:         str = ""
    context:      Dict[str, Any] = {}   # vars for template rendering
    recipients:   List[str] = []
    metadata:     Dict[str, Any] = {}

class Notification(BaseModel):
    id:           str
    channel_id:   str
    subject:      str
    body:         str
    recipients:   List[str]
    status:       NStatus
    error:        Optional[str] = None
    created_at:   str
    sent_at:      Optional[str] = None

# ── Helpers ──────────────────────────────────────────────────────────────────
def _render(template: str, context: Dict[str, Any]) -> str:
    try:
        from jinja2 import Environment
        env = Environment()
        return env.from_string(template).render(**context)
    except Exception:
        return template

async def _dispatch(notif: Notification, channel: NotificationChannel) -> bool:
    try:
        if channel.type == ChannelType.WEBHOOK:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(channel.config.get("url", ""), json={
                    "id": notif.id, "subject": notif.subject, "body": notif.body,
                    "recipients": notif.recipients, "metadata": {}
                })
                return resp.status_code < 300

        elif channel.type in (ChannelType.SLACK, ChannelType.TEAMS):
            async with httpx.AsyncClient(timeout=10) as client:
                payload = {"text": f"*{notif.subject}*\n{notif.body}"}
                resp = await client.post(channel.config.get("webhook_url", ""), json=payload)
                return resp.status_code < 300

        elif channel.type == ChannelType.EMAIL:
            # Stub – integrate with SMTP/SendGrid/SES in production
            print(f"[EMAIL] To: {notif.recipients} | Subject: {notif.subject}")
            return True

        elif channel.type == ChannelType.IN_APP:
            # Already stored in NOTIFICATIONS dict
            return True

        return False
    except Exception as exc:
        notif.error = str(exc)
        return False

# ── Channels ─────────────────────────────────────────────────────────────────
@app.post("/channels", response_model=NotificationChannel, status_code=201)
async def create_channel(body: NotificationChannel):
    body.id = str(uuid.uuid4()); body.created_at = datetime.utcnow().isoformat()
    CHANNELS[body.id] = body; return body

@app.get("/channels", response_model=List[NotificationChannel])
async def list_channels():
    return list(CHANNELS.values())

@app.delete("/channels/{channel_id}", status_code=204)
async def delete_channel(channel_id: str):
    CHANNELS.pop(channel_id, None)

# ── Templates ─────────────────────────────────────────────────────────────────
@app.post("/templates", response_model=NotificationTemplate, status_code=201)
async def create_template(body: NotificationTemplate):
    body.id = str(uuid.uuid4()); TEMPLATES[body.id] = body; return body

@app.get("/templates", response_model=List[NotificationTemplate])
async def list_templates():
    return list(TEMPLATES.values())

# ── Send notification ─────────────────────────────────────────────────────────
@app.post("/send", response_model=Notification, status_code=202)
async def send_notification(req: NotificationRequest):
    channel = CHANNELS.get(req.channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found")
    if not channel.enabled:
        raise HTTPException(400, "Channel disabled")

    subject = req.subject
    body    = req.body

    if req.template_id:
        tpl = TEMPLATES.get(req.template_id)
        if tpl:
            subject = _render(tpl.subject, req.context)
            body    = _render(tpl.body,    req.context)

    notif = Notification(
        id=str(uuid.uuid4()), channel_id=req.channel_id,
        subject=subject, body=body, recipients=req.recipients,
        status=NStatus.PENDING, created_at=datetime.utcnow().isoformat()
    )
    NOTIFICATIONS[notif.id] = notif

    ok = await _dispatch(notif, channel)
    notif.status = NStatus.SENT if ok else NStatus.FAILED
    notif.sent_at = datetime.utcnow().isoformat() if ok else None
    return notif

# ── Notification log ──────────────────────────────────────────────────────────
@app.get("/notifications", response_model=List[Notification])
async def list_notifications(limit: int = 50, offset: int = 0, status: Optional[NStatus] = None):
    items = list(NOTIFICATIONS.values())
    if status:
        items = [n for n in items if n.status == status]
    items.sort(key=lambda n: n.created_at, reverse=True)
    return items[offset: offset + limit]

@app.get("/notifications/{notif_id}", response_model=Notification)
async def get_notification(notif_id: str):
    n = NOTIFICATIONS.get(notif_id)
    if not n: raise HTTPException(404, "Not found")
    return n

# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "ok", "service": "notification", "channels": len(CHANNELS)}
