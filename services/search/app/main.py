"""
DataLink — Search Service
Federated full-text, entity, geospatial and temporal search via Elasticsearch.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import structlog
from dotenv import load_dotenv
from elasticsearch import AsyncElasticsearch, NotFoundError
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

load_dotenv()
log = structlog.get_logger()

ES_URL  = os.getenv("ELASTICSEARCH_URL", "http://elasticsearch:9200")
ES_USER = os.getenv("ELASTICSEARCH_USERNAME", "elastic")
ES_PASS = os.getenv("ELASTICSEARCH_PASSWORD", "changeme")

app = FastAPI(title="DataLink Search Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)

es: Optional[AsyncElasticsearch] = None

INDICES = {
    "entities": {
        "mappings": {
            "properties": {
                "id":         {"type": "keyword"},
                "label":      {"type": "keyword"},
                "type":       {"type": "keyword"},
                "name":       {"type": "text", "analyzer": "standard"},
                "description":{"type": "text"},
                "tags":       {"type": "keyword"},
                "location":   {"type": "geo_point"},
                "timestamp":  {"type": "date"},
                "source":     {"type": "keyword"},
            }
        }
    }
}


@app.on_event("startup")
async def startup():
    global es
    es = AsyncElasticsearch(ES_URL, basic_auth=(ES_USER, ES_PASS))
    for idx, body in INDICES.items():
        if not await es.indices.exists(index=idx):
            await es.indices.create(index=idx, body=body)
            log.info("index_created", index=idx)


@app.on_event("shutdown")
async def shutdown():
    if es:
        await es.close()


# ── Models ────────────────────────────────────────────────────────────────────

class IndexDoc(BaseModel):
    id: str
    index: str = "entities"
    document: Dict[str, Any]

class SearchRequest(BaseModel):
    query: str
    index: str = "entities"
    filters: Optional[Dict[str, Any]] = None
    from_: int = Field(0, alias="from")
    size: int = 20
    sort: Optional[List[Dict[str, Any]]] = None

class GeoSearchRequest(BaseModel):
    lat: float
    lon: float
    radius_km: float = 50
    index: str = "entities"
    size: int = 20

class TemporalSearchRequest(BaseModel):
    index: str = "entities"
    from_date: str
    to_date: str
    field: str = "timestamp"
    size: int = 50


# ── Indexing ──────────────────────────────────────────────────────────────────

@app.post("/index", status_code=201)
async def index_document(doc: IndexDoc):
    result = await es.index(index=doc.index, id=doc.id, document=doc.document, refresh="wait_for")
    return {"result": result["result"], "id": doc.id, "index": doc.index}

@app.post("/index/bulk", status_code=201)
async def bulk_index(docs: List[IndexDoc]):
    operations = []
    for doc in docs:
        operations.append({"index": {"_index": doc.index, "_id": doc.id}})
        operations.append(doc.document)
    result = await es.bulk(operations=operations, refresh="wait_for")
    errors = [i for i in result["items"] if "error" in i.get("index", {})]
    return {"total": len(docs), "errors": len(errors)}

@app.delete("/index/{index}/{doc_id}", status_code=204)
async def delete_document(index: str, doc_id: str):
    try:
        await es.delete(index=index, id=doc_id)
    except NotFoundError:
        raise HTTPException(404, "Document not found")


# ── Full-text Search ──────────────────────────────────────────────────────────

@app.post("/search")
async def full_text_search(req: SearchRequest):
    must: List[Dict] = [{"multi_match": {"query": req.query, "fields": ["name^3", "description", "tags^2"]}}]

    if req.filters:
        for field, value in req.filters.items():
            must.append({"term": {field: value}})

    body: Dict[str, Any] = {
        "query": {"bool": {"must": must}},
        "from": req.from_,
        "size": req.size,
        "highlight": {"fields": {"name": {}, "description": {}}},
    }
    if req.sort:
        body["sort"] = req.sort

    result = await es.search(index=req.index, body=body)
    hits = result["hits"]
    return {
        "total":    hits["total"]["value"],
        "hits":     [{"id": h["_id"], "score": h["_score"], **h["_source"], "highlights": h.get("highlight", {})} for h in hits["hits"]],
        "query":    req.query,
    }

@app.get("/search")
async def quick_search(q: str, index: str = "entities", size: int = 20):
    return await full_text_search(SearchRequest(query=q, index=index, size=size))


# ── Geo Search ────────────────────────────────────────────────────────────────

@app.post("/search/geo")
async def geo_search(req: GeoSearchRequest):
    body = {
        "query": {
            "geo_distance": {
                "distance": f"{req.radius_km}km",
                "location": {"lat": req.lat, "lon": req.lon},
            }
        },
        "size": req.size,
    }
    result = await es.search(index=req.index, body=body)
    hits = result["hits"]
    return {"total": hits["total"]["value"], "hits": [{"id": h["_id"], **h["_source"]} for h in hits["hits"]]}


# ── Temporal Search ───────────────────────────────────────────────────────────

@app.post("/search/temporal")
async def temporal_search(req: TemporalSearchRequest):
    body = {
        "query": {"range": {req.field: {"gte": req.from_date, "lte": req.to_date}}},
        "size": req.size,
        "sort": [{req.field: {"order": "asc"}}],
    }
    result = await es.search(index=req.index, body=body)
    hits = result["hits"]
    return {"total": hits["total"]["value"], "hits": [{"id": h["_id"], **h["_source"]} for h in hits["hits"]]}


# ── Aggregations ──────────────────────────────────────────────────────────────

@app.get("/search/aggregate")
async def aggregate(index: str = "entities", field: str = "type", size: int = 20):
    body = {"size": 0, "aggs": {"by_field": {"terms": {"field": field, "size": size}}}}
    result = await es.search(index=index, body=body)
    buckets = result["aggregations"]["by_field"]["buckets"]
    return {"field": field, "buckets": [{"key": b["key"], "count": b["doc_count"]} for b in buckets]}


# ── Suggest / Autocomplete ────────────────────────────────────────────────────

@app.get("/suggest")
async def suggest(q: str, index: str = "entities", size: int = 10):
    body = {
        "suggest": {
            "name_suggest": {
                "prefix": q,
                "completion": {"field": "name.suggest", "size": size, "skip_duplicates": True},
            }
        }
    }
    try:
        result = await es.search(index=index, body=body)
        opts = result["suggest"]["name_suggest"][0]["options"]
        return [{"text": o["text"], "score": o["_score"]} for o in opts]
    except Exception:
        return []


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    try:
        info = await es.cluster.health()
        return {"status": "healthy", "service": "search", "cluster": info["status"]}
    except Exception as e:
        return {"status": "degraded", "service": "search", "error": str(e)}
