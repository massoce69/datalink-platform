"""
DataLink – Search Service
Full Elasticsearch 8 implementation: indexing, full-text, geo, temporal,
aggregations, autocomplete, bulk operations, index management.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ── Elasticsearch client ──────────────────────────────────────────────────────
try:
    from elasticsearch import AsyncElasticsearch, NotFoundError, BadRequestError
    ES_AVAILABLE = True
except ImportError:
    ES_AVAILABLE = False

app = FastAPI(
    title="DataLink Search Service",
    description="Full-text, geo, temporal and aggregation search over Elasticsearch",
    version="1.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Config ────────────────────────────────────────────────────────────────────
ES_URL   = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")
ES_USER  = os.getenv("ELASTIC_USER",      "elastic")
ES_PASS  = os.getenv("ELASTIC_PASSWORD",  "")
INDEX_DEFAULT = "datalink_entities"

_es: Optional[Any] = None

# ── In-memory fallback ────────────────────────────────────────────────────────
MEM_DOCS: Dict[str, Dict[str, dict]] = {}   # index -> id -> doc

# ── Models ───────────────────────────────────────────────────────────────────
class IndexDocument(BaseModel):
    id:         Optional[str] = None
    index:      str = INDEX_DEFAULT
    document:   Dict[str, Any]

class BulkIndexRequest(BaseModel):
    index:     str = INDEX_DEFAULT
    documents: List[Dict[str, Any]]
    id_field:  Optional[str] = None

class SearchRequest(BaseModel):
    query:  str
    index:  str = INDEX_DEFAULT
    fields: List[str] = Field(default_factory=lambda: ["label", "type", "description", "content"])
    filters: Dict[str, Any] = Field(default_factory=dict)
    size:   int = 20
    from_:  int = Field(0, alias="from")
    highlight: bool = True
    sort:   Optional[List[Dict[str, Any]]] = None

class GeoSearchRequest(BaseModel):
    lat:       float
    lon:       float
    radius_km: float = 10.0
    index:     str   = INDEX_DEFAULT
    size:      int   = 50
    geo_field: str   = "location"

class TemporalSearchRequest(BaseModel):
    date_from: Optional[str] = None
    date_to:   Optional[str] = None
    date_field: str = "timestamp"
    index:      str = INDEX_DEFAULT
    query:      Optional[str] = None
    size:       int = 50

class AggregationRequest(BaseModel):
    index:      str = INDEX_DEFAULT
    field:      str = "type"
    agg_type:   str = "terms"     # terms | date_histogram | range
    size:       int = 20
    calendar_interval: Optional[str] = "day"

class IndexCreateRequest(BaseModel):
    index:    str
    mappings: Optional[Dict[str, Any]] = None
    settings: Optional[Dict[str, Any]] = None

# ── Default mapping ───────────────────────────────────────────────────────────
DEFAULT_MAPPING = {
    "properties": {
        "id":          {"type": "keyword"},
        "label":       {"type": "text", "analyzer": "standard", "fields": {"keyword": {"type": "keyword"}}},
        "type":        {"type": "keyword"},
        "description": {"type": "text", "analyzer": "standard"},
        "content":     {"type": "text",  "analyzer": "standard"},
        "tags":        {"type": "keyword"},
        "location":    {"type": "geo_point"},
        "timestamp":   {"type": "date"},
        "created_at":  {"type": "date"},
        "metadata":    {"type": "object", "dynamic": True},
    }
}

# ── Startup ───────────────────────────────────────────────────────────────────
@app.on_event("startup")
async def startup():
    global _es
    if not ES_AVAILABLE:
        print("[Search] elasticsearch client not available – using in-memory store")
        return
    try:
        kwargs: dict = {"hosts": [ES_URL]}
        if ES_PASS:
            kwargs["http_auth"] = (ES_USER, ES_PASS)
            kwargs["verify_certs"] = False
        _es = AsyncElasticsearch(**kwargs)
        info = await _es.info()
        print(f"[Search] Elasticsearch connected: {info['version']['number']}")
        # Ensure default index
        if not await _es.indices.exists(index=INDEX_DEFAULT):
            await _es.indices.create(index=INDEX_DEFAULT, mappings=DEFAULT_MAPPING)
    except Exception as exc:
        print(f"[Search] Elasticsearch unavailable ({exc}) – using in-memory store")
        _es = None

@app.on_event("shutdown")
async def shutdown():
    if _es:
        await _es.close()

def _es_ok() -> bool:
    return ES_AVAILABLE and _es is not None

def _mem_store(index: str, did: str, doc: dict):
    MEM_DOCS.setdefault(index, {})[did] = {**doc, "_id": did, "_index": index}

def _mem_search(index: str, query: str, size: int = 20) -> list:
    docs = list(MEM_DOCS.get(index, {}).values())
    if query:
        ql = query.lower()
        docs = [d for d in docs if any(ql in str(v).lower() for v in d.values())]
    return docs[:size]

# ── Index management ──────────────────────────────────────────────────────────
@app.post("/indices", status_code=201)
async def create_index(body: IndexCreateRequest):
    if _es_ok():
        if await _es.indices.exists(index=body.index):
            raise HTTPException(409, f"Index '{body.index}' already exists")
        kwargs: dict = {}
        if body.mappings: kwargs["mappings"] = body.mappings
        if body.settings: kwargs["settings"] = body.settings
        await _es.indices.create(index=body.index, **kwargs)
        return {"index": body.index, "created": True}
    MEM_DOCS.setdefault(body.index, {})
    return {"index": body.index, "created": True}

@app.get("/indices")
async def list_indices():
    if _es_ok():
        res = await _es.cat.indices(format="json")
        return res
    return [{"index": k, "docs.count": len(v)} for k, v in MEM_DOCS.items()]

@app.delete("/indices/{index}", status_code=204)
async def delete_index(index: str):
    if _es_ok():
        try:
            await _es.indices.delete(index=index)
        except NotFoundError:
            raise HTTPException(404, "Index not found")
        return
    if index not in MEM_DOCS:
        raise HTTPException(404, "Index not found")
    del MEM_DOCS[index]

# ── Document CRUD ─────────────────────────────────────────────────────────────
@app.post("/documents", status_code=201)
async def index_document(body: IndexDocument):
    did = body.id or str(uuid.uuid4())
    doc = {**body.document, "indexed_at": datetime.utcnow().isoformat()}
    if _es_ok():
        await _es.index(index=body.index, id=did, document=doc)
        return {"_id": did, "_index": body.index, "result": "created"}
    _mem_store(body.index, did, doc)
    return {"_id": did, "_index": body.index, "result": "created"}

@app.get("/documents/{index}/{doc_id}")
async def get_document(index: str, doc_id: str):
    if _es_ok():
        try:
            res = await _es.get(index=index, id=doc_id)
            return {"_id": res["_id"], "_source": res["_source"]}
        except NotFoundError:
            raise HTTPException(404, "Document not found")
    doc = MEM_DOCS.get(index, {}).get(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    return {"_id": doc_id, "_source": doc}

@app.delete("/documents/{index}/{doc_id}", status_code=204)
async def delete_document(index: str, doc_id: str):
    if _es_ok():
        try:
            await _es.delete(index=index, id=doc_id)
        except NotFoundError:
            raise HTTPException(404, "Document not found")
        return
    idx = MEM_DOCS.get(index, {})
    if doc_id not in idx:
        raise HTTPException(404, "Document not found")
    del idx[doc_id]

# ── Bulk Index ────────────────────────────────────────────────────────────────
@app.post("/bulk")
async def bulk_index(body: BulkIndexRequest):
    now = datetime.utcnow().isoformat()
    indexed = 0; errors = []
    if _es_ok():
        operations = []
        for doc in body.documents:
            did = str(doc.get(body.id_field, "")) if body.id_field else str(uuid.uuid4())
            operations.append({"index": {"_index": body.index, "_id": did}})
            operations.append({**doc, "indexed_at": now})
        if operations:
            res = await _es.bulk(operations=operations)
            indexed = sum(1 for i in (res.get("items") or []) if "index" in i and not i["index"].get("error"))
            errors  = [i["index"]["error"] for i in (res.get("items") or []) if i.get("index", {}).get("error")]
    else:
        for doc in body.documents:
            did = str(doc.get(body.id_field, "")) if body.id_field else str(uuid.uuid4())
            _mem_store(body.index, did, {**doc, "indexed_at": now})
            indexed += 1
    return {"indexed": indexed, "errors": len(errors), "error_details": errors[:5]}

# ── Full-text Search ──────────────────────────────────────────────────────────
@app.post("/search")
async def search(body: SearchRequest):
    if _es_ok():
        must: list = [{"multi_match": {"query": body.query, "fields": body.fields, "type": "best_fields", "fuzziness": "AUTO"}}] if body.query else []
        filter_: list = [{"term": {k: v}} for k, v in body.filters.items()]
        es_query = {"bool": {"must": must, "filter": filter_}} if (must or filter_) else {"match_all": {}}
        kwargs: dict = {
            "index": body.index,
            "query": es_query,
            "size":  body.size,
            "from_": body.from_,
        }
        if body.highlight:
            kwargs["highlight"] = {"fields": {f: {} for f in body.fields}, "pre_tags": ["<b>"], "post_tags": ["</b>"]}
        if body.sort:
            kwargs["sort"] = body.sort
        try:
            res = await _es.search(**kwargs)
            return {
                "hits": {
                    "total": res["hits"]["total"],
                    "hits":  [{"_id": h["_id"], "_score": h["_score"], "_source": h["_source"],
                               "highlight": h.get("highlight", {})} for h in res["hits"]["hits"]],
                },
                "took":  res.get("took"),
            }
        except BadRequestError as e:
            raise HTTPException(400, str(e))
    docs  = _mem_search(body.index, body.query, body.size)
    return {"hits": {"total": {"value": len(docs)}, "hits": [{"_id": d.get("_id",""), "_score": 1.0, "_source": d} for d in docs]}}

# ── Geo Search ────────────────────────────────────────────────────────────────
@app.post("/search/geo")
async def geo_search(body: GeoSearchRequest):
    if _es_ok():
        q = {"bool": {"filter": {"geo_distance": {
            "distance":       f"{body.radius_km}km",
            body.geo_field:   {"lat": body.lat, "lon": body.lon},
        }}}}
        res = await _es.search(index=body.index, query=q, size=body.size)
        return {"hits": res["hits"]}
    return {"hits": {"total": {"value": 0}, "hits": []}}

# ── Temporal Search ───────────────────────────────────────────────────────────
@app.post("/search/temporal")
async def temporal_search(body: TemporalSearchRequest):
    if _es_ok():
        must: list = []
        filter_: list = []
        if body.query:
            must.append({"multi_match": {"query": body.query, "fields": ["*"]}})
        range_cond: dict = {}
        if body.date_from: range_cond["gte"] = body.date_from
        if body.date_to:   range_cond["lte"] = body.date_to
        if range_cond:
            filter_.append({"range": {body.date_field: range_cond}})
        q = {"bool": {"must": must, "filter": filter_}} if (must or filter_) else {"match_all": {}}
        res = await _es.search(index=body.index, query=q, size=body.size,
                               sort=[{body.date_field: {"order": "desc"}}])
        return {"hits": res["hits"]}
    return {"hits": {"total": {"value": 0}, "hits": []}}

# ── Aggregations ──────────────────────────────────────────────────────────────
@app.post("/aggregate")
async def aggregate(body: AggregationRequest):
    if _es_ok():
        agg_def: dict = {}
        if body.agg_type == "terms":
            agg_def = {"terms": {"field": body.field, "size": body.size}}
        elif body.agg_type == "date_histogram":
            agg_def = {"date_histogram": {"field": body.field, "calendar_interval": body.calendar_interval}}
        res = await _es.search(index=body.index, size=0, aggregations={"result": agg_def})
        buckets = res.get("aggregations", {}).get("result", {}).get("buckets", [])
        return {"buckets": buckets}
    return {"buckets": []}

# ── Autocomplete / Suggest ────────────────────────────────────────────────────
@app.get("/suggest")
async def suggest(q: str, index: str = INDEX_DEFAULT, field: str = "label", size: int = 10):
    if _es_ok():
        query = {"prefix": {f"{field}.keyword": {"value": q, "case_insensitive": True}}}
        res = await _es.search(index=index, query=query, size=size, _source=[field])
        suggestions = list({h["_source"].get(field, "") for h in res["hits"]["hits"] if h["_source"].get(field)})
        return {"suggestions": suggestions[:size]}
    docs = list(MEM_DOCS.get(index, {}).values())
    suggs = [d.get(field, "") for d in docs if q.lower() in str(d.get(field, "")).lower()]
    return {"suggestions": list(set(suggs))[:size]}

# ── Reindex ───────────────────────────────────────────────────────────────────
@app.post("/reindex")
async def reindex(source: str, dest: str):
    if _es_ok():
        res = await _es.reindex(body={"source": {"index": source}, "dest": {"index": dest}})
        return {"took": res.get("took"), "created": res.get("created"), "failures": res.get("failures", [])}
    # in-memory copy
    MEM_DOCS[dest] = dict(MEM_DOCS.get(source, {}))
    return {"took": 0, "created": len(MEM_DOCS.get(dest, {}))}

# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    es_status = "unavailable"
    if _es_ok():
        try:
            cl = await _es.cluster.health()
            es_status = cl.get("status", "unknown")
        except Exception:
            es_status = "error"
    return {
        "status":    "healthy",
        "service":   "search",
        "elasticsearch": es_status,
        "in_memory_indices": len(MEM_DOCS),
        "timestamp": datetime.utcnow().isoformat(),
    }

