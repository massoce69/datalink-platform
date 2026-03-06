"""
DataLink — Knowledge Graph Service
Neo4j-backed entity-relationship knowledge graph with ontology support.
"""
from __future__ import annotations

import os
import uuid
from typing import Any, Dict, List, Optional

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from neo4j import AsyncGraphDatabase, AsyncDriver
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

load_dotenv()
log = structlog.get_logger()

NEO4J_URI  = os.getenv("NEO4J_URI",  "bolt://neo4j:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASS = os.getenv("NEO4J_PASS", "password")

app = FastAPI(title="DataLink Graph Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)

driver: Optional[AsyncDriver] = None


@app.on_event("startup")
async def startup():
    global driver
    driver = AsyncGraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
    log.info("neo4j_connected", uri=NEO4J_URI)
    # Create constraints
    async with driver.session() as s:
        await s.run("CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (e:Entity) REQUIRE e.id IS UNIQUE")


@app.on_event("shutdown")
async def shutdown():
    if driver:
        await driver.close()


# ── Models ────────────────────────────────────────────────────────────────────

class NodeCreate(BaseModel):
    label: str  # e.g. "Person", "Organization", "Location", "Event"
    properties: Dict[str, Any] = Field(default_factory=dict)
    entity_id: Optional[str] = None

class RelationCreate(BaseModel):
    source_id: str
    target_id: str
    relation_type: str  # e.g. "KNOWS", "BELONGS_TO", "LOCATED_AT"
    properties: Dict[str, Any] = Field(default_factory=dict)

class GraphQuery(BaseModel):
    cypher: str
    params: Dict[str, Any] = Field(default_factory=dict)


# ── Nodes ─────────────────────────────────────────────────────────────────────

@app.post("/nodes", status_code=201)
async def create_node(node: NodeCreate):
    eid = node.entity_id or str(uuid.uuid4())
    props = {**node.properties, "id": eid, "label": node.label}
    query = f"MERGE (e:Entity:{node.label} {{id: $id}}) SET e += $props RETURN e"
    async with driver.session() as s:
        result = await s.run(query, {"id": eid, "props": props})
        record = await result.single()
    return {"id": eid, "label": node.label, "properties": dict(record["e"])}

@app.get("/nodes/{node_id}")
async def get_node(node_id: str):
    async with driver.session() as s:
        result = await s.run("MATCH (e:Entity {id: $id}) RETURN e", {"id": node_id})
        record = await result.single()
    if not record:
        raise HTTPException(404, f"Node {node_id} not found")
    return dict(record["e"])

@app.get("/nodes")
async def search_nodes(label: Optional[str] = None, limit: int = 50):
    if label:
        q = f"MATCH (e:Entity:{label}) RETURN e LIMIT $limit"
    else:
        q = "MATCH (e:Entity) RETURN e LIMIT $limit"
    async with driver.session() as s:
        result = await s.run(q, {"limit": limit})
        return [dict(r["e"]) async for r in result]

@app.delete("/nodes/{node_id}", status_code=204)
async def delete_node(node_id: str):
    async with driver.session() as s:
        await s.run("MATCH (e:Entity {id: $id}) DETACH DELETE e", {"id": node_id})


# ── Relationships ─────────────────────────────────────────────────────────────

@app.post("/relations", status_code=201)
async def create_relation(rel: RelationCreate):
    rid = str(uuid.uuid4())
    q = (
        f"MATCH (a:Entity {{id: $src}}), (b:Entity {{id: $tgt}}) "
        f"MERGE (a)-[r:{rel.relation_type} {{id: $rid}}]->(b) "
        f"SET r += $props RETURN r"
    )
    async with driver.session() as s:
        result = await s.run(q, {"src": rel.source_id, "tgt": rel.target_id, "rid": rid, "props": rel.properties})
        record = await result.single()
    if not record:
        raise HTTPException(404, "One or both nodes not found")
    return {"id": rid, "type": rel.relation_type, "properties": dict(record["r"])}

@app.get("/nodes/{node_id}/neighbours")
async def get_neighbours(node_id: str, depth: int = 2, limit: int = 100):
    q = (
        f"MATCH path = (e:Entity {{id: $id}})-[*1..{min(depth, 5)}]-(n) "
        f"RETURN DISTINCT n, relationships(path) as rels LIMIT $limit"
    )
    async with driver.session() as s:
        result = await s.run(q, {"id": node_id, "limit": limit})
        nodes, edges = [], []
        async for r in result:
            nodes.append(dict(r["n"]))
            for rel in r["rels"]:
                edges.append({
                    "id": rel.element_id,
                    "type": rel.type,
                    "source": rel.start_node.element_id,
                    "target": rel.end_node.element_id,
                })
    return {"nodes": nodes, "edges": edges}


# ── Graph Analytics ───────────────────────────────────────────────────────────

@app.get("/analytics/centrality")
async def centrality(label: Optional[str] = None, limit: int = 20):
    label_filter = f":{label}" if label else ""
    q = (
        f"MATCH (e{label_filter})-[r]->() "
        f"WITH e, count(r) as degree ORDER BY degree DESC LIMIT $limit "
        f"RETURN e.id as id, e.label as label, degree"
    )
    async with driver.session() as s:
        result = await s.run(q, {"limit": limit})
        return [dict(r) async for r in result]

@app.get("/analytics/communities")
async def communities(limit: int = 200):
    q = (
        "MATCH (n:Entity)-[:BELONGS_TO|KNOWS|ASSOCIATED_WITH]->(m:Entity) "
        "RETURN n.id AS node, collect(DISTINCT m.id) AS neighbours LIMIT $limit"
    )
    async with driver.session() as s:
        result = await s.run(q, {"limit": limit})
        return [{"node": r["node"], "neighbours": r["neighbours"]} async for r in result]

@app.get("/analytics/shortest-path")
async def shortest_path(source_id: str, target_id: str):
    q = (
        "MATCH p = shortestPath((a:Entity {id: $src})-[*]-(b:Entity {id: $tgt})) "
        "RETURN [n in nodes(p) | n.id] as path, length(p) as length"
    )
    async with driver.session() as s:
        result = await s.run(q, {"src": source_id, "tgt": target_id})
        record = await result.single()
    if not record:
        raise HTTPException(404, "No path found")
    return {"path": record["path"], "length": record["length"]}


# ── Raw Cypher (admin) ────────────────────────────────────────────────────────

@app.post("/query")
async def raw_query(q: GraphQuery):
    async with driver.session() as s:
        result = await s.run(q.cypher, q.params)
        return [dict(r) async for r in result]


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    try:
        async with driver.session() as s:
            await s.run("RETURN 1")
        return {"status": "healthy", "service": "graph", "neo4j": "connected"}
    except Exception as e:
        return {"status": "degraded", "service": "graph", "error": str(e)}
