"""
DataLink — Collaboration Service
Annotations, comments, shared analyses, team workspaces.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

load_dotenv()
log = structlog.get_logger()

app = FastAPI(title="DataLink Collaboration Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)

# ── Models ────────────────────────────────────────────────────────────────────

class Annotation(BaseModel):
    id:          str = Field(default_factory=lambda: str(uuid.uuid4()))
    entity_id:   str
    entity_type: str = "node"
    author_id:   str
    content:     str
    tags:        List[str] = Field(default_factory=list)
    visibility:  str = "team"  # private | team | public
    created_at:  datetime = Field(default_factory=datetime.utcnow)
    updated_at:  datetime = Field(default_factory=datetime.utcnow)

class Comment(BaseModel):
    id:           str = Field(default_factory=lambda: str(uuid.uuid4()))
    parent_type:  str  # "annotation" | "analysis" | "alert"
    parent_id:    str
    author_id:    str
    content:      str
    created_at:   datetime = Field(default_factory=datetime.utcnow)

class Analysis(BaseModel):
    id:          str = Field(default_factory=lambda: str(uuid.uuid4()))
    title:       str
    description: str = ""
    author_id:   str
    team_ids:    List[str] = Field(default_factory=list)
    entity_ids:  List[str] = Field(default_factory=list)
    data:        Dict[str, Any] = Field(default_factory=dict)
    shared:      bool = False
    created_at:  datetime = Field(default_factory=datetime.utcnow)
    updated_at:  datetime = Field(default_factory=datetime.utcnow)

class Team(BaseModel):
    id:          str = Field(default_factory=lambda: str(uuid.uuid4()))
    name:        str
    description: str = ""
    member_ids:  List[str] = Field(default_factory=list)
    created_by:  str
    created_at:  datetime = Field(default_factory=datetime.utcnow)

# In-memory stores
annotations: Dict[str, Annotation] = {}
comments:    Dict[str, Comment]    = {}
analyses:    Dict[str, Analysis]   = {}
teams:       Dict[str, Team]       = {}

# ── Annotations ───────────────────────────────────────────────────────────────

@app.post("/annotations", status_code=201)
async def create_annotation(ann: Annotation):
    annotations[ann.id] = ann
    return ann

@app.get("/annotations")
async def list_annotations(entity_id: Optional[str] = None):
    result = list(annotations.values())
    if entity_id:
        result = [a for a in result if a.entity_id == entity_id]
    return sorted(result, key=lambda a: a.created_at, reverse=True)

@app.get("/annotations/{ann_id}")
async def get_annotation(ann_id: str):
    a = annotations.get(ann_id)
    if not a: raise HTTPException(404, "Annotation not found")
    return a

@app.delete("/annotations/{ann_id}", status_code=204)
async def delete_annotation(ann_id: str):
    if ann_id not in annotations: raise HTTPException(404, "Annotation not found")
    del annotations[ann_id]

# ── Comments ──────────────────────────────────────────────────────────────────

@app.post("/comments", status_code=201)
async def create_comment(comment: Comment):
    comments[comment.id] = comment
    return comment

@app.get("/comments/{parent_type}/{parent_id}")
async def get_comments(parent_type: str, parent_id: str):
    return [c for c in comments.values() if c.parent_type == parent_type and c.parent_id == parent_id]

# ── Shared Analyses ───────────────────────────────────────────────────────────

@app.post("/analyses", status_code=201)
async def create_analysis(analysis: Analysis):
    analyses[analysis.id] = analysis
    return analysis

@app.get("/analyses")
async def list_analyses(author_id: Optional[str] = None, shared: Optional[bool] = None):
    result = list(analyses.values())
    if author_id: result = [a for a in result if a.author_id == author_id]
    if shared is not None: result = [a for a in result if a.shared == shared]
    return sorted(result, key=lambda a: a.updated_at, reverse=True)

@app.get("/analyses/{analysis_id}")
async def get_analysis(analysis_id: str):
    a = analyses.get(analysis_id)
    if not a: raise HTTPException(404, "Analysis not found")
    return a

@app.delete("/analyses/{analysis_id}", status_code=204)
async def delete_analysis(analysis_id: str):
    if analysis_id not in analyses: raise HTTPException(404, "Analysis not found")
    del analyses[analysis_id]

# ── Teams ─────────────────────────────────────────────────────────────────────

@app.post("/teams", status_code=201)
async def create_team(team: Team):
    teams[team.id] = team
    return team

@app.get("/teams")
async def list_teams():
    return list(teams.values())

@app.post("/teams/{team_id}/members/{user_id}")
async def add_member(team_id: str, user_id: str):
    team = teams.get(team_id)
    if not team: raise HTTPException(404, "Team not found")
    if user_id not in team.member_ids:
        team.member_ids.append(user_id)
    return team

# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "healthy", "service": "collaboration",
            "annotations": len(annotations), "analyses": len(analyses), "teams": len(teams)}
