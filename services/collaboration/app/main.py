"""
DataLink – Collaboration Service
Full implementation: teams, workspaces, annotations (with versioning),
threaded comments, shared analyses, activity feeds, mentions, reactions.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="DataLink Collaboration Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── In-memory stores ──────────────────────────────────────────────────────────
TEAMS:       Dict[str, dict] = {}
WORKSPACES:  Dict[str, dict] = {}
ANNOTATIONS: Dict[str, dict] = {}
COMMENTS:    Dict[str, dict] = {}
ANALYSES:    Dict[str, dict] = {}
ACTIVITY:    List[dict]      = []   # global activity feed (last 1000)
REACTIONS:   Dict[str, dict] = defaultdict(dict)   # target_id -> {emoji: [user_ids]}

# ── Pydantic models ───────────────────────────────────────────────────────────
class TeamCreate(BaseModel):
    name:        str
    description: str = ""
    members:     List[str] = Field(default_factory=list)   # user ids
    tags:        List[str] = Field(default_factory=list)

class TeamUpdate(BaseModel):
    name:        Optional[str]  = None
    description: Optional[str]  = None
    tags:        Optional[List[str]] = None

class MemberAction(BaseModel):
    user_id: str
    role:    str = "member"   # owner | admin | member | viewer

class WorkspaceCreate(BaseModel):
    name:        str
    description: str = ""
    team_id:     Optional[str] = None
    type:        str = "analysis"   # analysis | investigation | report
    tags:        List[str] = Field(default_factory=list)
    settings:    Dict[str, Any] = Field(default_factory=dict)

class WorkspaceUpdate(BaseModel):
    name:        Optional[str]  = None
    description: Optional[str]  = None
    type:        Optional[str]   = None
    tags:        Optional[List[str]] = None
    settings:    Optional[Dict[str, Any]] = None

class AnnotationCreate(BaseModel):
    target_id:   str
    target_type: str = "entity"   # entity | relation | search | alert | document
    content:     str
    author_id:   str
    label:       str = "note"     # note | flag | important | question | resolved
    position:    Optional[Dict[str, Any]] = None  # {x,y} or {lat,lon} etc.
    tags:        List[str] = Field(default_factory=list)
    workspace_id: Optional[str] = None

class AnnotationUpdate(BaseModel):
    content: Optional[str]  = None
    label:   Optional[str]   = None
    tags:    Optional[List[str]] = None

class CommentCreate(BaseModel):
    target_id:   str
    target_type: str = "annotation"   # annotation | analysis | workspace | entity
    content:     str
    author_id:   str
    parent_id:   Optional[str] = None    # for threading
    mentions:    List[str] = Field(default_factory=list)   # mentioned user ids

class CommentUpdate(BaseModel):
    content: str

class AnalysisCreate(BaseModel):
    title:        str
    description:  str = ""
    author_id:    str
    workspace_id: Optional[str] = None
    type:         str = "manual"   # manual | automated | scheduled
    query:        Dict[str, Any] = Field(default_factory=dict)
    result:       Optional[Dict[str, Any]] = None
    collaborators: List[str] = Field(default_factory=list)
    tags:         List[str] = Field(default_factory=list)
    public:       bool = False

class AnalysisUpdate(BaseModel):
    title:        Optional[str]  = None
    description:  Optional[str]  = None
    result:       Optional[Dict[str, Any]] = None
    collaborators: Optional[List[str]] = None
    tags:         Optional[List[str]] = None
    public:       Optional[bool]  = None
    status:       Optional[str]   = None

class ReactionCreate(BaseModel):
    emoji:     str    # e.g. "👍", "❤️", "🔥"
    user_id:   str

# ── Activity helper ───────────────────────────────────────────────────────────
def _log(action: str, actor: str, target_id: str, target_type: str, detail: dict = {}):
    entry = {
        "id":          str(uuid.uuid4()),
        "action":      action,
        "actor":       actor,
        "target_id":   target_id,
        "target_type": target_type,
        "detail":      detail,
        "timestamp":   datetime.utcnow().isoformat(),
    }
    ACTIVITY.append(entry)
    if len(ACTIVITY) > 1000:
        del ACTIVITY[0]
    return entry

# ── Teams ─────────────────────────────────────────────────────────────────────
@app.post("/teams", status_code=201)
async def create_team(body: TeamCreate):
    tid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    members = {uid: {"user_id": uid, "role": "member", "joined_at": now} for uid in body.members}
    team = {"id": tid, **body.model_dump(exclude={"members"}), "members": members,
            "workspace_count": 0, "created_at": now, "updated_at": now}
    TEAMS[tid] = team
    _log("team.created", body.members[0] if body.members else "system", tid, "team")
    return team

@app.get("/teams")
async def list_teams(tag: Optional[str] = None, limit: int = Query(100, ge=1, le=500)):
    items = list(TEAMS.values())
    if tag: items = [t for t in items if tag in t.get("tags", [])]
    return {"teams": items[:limit], "total": len(items)}

@app.get("/teams/{team_id}")
async def get_team(team_id: str):
    t = TEAMS.get(team_id)
    if not t: raise HTTPException(404, "Team not found")
    return t

@app.patch("/teams/{team_id}")
async def update_team(team_id: str, body: TeamUpdate):
    t = TEAMS.get(team_id)
    if not t: raise HTTPException(404, "Team not found")
    for k, v in body.model_dump(exclude_none=True).items():
        t[k] = v
    t["updated_at"] = datetime.utcnow().isoformat()
    return t

@app.delete("/teams/{team_id}", status_code=204)
async def delete_team(team_id: str):
    if team_id not in TEAMS: raise HTTPException(404, "Team not found")
    del TEAMS[team_id]

@app.post("/teams/{team_id}/members")
async def add_member(team_id: str, body: MemberAction):
    t = TEAMS.get(team_id)
    if not t: raise HTTPException(404, "Team not found")
    t["members"][body.user_id] = {"user_id": body.user_id, "role": body.role,
                                   "joined_at": datetime.utcnow().isoformat()}
    t["updated_at"] = datetime.utcnow().isoformat()
    _log("team.member_added", body.user_id, team_id, "team", {"role": body.role})
    return {"team_id": team_id, "member": t["members"][body.user_id]}

@app.delete("/teams/{team_id}/members/{user_id}", status_code=204)
async def remove_member(team_id: str, user_id: str):
    t = TEAMS.get(team_id)
    if not t: raise HTTPException(404, "Team not found")
    if user_id not in t["members"]: raise HTTPException(404, "Member not found")
    del t["members"][user_id]
    t["updated_at"] = datetime.utcnow().isoformat()

@app.get("/teams/{team_id}/members")
async def list_members(team_id: str):
    t = TEAMS.get(team_id)
    if not t: raise HTTPException(404, "Team not found")
    return {"team_id": team_id, "members": list(t["members"].values()), "count": len(t["members"])}

# ── Workspaces ────────────────────────────────────────────────────────────────
@app.post("/workspaces", status_code=201)
async def create_workspace(body: WorkspaceCreate):
    wid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    ws = {"id": wid, **body.model_dump(), "created_at": now, "updated_at": now}
    WORKSPACES[wid] = ws
    if body.team_id and body.team_id in TEAMS:
        TEAMS[body.team_id]["workspace_count"] = TEAMS[body.team_id].get("workspace_count", 0) + 1
    return ws

@app.get("/workspaces")
async def list_workspaces(team_id: Optional[str] = None, type: Optional[str] = None,
                           limit: int = Query(100, ge=1, le=500), offset: int = 0):
    items = list(WORKSPACES.values())
    if team_id: items = [w for w in items if w.get("team_id") == team_id]
    if type:    items = [w for w in items if w.get("type") == type]
    items.sort(key=lambda w: w["updated_at"], reverse=True)
    return {"workspaces": items[offset:offset + limit], "total": len(items)}

@app.get("/workspaces/{ws_id}")
async def get_workspace(ws_id: str):
    w = WORKSPACES.get(ws_id)
    if not w: raise HTTPException(404, "Workspace not found")
    return w

@app.patch("/workspaces/{ws_id}")
async def update_workspace(ws_id: str, body: WorkspaceUpdate):
    w = WORKSPACES.get(ws_id)
    if not w: raise HTTPException(404, "Workspace not found")
    for k, v in body.model_dump(exclude_none=True).items():
        w[k] = v
    w["updated_at"] = datetime.utcnow().isoformat()
    return w

@app.delete("/workspaces/{ws_id}", status_code=204)
async def delete_workspace(ws_id: str):
    if ws_id not in WORKSPACES: raise HTTPException(404, "Workspace not found")
    del WORKSPACES[ws_id]

# ── Annotations ───────────────────────────────────────────────────────────────
@app.post("/annotations", status_code=201)
async def create_annotation(body: AnnotationCreate):
    aid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    ann = {"id": aid, **body.model_dump(), "version": 1, "versions": [],
           "created_at": now, "updated_at": now}
    ANNOTATIONS[aid] = ann
    _log("annotation.created", body.author_id, aid, "annotation",
         {"target_id": body.target_id, "label": body.label})
    return ann

@app.get("/annotations")
async def list_annotations(target_id: Optional[str] = None, target_type: Optional[str] = None,
                            author_id: Optional[str] = None, label: Optional[str] = None,
                            workspace_id: Optional[str] = None,
                            limit: int = Query(100, ge=1, le=500), offset: int = 0):
    items = list(ANNOTATIONS.values())
    if target_id:    items = [a for a in items if a.get("target_id") == target_id]
    if target_type:  items = [a for a in items if a.get("target_type") == target_type]
    if author_id:    items = [a for a in items if a.get("author_id") == author_id]
    if label:        items = [a for a in items if a.get("label") == label]
    if workspace_id: items = [a for a in items if a.get("workspace_id") == workspace_id]
    items.sort(key=lambda a: a["created_at"], reverse=True)
    return {"annotations": items[offset:offset + limit], "total": len(items)}

@app.get("/annotations/{ann_id}")
async def get_annotation(ann_id: str):
    a = ANNOTATIONS.get(ann_id)
    if not a: raise HTTPException(404, "Annotation not found")
    return a

@app.patch("/annotations/{ann_id}")
async def update_annotation(ann_id: str, body: AnnotationUpdate):
    a = ANNOTATIONS.get(ann_id)
    if not a: raise HTTPException(404, "Annotation not found")
    # Save old version
    a["versions"].append({"version": a["version"], "content": a["content"],
                           "label": a["label"], "saved_at": a["updated_at"]})
    if len(a["versions"]) > 20:
        del a["versions"][0]
    for k, v in body.model_dump(exclude_none=True).items():
        a[k] = v
    a["version"]    += 1
    a["updated_at"]  = datetime.utcnow().isoformat()
    return a

@app.delete("/annotations/{ann_id}", status_code=204)
async def delete_annotation(ann_id: str):
    if ann_id not in ANNOTATIONS: raise HTTPException(404, "Annotation not found")
    del ANNOTATIONS[ann_id]

@app.get("/annotations/{ann_id}/history")
async def annotation_version_history(ann_id: str):
    a = ANNOTATIONS.get(ann_id)
    if not a: raise HTTPException(404, "Annotation not found")
    return {"annotation_id": ann_id, "current_version": a["version"], "history": a.get("versions", [])}

# ── Comments ──────────────────────────────────────────────────────────────────
@app.post("/comments", status_code=201)
async def create_comment(body: CommentCreate):
    cid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    comment = {"id": cid, **body.model_dump(), "edited": False,
               "created_at": now, "updated_at": now}
    COMMENTS[cid] = comment
    _log("comment.created", body.author_id, cid, "comment",
         {"target_id": body.target_id, "has_parent": body.parent_id is not None})
    return comment

@app.get("/comments")
async def list_comments(target_id: Optional[str] = None, target_type: Optional[str] = None,
                         author_id: Optional[str] = None, parent_id: Optional[str] = None,
                         root_only: bool = False,
                         limit: int = Query(100, ge=1, le=500)):
    items = list(COMMENTS.values())
    if target_id:   items = [c for c in items if c.get("target_id") == target_id]
    if target_type: items = [c for c in items if c.get("target_type") == target_type]
    if author_id:   items = [c for c in items if c.get("author_id") == author_id]
    if parent_id:   items = [c for c in items if c.get("parent_id") == parent_id]
    if root_only:   items = [c for c in items if c.get("parent_id") is None]
    items.sort(key=lambda c: c["created_at"])
    # build threaded structure
    result = []
    for c in items[:limit]:
        c_copy = dict(c)
        c_copy["replies"] = [r for r in items if r.get("parent_id") == c["id"]]
        c_copy["reply_count"] = len(c_copy["replies"])
        result.append(c_copy)
    return {"comments": result, "total": len(items)}

@app.get("/comments/{comment_id}")
async def get_comment(comment_id: str):
    c = COMMENTS.get(comment_id)
    if not c: raise HTTPException(404, "Comment not found")
    return c

@app.patch("/comments/{comment_id}")
async def update_comment(comment_id: str, body: CommentUpdate, editor_id: Optional[str] = None):
    c = COMMENTS.get(comment_id)
    if not c: raise HTTPException(404, "Comment not found")
    c["content"]    = body.content
    c["edited"]     = True
    c["updated_at"] = datetime.utcnow().isoformat()
    if editor_id: c["last_editor"] = editor_id
    return c

@app.delete("/comments/{comment_id}", status_code=204)
async def delete_comment(comment_id: str):
    if comment_id not in COMMENTS: raise HTTPException(404, "Comment not found")
    del COMMENTS[comment_id]

# ── Shared Analyses ───────────────────────────────────────────────────────────
@app.post("/analyses", status_code=201)
async def create_analysis(body: AnalysisCreate):
    aid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    analysis = {"id": aid, **body.model_dump(), "status": "draft",
                "view_count": 0, "created_at": now, "updated_at": now}
    ANALYSES[aid] = analysis
    _log("analysis.created", body.author_id, aid, "analysis", {"title": body.title})
    return analysis

@app.get("/analyses")
async def list_analyses(author_id: Optional[str] = None, workspace_id: Optional[str] = None,
                         collaborator_id: Optional[str] = None, public_only: bool = False,
                         type: Optional[str] = None, status: Optional[str] = None,
                         limit: int = Query(100, ge=1, le=500), offset: int = 0):
    items = list(ANALYSES.values())
    if author_id:       items = [a for a in items if a.get("author_id") == author_id]
    if workspace_id:    items = [a for a in items if a.get("workspace_id") == workspace_id]
    if collaborator_id: items = [a for a in items if collaborator_id in a.get("collaborators", [])]
    if public_only:     items = [a for a in items if a.get("public")]
    if type:            items = [a for a in items if a.get("type") == type]
    if status:          items = [a for a in items if a.get("status") == status]
    items.sort(key=lambda a: a["updated_at"], reverse=True)
    return {"analyses": items[offset:offset + limit], "total": len(items)}

@app.get("/analyses/{analysis_id}")
async def get_analysis(analysis_id: str):
    a = ANALYSES.get(analysis_id)
    if not a: raise HTTPException(404, "Analysis not found")
    a["view_count"] = a.get("view_count", 0) + 1
    return a

@app.patch("/analyses/{analysis_id}")
async def update_analysis(analysis_id: str, body: AnalysisUpdate):
    a = ANALYSES.get(analysis_id)
    if not a: raise HTTPException(404, "Analysis not found")
    for k, v in body.model_dump(exclude_none=True).items():
        a[k] = v
    a["updated_at"] = datetime.utcnow().isoformat()
    return a

@app.delete("/analyses/{analysis_id}", status_code=204)
async def delete_analysis(analysis_id: str):
    if analysis_id not in ANALYSES: raise HTTPException(404, "Analysis not found")
    del ANALYSES[analysis_id]

@app.post("/analyses/{analysis_id}/fork")
async def fork_analysis(analysis_id: str, new_author: str):
    original = ANALYSES.get(analysis_id)
    if not original: raise HTTPException(404, "Analysis not found")
    fork_body = AnalysisCreate(
        title=f"Fork of {original['title']}",
        description=original.get("description", ""),
        author_id=new_author,
        workspace_id=original.get("workspace_id"),
        type=original.get("type", "manual"),
        query=original.get("query", {}),
        result=original.get("result"),
        tags=original.get("tags", []),
        public=False,
    )
    return await create_analysis(fork_body)

# ── Reactions ─────────────────────────────────────────────────────────────────
@app.post("/reactions/{target_id}")
async def add_reaction(target_id: str, body: ReactionCreate):
    target_reactions = REACTIONS[target_id]
    if body.emoji not in target_reactions:
        target_reactions[body.emoji] = []
    if body.user_id not in target_reactions[body.emoji]:
        target_reactions[body.emoji].append(body.user_id)
    return {"target_id": target_id, "reactions": {e: len(u) for e, u in target_reactions.items()}}

@app.delete("/reactions/{target_id}/{emoji}/{user_id}", status_code=204)
async def remove_reaction(target_id: str, emoji: str, user_id: str):
    if target_id in REACTIONS and emoji in REACTIONS[target_id]:
        REACTIONS[target_id][emoji] = [u for u in REACTIONS[target_id][emoji] if u != user_id]

@app.get("/reactions/{target_id}")
async def get_reactions(target_id: str):
    r = REACTIONS.get(target_id, {})
    return {"target_id": target_id, "reactions": {e: {"count": len(u), "users": u} for e, u in r.items()}}

# ── Activity Feed ─────────────────────────────────────────────────────────────
@app.get("/activity")
async def activity_feed(actor: Optional[str] = None, action: Optional[str] = None,
                         target_type: Optional[str] = None,
                         limit: int = Query(50, ge=1, le=500)):
    items = list(reversed(ACTIVITY))
    if actor:       items = [a for a in items if a.get("actor") == actor]
    if action:      items = [a for a in items if action in a.get("action", "")]
    if target_type: items = [a for a in items if a.get("target_type") == target_type]
    return {"activity": items[:limit], "total": len(items)}

# ── Stats ─────────────────────────────────────────────────────────────────────
@app.get("/stats")
async def stats():
    return {
        "teams":       len(TEAMS),
        "workspaces":  len(WORKSPACES),
        "annotations": len(ANNOTATIONS),
        "comments":    len(COMMENTS),
        "analyses":    len(ANALYSES),
        "activity":    len(ACTIVITY),
    }

# ── Health ─────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {
        "status":    "healthy",
        "service":   "collaboration",
        "teams":     len(TEAMS),
        "workspaces": len(WORKSPACES),
        "annotations": len(ANNOTATIONS),
        "analyses":  len(ANALYSES),
        "timestamp": datetime.utcnow().isoformat(),
    }

