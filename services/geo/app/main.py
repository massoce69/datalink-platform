"""
DataLink – Geo Service
Full implementation: haversine distance, zone CRUD with ray-casting PiP,
entity location management, trajectory analysis (speed/stops/bbox),
distance matrix, clustering (DBSCAN), heatmap, geocode lookup, proximity search.
"""
from __future__ import annotations

import math
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="DataLink Geo Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── In-memory stores ──────────────────────────────────────────────────────────
ZONES:     Dict[str, dict] = {}
LOCATIONS: Dict[str, dict] = {}   # entity_id -> latest location
HISTORY:   Dict[str, list] = defaultdict(list)  # entity_id -> list of {lat,lon,ts,...}

# ── Pydantic models ───────────────────────────────────────────────────────────
class GeoPoint(BaseModel):
    lat: float
    lon: float

class ZoneCreate(BaseModel):
    name:       str
    description: str = ""
    polygon:    List[List[float]]   # [[lat,lon], ...]
    zone_type:  str = "area"        # area | buffer | exclusion
    tags:       List[str] = Field(default_factory=list)
    properties: Dict[str, Any] = Field(default_factory=dict)
    alert_on_entry: bool = False
    alert_on_exit:  bool = False

class ZoneUpdate(BaseModel):
    name:        Optional[str]  = None
    description: Optional[str]  = None
    polygon:     Optional[List[List[float]]] = None
    zone_type:   Optional[str]   = None
    tags:        Optional[List[str]] = None
    properties:  Optional[Dict[str, Any]] = None
    alert_on_entry: Optional[bool] = None
    alert_on_exit:  Optional[bool] = None

class LocationUpdate(BaseModel):
    entity_id:  str
    lat:        float
    lon:        float
    altitude:   Optional[float] = None
    accuracy:   Optional[float] = None
    speed:      Optional[float] = None
    heading:    Optional[float] = None
    timestamp:  Optional[datetime] = None
    properties: Dict[str, Any] = Field(default_factory=dict)

class TrajectoryRequest(BaseModel):
    entity_id:      str
    points:         Optional[List[LocationUpdate]] = None
    stop_threshold_meters: float = 50
    stop_min_seconds: int = 300

class DistanceMatrixRequest(BaseModel):
    points: List[GeoPoint]
    unit:   str = "km"   # km | m | miles

class ClusterRequest(BaseModel):
    points:       List[GeoPoint]
    eps_km:       float = 0.5
    min_samples:  int   = 3

class HeatmapRequest(BaseModel):
    points:      List[GeoPoint]
    grid_size:   int   = 20
    radius_km:   float = 1.0

class ProximityRequest(BaseModel):
    lat:          float
    lon:          float
    radius_km:    float = 5.0
    entity_types: Optional[List[str]] = None
    limit:        int = 50

class RouteRequest(BaseModel):
    waypoints: List[GeoPoint]
    unit:      str = "km"

# ── Core Math ─────────────────────────────────────────────────────────────────
R_EARTH_KM  = 6371.0
R_EARTH_M   = 6_371_000.0

def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Returns distance in km."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi  = math.radians(lat2 - lat1)
    dlam  = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2)**2
    return 2 * R_EARTH_KM * math.asin(math.sqrt(a))

def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360

def _point_in_polygon(lat: float, lon: float, polygon: list) -> bool:
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside

def _bounding_box(points: list) -> dict:
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    return {"min_lat": min(lats), "max_lat": max(lats), "min_lon": min(lons), "max_lon": max(lons)}

# ── Distance Endpoint ─────────────────────────────────────────────────────────
@app.post("/distance")
async def calculate_distance(p1: GeoPoint, p2: GeoPoint, unit: str = "km"):
    km = _haversine(p1.lat, p1.lon, p2.lat, p2.lon)
    bearing = _bearing(p1.lat, p1.lon, p2.lat, p2.lon)
    val = km if unit == "km" else (km * 1000 if unit == "m" else km * 0.621371)
    return {"distance": round(val, 6), "unit": unit, "bearing_degrees": round(bearing, 2)}

# ── Distance Matrix ───────────────────────────────────────────────────────────
@app.post("/distance-matrix")
async def distance_matrix(body: DistanceMatrixRequest):
    n = len(body.points)
    if n > 100:
        raise HTTPException(400, "Max 100 points")
    matrix = []
    for i in range(n):
        row = []
        for j in range(n):
            km = _haversine(body.points[i].lat, body.points[i].lon,
                             body.points[j].lat, body.points[j].lon)
            val = km if body.unit == "km" else (km * 1000 if body.unit == "m" else km * 0.621371)
            row.append(round(val, 6))
        matrix.append(row)
    return {"n": n, "unit": body.unit, "matrix": matrix}

# ── Zone CRUD ─────────────────────────────────────────────────────────────────
@app.post("/zones", status_code=201)
async def create_zone(body: ZoneCreate):
    if len(body.polygon) < 3:
        raise HTTPException(400, "Polygon requires at least 3 points")
    zid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    bbox = _bounding_box(body.polygon)
    area_km2 = _polygon_area_km2(body.polygon)
    zone = {"id": zid, **body.model_dump(), "bbox": bbox, "area_km2": round(area_km2, 4),
            "created_at": now, "updated_at": now}
    ZONES[zid] = zone
    return zone

@app.get("/zones")
async def list_zones(zone_type: Optional[str] = None, tag: Optional[str] = None,
                     limit: int = Query(100, ge=1, le=500), offset: int = 0):
    items = list(ZONES.values())
    if zone_type: items = [z for z in items if z["zone_type"] == zone_type]
    if tag:       items = [z for z in items if tag in z.get("tags", [])]
    return {"zones": items[offset:offset + limit], "total": len(items)}

@app.get("/zones/{zone_id}")
async def get_zone(zone_id: str):
    z = ZONES.get(zone_id)
    if not z: raise HTTPException(404, "Zone not found")
    return z

@app.patch("/zones/{zone_id}")
async def update_zone(zone_id: str, body: ZoneUpdate):
    z = ZONES.get(zone_id)
    if not z: raise HTTPException(404, "Zone not found")
    for k, v in body.model_dump(exclude_none=True).items():
        z[k] = v
    if body.polygon:
        z["bbox"]     = _bounding_box(body.polygon)
        z["area_km2"] = round(_polygon_area_km2(body.polygon), 4)
    z["updated_at"] = datetime.utcnow().isoformat()
    return z

@app.delete("/zones/{zone_id}", status_code=204)
async def delete_zone(zone_id: str):
    if zone_id not in ZONES: raise HTTPException(404, "Zone not found")
    del ZONES[zone_id]

@app.post("/zones/{zone_id}/contains")
async def zone_contains(zone_id: str, point: GeoPoint):
    z = ZONES.get(zone_id)
    if not z: raise HTTPException(404, "Zone not found")
    inside = _point_in_polygon(point.lat, point.lon, z["polygon"])
    return {"zone_id": zone_id, "point": point.model_dump(), "inside": inside}

@app.post("/zones/batch-check")
async def batch_zone_check(point: GeoPoint):
    """Check which zones contain a given point."""
    results = []
    for z in ZONES.values():
        inside = _point_in_polygon(point.lat, point.lon, z["polygon"])
        if inside:
            results.append({"zone_id": z["id"], "zone_name": z["name"], "zone_type": z["zone_type"]})
    return {"point": point.model_dump(), "zones": results, "count": len(results)}

def _polygon_area_km2(polygon: list) -> float:
    """Shoelace formula approximation."""
    n = len(polygon)
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        lat1, lon1 = polygon[i]
        lat2, lon2 = polygon[j]
        area += math.radians(lon1) * math.sin(math.radians(lat2))
        area -= math.radians(lon2) * math.sin(math.radians(lat1))
    return abs(area * R_EARTH_KM**2 / 2)

# ── Entity Locations ──────────────────────────────────────────────────────────
@app.post("/locations", status_code=201)
async def update_location(body: LocationUpdate):
    ts = body.timestamp or datetime.utcnow()
    entry = {**body.model_dump(), "timestamp": ts.isoformat()}
    LOCATIONS[body.entity_id] = entry
    HISTORY[body.entity_id].append(entry)
    # zone entry/exit detection
    zone_alerts = []
    for z in ZONES.values():
        if z.get("alert_on_entry") and _point_in_polygon(body.lat, body.lon, z["polygon"]):
            zone_alerts.append({"type": "zone_entry", "zone_id": z["id"], "zone_name": z["name"]})
    return {"location": entry, "zone_alerts": zone_alerts}

@app.get("/locations/{entity_id}")
async def get_location(entity_id: str):
    loc = LOCATIONS.get(entity_id)
    if not loc: raise HTTPException(404, "Entity not found")
    return loc

@app.get("/locations/{entity_id}/history")
async def get_history(entity_id: str, limit: int = Query(500, ge=1, le=5000)):
    hist = HISTORY.get(entity_id, [])
    return {"entity_id": entity_id, "points": hist[-limit:], "total": len(hist)}

@app.get("/locations")
async def list_locations(limit: int = Query(100, ge=1, le=1000)):
    return {"entities": list(LOCATIONS.values())[:limit], "total": len(LOCATIONS)}

# ── Proximity Search ──────────────────────────────────────────────────────────
@app.post("/proximity")
async def proximity_search(body: ProximityRequest):
    results = []
    for eid, loc in LOCATIONS.items():
        d = _haversine(body.lat, body.lon, loc["lat"], loc["lon"])
        if d <= body.radius_km:
            results.append({"entity_id": eid, "distance_km": round(d, 4), **loc})
    results.sort(key=lambda r: r["distance_km"])
    return {"center": {"lat": body.lat, "lon": body.lon}, "radius_km": body.radius_km,
            "results": results[:body.limit], "total": len(results)}

# ── Trajectory Analysis ───────────────────────────────────────────────────────
@app.post("/trajectory/analyse")
async def analyse_trajectory(body: TrajectoryRequest):
    if body.points:
        pts = [{"lat": p.lat, "lon": p.lon,
                "timestamp": (body.timestamp if hasattr(body, "timestamp") else datetime.utcnow()).isoformat()}
               for p in body.points]
    else:
        pts = HISTORY.get(body.entity_id, [])
    if len(pts) < 2:
        raise HTTPException(400, "Need at least 2 points for trajectory analysis")

    total_dist = 0.0
    speeds: list = []
    bearings: list = []
    for i in range(1, len(pts)):
        d = _haversine(pts[i - 1]["lat"], pts[i - 1]["lon"], pts[i]["lat"], pts[i]["lon"])
        total_dist += d
        bearings.append(_bearing(pts[i - 1]["lat"], pts[i - 1]["lon"], pts[i]["lat"], pts[i]["lon"]))
        try:
            t1 = datetime.fromisoformat(pts[i - 1]["timestamp"])
            t2 = datetime.fromisoformat(pts[i]["timestamp"])
            dt = (t2 - t1).total_seconds() / 3600
            speeds.append(d / dt if dt > 0 else 0)
        except Exception:
            pass

    # Bounding box
    lats = [p["lat"] for p in pts]
    lons = [p["lon"] for p in pts]
    bbox = {"min_lat": min(lats), "max_lat": max(lats), "min_lon": min(lons), "max_lon": max(lons)}

    # Stop detection (consecutive points within threshold)
    stops = []
    i = 0
    while i < len(pts):
        j = i + 1
        while j < len(pts):
            d = _haversine(pts[i]["lat"], pts[i]["lon"], pts[j]["lat"], pts[j]["lon"]) * 1000
            if d > body.stop_threshold_meters:
                break
            j += 1
        if j - i > 1:
            try:
                t_start = datetime.fromisoformat(pts[i]["timestamp"])
                t_end   = datetime.fromisoformat(pts[j - 1]["timestamp"])
                dur = (t_end - t_start).total_seconds()
                if dur >= body.stop_min_seconds:
                    stops.append({
                        "lat": pts[i]["lat"], "lon": pts[i]["lon"],
                        "start": pts[i]["timestamp"], "end": pts[j - 1]["timestamp"],
                        "duration_seconds": int(dur), "point_count": j - i,
                    })
            except Exception:
                pass
        i = j

    return {
        "entity_id":     body.entity_id,
        "point_count":   len(pts),
        "total_distance_km": round(total_dist, 4),
        "avg_speed_kmh": round(sum(speeds) / len(speeds), 2) if speeds else None,
        "max_speed_kmh": round(max(speeds), 2) if speeds else None,
        "avg_bearing":   round(sum(bearings) / len(bearings), 1) if bearings else None,
        "bbox":          bbox,
        "stops":         stops,
        "start_point":   pts[0],
        "end_point":     pts[-1],
    }

# ── Heatmap ───────────────────────────────────────────────────────────────────
@app.post("/heatmap")
async def generate_heatmap(body: HeatmapRequest):
    if not body.points:
        raise HTTPException(400, "No points provided")
    grid = body.grid_size
    lats = [p.lat for p in body.points]
    lons = [p.lon for p in body.points]
    lat_min, lat_max = min(lats), max(lats)
    lon_min, lon_max = min(lons), max(lons)
    lat_step = (lat_max - lat_min) / grid or 0.001
    lon_step = (lon_max - lon_min) / grid or 0.001

    cells: dict = defaultdict(int)
    for p in body.points:
        row = int((p.lat - lat_min) / lat_step)
        col = int((p.lon - lon_min) / lon_step)
        row = min(row, grid - 1); col = min(col, grid - 1)
        cells[(row, col)] += 1

    max_count = max(cells.values()) if cells else 1
    result = []
    for (row, col), cnt in cells.items():
        cell_lat = lat_min + (row + 0.5) * lat_step
        cell_lon = lon_min + (col + 0.5) * lon_step
        result.append({
            "lat": round(cell_lat, 6), "lon": round(cell_lon, 6),
            "count": cnt, "intensity": round(cnt / max_count, 4),
            "row": row, "col": col,
        })
    result.sort(key=lambda c: -c["count"])
    return {"grid_size": grid, "total_points": len(body.points),
            "cells": result, "bbox": {"min_lat": lat_min, "max_lat": lat_max, "min_lon": lon_min, "max_lon": lon_max}}

# ── DBSCAN Clustering ─────────────────────────────────────────────────────────
@app.post("/cluster")
async def cluster_points(body: ClusterRequest):
    try:
        import numpy as np
        from sklearn.cluster import DBSCAN
    except ImportError:
        raise HTTPException(503, "scikit-learn not available")

    coords = np.array([[p.lat, p.lon] for p in body.points])
    eps_rad = body.eps_km / R_EARTH_KM
    db = DBSCAN(eps=eps_rad, min_samples=body.min_samples, algorithm="ball_tree", metric="haversine")
    labels = db.fit_predict(np.radians(coords))

    clusters: dict = defaultdict(list)
    for i, label in enumerate(labels):
        clusters[int(label)].append({"lat": body.points[i].lat, "lon": body.points[i].lon, "index": i})

    result = []
    for label, pts in sorted(clusters.items()):
        c_lats = [p["lat"] for p in pts]; c_lons = [p["lon"] for p in pts]
        result.append({
            "cluster_id": label,
            "is_noise":   label == -1,
            "count":      len(pts),
            "centroid":   {"lat": round(sum(c_lats) / len(c_lats), 6), "lon": round(sum(c_lons) / len(c_lons), 6)},
            "points":     pts,
        })

    n_noise = sum(1 for l in labels if l == -1)
    return {"n_clusters": len([c for c in result if not c["is_noise"]]),
            "n_noise": n_noise, "total_points": len(body.points), "clusters": result}

# ── Route Length ──────────────────────────────────────────────────────────────
@app.post("/route/length")
async def route_length(body: RouteRequest):
    if len(body.waypoints) < 2:
        raise HTTPException(400, "Need at least 2 waypoints")
    total_km  = 0.0
    segments  = []
    for i in range(1, len(body.waypoints)):
        d = _haversine(body.waypoints[i - 1].lat, body.waypoints[i - 1].lon,
                        body.waypoints[i].lat, body.waypoints[i].lon)
        total_km += d
        segments.append({"from": i - 1, "to": i, "distance_km": round(d, 4)})
    factor = 1.0 if body.unit == "km" else (1000 if body.unit == "m" else 0.621371)
    return {"total": round(total_km * factor, 4), "unit": body.unit,
            "segments": segments, "waypoints": len(body.waypoints)}

# ── Geocode (simple lookup from common cities) ────────────────────────────────
CITY_DB = {
    "paris": (48.8566, 2.3522), "london": (51.5074, -0.1278), "new york": (40.7128, -74.0060),
    "berlin": (52.5200, 13.4050), "tokyo": (35.6762, 139.6503), "sydney": (-33.8688, 151.2093),
    "moscow": (55.7558, 37.6176), "dubai": (25.2048, 55.2708), "singapore": (1.3521, 103.8198),
    "casablanca": (33.5731, -7.5898), "rabat": (34.0209, -6.8416),
}

@app.get("/geocode")
async def geocode(q: str):
    key = q.lower().strip()
    if key in CITY_DB:
        lat, lon = CITY_DB[key]
        return {"query": q, "results": [{"lat": lat, "lon": lon, "name": q.title(), "type": "city"}]}
    # partial match
    matches = [{"lat": v[0], "lon": v[1], "name": k.title(), "type": "city"}
               for k, v in CITY_DB.items() if key in k]
    return {"query": q, "results": matches}

# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    try:
        import sklearn; sk = "available"
    except ImportError:
        sk = "missing"
    return {
        "status":    "healthy",
        "service":   "geo",
        "zones":     len(ZONES),
        "entities":  len(LOCATIONS),
        "sklearn":   sk,
        "timestamp": datetime.utcnow().isoformat(),
    }

