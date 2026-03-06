"""
DataLink – Knowledge Graph Service
Full Neo4j 5 implementation: nodes, relations, neighbours, analytics,
community detection, centrality, shortest path, Cypher queries.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ── Neo4j async driver (graceful fallback if not available) ──────────────────
try:
    from neo4j import AsyncGraphDatabase, AsyncDriver
    NEO4J_AVAILABLE = True
except ImportError:
    NEO4J_AVAILABLE = False

app = FastAPI(
    title="DataLink Graph Service",
    description="Knowledge graph: nodes, relations, analytics, community detection",
    version="1.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Config ────────────────────────────────────────────────────────────────────
NEO4J_URI  = os.getenv("NEO4J_URI",      "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER",     "neo4j")
NEO4J_PASS = os.getenv("NEO4J_PASSWORD", "password")

_driver: Optional[Any] = None

# ── In-memory fallback store ────────────────────────────────────────────────
MEM_NODES: Dict[str, dict] = {}
MEM_RELS:  List[dict]      = []

# ── Models ───────────────────────────────────────────────────────────────────
class NodeCreate(BaseModel):
    label:      str
    type:       str = "entity"
    properties: Dict[str, Any] = Field(default_factory=dict)
    source_ids: List[str] = Field(default_factory=list)

class NodeUpdate(BaseModel):
    label:      Optional[str] = None
    type:       Optional[str] = None
    properties: Optional[Dict[str, Any]] = None

class RelationCreate(BaseModel):
    source_id:  str
    target_id:  str
    type:       str
    properties: Dict[str, Any] = Field(default_factory=dict)
    weight:     float = 1.0

class CypherQuery(BaseModel):
    query:  str
    params: Dict[str, Any] = Field(default_factory=dict)

class GraphSearchRequest(BaseModel):
    label_contains: Optional[str] = None
    node_type:      Optional[str] = None
    properties:     Dict[str, Any] = Field(default_factory=dict)
    limit:          int = 50

# ── Startup / Shutdown ────────────────────────────────────────────────────────
@app.on_event("startup")
async def startup():
    global _driver
    if not NEO4J_AVAILABLE:
        print("[Graph] neo4j driver not available – using in-memory store")
        return
    try:
        _driver = AsyncGraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
        async with _driver.session() as s:
            await s.run("CREATE CONSTRAINT node_id IF NOT EXISTS FOR (n:Node) REQUIRE n.id IS UNIQUE")
        print("[Graph] Neo4j connected")
    except Exception as exc:
        print(f"[Graph] Neo4j unavailable ({exc}) – using in-memory store")
        _driver = None

@app.on_event("shutdown")
async def shutdown():
    if _driver:
        await _driver.close()

# ── Helpers ──────────────────────────────────────────────────────────────────
async def _neo4j_available() -> bool:
    return NEO4J_AVAILABLE and _driver is not None

def _mem_node(data: dict) -> dict:
    nid = str(uuid.uuid4())
    node = {
        "id":         nid,
        "label":      data.get("label", ""),
        "type":       data.get("type", "entity"),
        "properties": data.get("properties", {}),
        "source_ids": data.get("source_ids", []),
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }
    MEM_NODES[nid] = node
    return node

# ── Nodes ────────────────────────────────────────────────────────────────────
@app.post("/nodes", status_code=201)
async def create_node(body: NodeCreate):
    if await _neo4j_available():
        async with _driver.session() as s:
            nid  = str(uuid.uuid4())
            now  = datetime.utcnow().isoformat()
            prop = {**body.properties, "id": nid, "label": body.label, "type": body.type,
                    "created_at": now, "updated_at": now}
            result = await s.run(
                "MERGE (n:Node {id: $id}) SET n += $props RETURN n",
                id=nid, props=prop,
            )
            record = await result.single()
            return dict(record["n"])
    return _mem_node(body.model_dump())

@app.get("/nodes")
async def list_nodes(
    label:  Optional[str] = None,
    type:   Optional[str] = None,
    limit:  int = Query(50, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    if await _neo4j_available():
        async with _driver.session() as s:
            cond  = []
            params: Dict[str, Any] = {}
            if label: cond.append("toLower(n.label) CONTAINS toLower($label)"); params["label"] = label
            if type:  cond.append("n.type = $type");  params["type"]  = type
            where = ("WHERE " + " AND ".join(cond)) if cond else ""
            q = f"MATCH (n:Node) {where} RETURN n SKIP $skip LIMIT $limit"
            params.update(skip=offset, limit=limit)
            res = await s.run(q, **params)
            nodes = [dict(r["n"]) async for r in res]
            return {"items": nodes, "total": len(nodes)}

    items = list(MEM_NODES.values())
    if label: items = [n for n in items if label.lower() in n["label"].lower()]
    if type:  items = [n for n in items if n["type"] == type]
    return {"items": items[offset:offset + limit], "total": len(items)}

@app.get("/nodes/{node_id}")
async def get_node(node_id: str):
    if await _neo4j_available():
        async with _driver.session() as s:
            res = await s.run("MATCH (n:Node {id: $id}) RETURN n", id=node_id)
            rec = await res.single()
            if not rec:
                raise HTTPException(404, "Node not found")
            return dict(rec["n"])
    n = MEM_NODES.get(node_id)
    if not n:
        raise HTTPException(404, "Node not found")
    return n

@app.patch("/nodes/{node_id}")
async def update_node(node_id: str, body: NodeUpdate):
    if await _neo4j_available():
        async with _driver.session() as s:
            props = body.model_dump(exclude_none=True)
            props["updated_at"] = datetime.utcnow().isoformat()
            res = await s.run(
                "MATCH (n:Node {id: $id}) SET n += $props RETURN n",
                id=node_id, props=props,
            )
            rec = await res.single()
            if not rec:
                raise HTTPException(404, "Node not found")
            return dict(rec["n"])
    n = MEM_NODES.get(node_id)
    if not n:
        raise HTTPException(404, "Node not found")
    for k, v in body.model_dump(exclude_none=True).items():
        n[k] = v
    n["updated_at"] = datetime.utcnow().isoformat()
    return n

@app.delete("/nodes/{node_id}", status_code=204)
async def delete_node(node_id: str):
    if await _neo4j_available():
        async with _driver.session() as s:
            await s.run("MATCH (n:Node {id: $id}) DETACH DELETE n", id=node_id)
        return
    if node_id not in MEM_NODES:
        raise HTTPException(404, "Node not found")
    del MEM_NODES[node_id]
    global MEM_RELS
    MEM_RELS = [r for r in MEM_RELS if r["source_id"] != node_id and r["target_id"] != node_id]

# ── Relations ─────────────────────────────────────────────────────────────────
@app.post("/relations", status_code=201)
async def create_relation(body: RelationCreate):
    if await _neo4j_available():
        async with _driver.session() as s:
            rid = str(uuid.uuid4())
            res = await s.run(
                """
                MATCH (a:Node {id: $src}), (b:Node {id: $tgt})
                MERGE (a)-[r:RELATION {id: $rid}]->(b)
                SET r.type = $type, r.weight = $weight, r.props = $props,
                    r.created_at = $now
                RETURN r, a.id AS source_id, b.id AS target_id
                """,
                src=body.source_id, tgt=body.target_id,
                rid=rid, type=body.type, weight=body.weight,
                props=body.properties, now=datetime.utcnow().isoformat(),
            )
            rec = await res.single()
            if not rec:
                raise HTTPException(404, "Source or target node not found")
            return {
                "id": rid, "source_id": rec["source_id"],
                "target_id": rec["target_id"],
                "type": body.type, "weight": body.weight,
                "properties": body.properties,
            }

    # in-memory
    if body.source_id not in MEM_NODES or body.target_id not in MEM_NODES:
        raise HTTPException(404, "Source or target node not found")
    rel = {
        "id": str(uuid.uuid4()),
        "source_id":  body.source_id,
        "target_id":  body.target_id,
        "type":       body.type,
        "weight":     body.weight,
        "properties": body.properties,
        "created_at": datetime.utcnow().isoformat(),
    }
    MEM_RELS.append(rel)
    return rel

@app.get("/relations")
async def list_relations(
    node_id: Optional[str] = None,
    rel_type: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
):
    if await _neo4j_available():
        async with _driver.session() as s:
            if node_id:
                q = "MATCH (a:Node {id:$id})-[r]->(b:Node) RETURN r, a.id AS src, b.id AS tgt LIMIT $limit"
                res = await s.run(q, id=node_id, limit=limit)
            else:
                q = "MATCH (a:Node)-[r]->(b:Node) RETURN r, a.id AS src, b.id AS tgt LIMIT $limit"
                res = await s.run(q, limit=limit)
            rels = [{"id": dict(r["r"]).get("id"), "source_id": r["src"],
                     "target_id": r["tgt"], "type": dict(r["r"]).get("type")} async for r in res]
            return rels

    items = list(MEM_RELS)
    if node_id:  items = [r for r in items if r["source_id"] == node_id or r["target_id"] == node_id]
    if rel_type: items = [r for r in items if r["type"] == rel_type]
    return items[:limit]

@app.delete("/relations/{relation_id}", status_code=204)
async def delete_relation(relation_id: str):
    if await _neo4j_available():
        async with _driver.session() as s:
            await s.run("MATCH ()-[r:RELATION {id: $id}]-() DELETE r", id=relation_id)
        return
    global MEM_RELS
    MEM_RELS = [r for r in MEM_RELS if r["id"] != relation_id]

# ── Neighbours ────────────────────────────────────────────────────────────────
@app.get("/nodes/{node_id}/neighbours")
async def get_neighbours(
    node_id: str,
    depth:   int = Query(2, ge=1, le=5),
    limit:   int = Query(100, ge=1, le=500),
    rel_type: Optional[str] = None,
):
    if await _neo4j_available():
        async with _driver.session() as s:
            rel_filter = f"[r:{rel_type}*1..{depth}]" if rel_type else f"[r*1..{depth}]"
            q = f"""
                MATCH path=(n:Node {{id:$id}})-{rel_filter}-(m:Node)
                RETURN DISTINCT m, relationships(path) AS rels LIMIT $limit
            """
            res = await s.run(q, id=node_id, limit=limit)
            nodes = []; rels = []
            seen = set()
            async for r in res:
                nd = dict(r["m"])
                if nd.get("id") not in seen:
                    seen.add(nd.get("id"))
                    nodes.append(nd)
                for rel in r["rels"]:
                    rels.append({"type": rel.type, "properties": dict(rel)})
            return {"node_id": node_id, "depth": depth, "nodes": nodes, "relations": rels}

    # in-memory BFS
    visited = {node_id}
    frontier = {node_id}
    result_nodes = []
    result_rels  = []
    for _ in range(depth):
        next_frontier = set()
        for rel in MEM_RELS:
            if rel["source_id"] in frontier and rel["target_id"] not in visited:
                next_frontier.add(rel["target_id"])
                visited.add(rel["target_id"])
                result_rels.append(rel)
                if rel["target_id"] in MEM_NODES:
                    result_nodes.append(MEM_NODES[rel["target_id"]])
            elif rel["target_id"] in frontier and rel["source_id"] not in visited:
                next_frontier.add(rel["source_id"])
                visited.add(rel["source_id"])
                result_rels.append(rel)
                if rel["source_id"] in MEM_NODES:
                    result_nodes.append(MEM_NODES[rel["source_id"]])
        frontier = next_frontier
        if not frontier:
            break
    return {"node_id": node_id, "depth": depth, "nodes": result_nodes[:limit], "relations": result_rels[:limit]}

# ── Search ────────────────────────────────────────────────────────────────────
@app.post("/search")
async def search_nodes(body: GraphSearchRequest):
    if await _neo4j_available():
        async with _driver.session() as s:
            cond: List[str] = []
            params: Dict[str, Any] = {}
            if body.label_contains:
                cond.append("toLower(n.label) CONTAINS toLower($lbl)")
                params["lbl"] = body.label_contains
            if body.node_type:
                cond.append("n.type = $ntype")
                params["ntype"] = body.node_type
            for k, v in body.properties.items():
                cond.append(f"n.{k} = ${k}")
                params[k] = v
            where = ("WHERE " + " AND ".join(cond)) if cond else ""
            q = f"MATCH (n:Node) {where} RETURN n LIMIT {body.limit}"
            res = await s.run(q, **params)
            return [dict(r["n"]) async for r in res]

    items = list(MEM_NODES.values())
    if body.label_contains:
        items = [n for n in items if body.label_contains.lower() in n["label"].lower()]
    if body.node_type:
        items = [n for n in items if n["type"] == body.node_type]
    for k, v in body.properties.items():
        items = [n for n in items if n.get("properties", {}).get(k) == v]
    return items[:body.limit]

# ── Analytics ─────────────────────────────────────────────────────────────────
@app.get("/analytics/centrality")
async def centrality(label: Optional[str] = None, top_n: int = 20):
    """Degree centrality: nodes with most connections."""
    if await _neo4j_available():
        async with _driver.session() as s:
            label_filter = "WHERE n.type = $label" if label else ""
            q = f"""
                MATCH (n:Node) {label_filter}
                OPTIONAL MATCH (n)-[r]-()
                RETURN n.id AS id, n.label AS label, n.type AS type, count(r) AS degree
                ORDER BY degree DESC LIMIT {top_n}
            """
            params = {"label": label} if label else {}
            res = await s.run(q, **params)
            return [{"id": r["id"], "label": r["label"], "type": r["type"], "degree": r["degree"]} async for r in res]

    degree: Dict[str, int] = {}
    for rel in MEM_RELS:
        degree[rel["source_id"]] = degree.get(rel["source_id"], 0) + 1
        degree[rel["target_id"]] = degree.get(rel["target_id"], 0) + 1
    result = []
    for nid, deg in sorted(degree.items(), key=lambda x: -x[1])[:top_n]:
        n = MEM_NODES.get(nid, {})
        result.append({"id": nid, "label": n.get("label", ""), "type": n.get("type", ""), "degree": deg})
    return result

@app.get("/analytics/communities")
async def communities(min_size: int = 2):
    """Simple connected-component community detection (in-memory)."""
    parent: Dict[str, str] = {nid: nid for nid in MEM_NODES}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str):
        ra, rb = find(a), find(b)
        if ra != rb: parent[ra] = rb

    for rel in MEM_RELS:
        if rel["source_id"] in parent and rel["target_id"] in parent:
            union(rel["source_id"], rel["target_id"])

    groups: Dict[str, list] = {}
    for nid in MEM_NODES:
        root = find(nid)
        groups.setdefault(root, []).append(nid)

    return [
        {"community_id": i, "size": len(members), "node_ids": members}
        for i, members in enumerate(g for g in groups.values() if len(g) >= min_size)
    ]

@app.get("/analytics/shortest-path")
async def shortest_path(source_id: str, target_id: str):
    if await _neo4j_available():
        async with _driver.session() as s:
            q = """
                MATCH (src:Node {id:$src}), (tgt:Node {id:$tgt})
                MATCH path = shortestPath((src)-[*..15]-(tgt))
                RETURN [n IN nodes(path) | {id: n.id, label: n.label, type: n.type}] AS nodes,
                       length(path) AS length
            """
            res = await s.run(q, src=source_id, tgt=target_id)
            rec = await res.single()
            if not rec:
                raise HTTPException(404, "No path found")
            return {"nodes": rec["nodes"], "length": rec["length"]}

    # BFS in-memory
    from collections import deque
    if source_id not in MEM_NODES or target_id not in MEM_NODES:
        raise HTTPException(404, "Source or target not found")
    queue  = deque([[source_id]])
    visited = {source_id}
    while queue:
        path = queue.popleft()
        last = path[-1]
        if last == target_id:
            return {
                "nodes": [{"id": nid, "label": MEM_NODES.get(nid, {}).get("label", ""),
                           "type": MEM_NODES.get(nid, {}).get("type", "")} for nid in path],
                "length": len(path) - 1,
            }
        for rel in MEM_RELS:
            nbr = None
            if rel["source_id"] == last and rel["target_id"] not in visited:
                nbr = rel["target_id"]
            elif rel["target_id"] == last and rel["source_id"] not in visited:
                nbr = rel["source_id"]
            if nbr:
                visited.add(nbr)
                queue.append(path + [nbr])
    raise HTTPException(404, "No path found")

@app.get("/analytics/stats")
async def graph_stats():
    if await _neo4j_available():
        async with _driver.session() as s:
            n_res  = await s.run("MATCH (n:Node) RETURN count(n) AS cnt")
            r_res  = await s.run("MATCH ()-[r]->() RETURN count(r) AS cnt")
            t_res  = await s.run("MATCH (n:Node) RETURN DISTINCT n.type AS t, count(n) AS c")
            n_rec  = await n_res.single()
            r_rec  = await r_res.single()
            types  = {r["t"]: r["c"] async for r in t_res}
            return {"nodes": n_rec["cnt"], "relations": r_rec["cnt"], "types": types}

    type_counts: Dict[str, int] = {}
    for n in MEM_NODES.values():
        t = n.get("type", "unknown")
        type_counts[t] = type_counts.get(t, 0) + 1
    return {"nodes": len(MEM_NODES), "relations": len(MEM_RELS), "types": type_counts}

# ── Raw Cypher ────────────────────────────────────────────────────────────────
@app.post("/query")
async def run_cypher(body: CypherQuery):
    if not await _neo4j_available():
        raise HTTPException(503, "Neo4j not available")
    # Safety: only allow READ queries
    forbidden = ["DELETE", "DETACH", "CREATE", "MERGE", "SET", "REMOVE", "DROP"]
    q_upper   = body.query.strip().upper()
    if any(q_upper.startswith(w) for w in forbidden):
        raise HTTPException(403, "Only read (MATCH/RETURN) queries are allowed via this endpoint")
    async with _driver.session() as s:
        res = await s.run(body.query, **body.params)
        rows = [dict(r) async for r in res]
        return {"rows": rows, "count": len(rows)}

# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    neo4j_status = "unavailable"
    if await _neo4j_available():
        try:
            async with _driver.session() as s:
                await s.run("RETURN 1")
            neo4j_status = "connected"
        except Exception:
            neo4j_status = "error"
    return {
        "status":  "healthy",
        "service": "graph",
        "neo4j":   neo4j_status,
        "in_memory_nodes": len(MEM_NODES),
        "in_memory_relations": len(MEM_RELS),
        "timestamp": datetime.utcnow().isoformat(),
    }

