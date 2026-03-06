"""
DataLink — Geospatial Service
Trajectory analysis, heatmaps, zone detection, SIG layer management.
"""
from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

load_dotenv()
log = structlog.get_logger()

app = FastAPI(title="DataLink Geo Service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)

# ── Models ────────────────────────────────────────────────────────────────────

class GeoPoint(BaseModel):
    lat: float
    lon: float
    timestamp: Optional[str] = None
    label:     Optional[str] = None
    metadata:  Dict[str, Any] = Field(default_factory=dict)

class GeoZone(BaseModel):
    id:          str = Field(default_factory=lambda: str(uuid.uuid4()))
    name:        str
    zone_type:   str = "polygon"  # polygon | circle
    coordinates: List[Tuple[float, float]] = Field(default_factory=list)  # lat,lon pairs
    center:      Optional[Tuple[float, float]] = None
    radius_m:    Optional[float] = None
    metadata:    Dict[str, Any] = Field(default_factory=dict)

class TrajectoryInput(BaseModel):
    entity_id: str
    points: List[GeoPoint]  # ordered by time

class HeatmapRequest(BaseModel):
    points: List[GeoPoint]
    grid_size: float = 0.01  # degrees

# In-memory store
zones: Dict[str, GeoZone] = {}

# ── Distance ──────────────────────────────────────────────────────────────────

def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return distance in meters between two geo points."""
    R = 6_371_000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

# ── Zones ─────────────────────────────────────────────────────────────────────

@app.post("/zones", status_code=201)
async def create_zone(zone: GeoZone):
    zones[zone.id] = zone
    return zone

@app.get("/zones")
async def list_zones():
    return list(zones.values())

@app.delete("/zones/{zone_id}", status_code=204)
async def delete_zone(zone_id: str):
    if zone_id not in zones: raise HTTPException(404, "Zone not found")
    del zones[zone_id]

@app.post("/zones/{zone_id}/check")
async def check_point_in_zone(zone_id: str, point: GeoPoint) -> Dict[str, Any]:
    zone = zones.get(zone_id)
    if not zone: raise HTTPException(404, "Zone not found")

    inside = False
    if zone.zone_type == "circle" and zone.center and zone.radius_m:
        dist = haversine(point.lat, point.lon, zone.center[0], zone.center[1])
        inside = dist <= zone.radius_m
    elif zone.zone_type == "polygon" and len(zone.coordinates) >= 3:
        inside = _point_in_polygon(point.lat, point.lon, zone.coordinates)

    return {"inside": inside, "zone_id": zone_id, "point": {"lat": point.lat, "lon": point.lon}}

def _point_in_polygon(lat: float, lon: float, polygon: List[Tuple[float, float]]) -> bool:
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > lon) != (yj > lon)) and (lat < (xj - xi) * (lon - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside

# ── Distance Matrix ───────────────────────────────────────────────────────────

@app.post("/distance-matrix")
async def distance_matrix(points: List[GeoPoint]):
    n = len(points)
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = haversine(points[i].lat, points[i].lon, points[j].lat, points[j].lon)
            matrix[i][j] = matrix[j][i] = round(d, 2)
    return {"matrix": matrix, "labels": [p.label or str(i) for i, p in enumerate(points)]}

# ── Trajectory Analysis ───────────────────────────────────────────────────────

@app.post("/trajectory/analyse")
async def analyse_trajectory(req: TrajectoryInput):
    pts = req.points
    if len(pts) < 2:
        raise HTTPException(400, "At least 2 points required")

    segments = []
    total_dist = 0.0
    for i in range(len(pts) - 1):
        d = haversine(pts[i].lat, pts[i].lon, pts[i+1].lat, pts[i+1].lon)
        total_dist += d
        segments.append({"from": i, "to": i + 1, "distance_m": round(d, 2)})

    avg_speed = None
    if pts[0].timestamp and pts[-1].timestamp:
        dt = (datetime.fromisoformat(pts[-1].timestamp) - datetime.fromisoformat(pts[0].timestamp)).total_seconds()
        avg_speed = round(total_dist / dt * 3.6, 2) if dt > 0 else None  # km/h

    bounding_box = {
        "min_lat": min(p.lat for p in pts), "max_lat": max(p.lat for p in pts),
        "min_lon": min(p.lon for p in pts), "max_lon": max(p.lon for p in pts),
    }
    return {
        "entity_id":    req.entity_id,
        "total_points": len(pts),
        "total_dist_m": round(total_dist, 2),
        "avg_speed_kmh": avg_speed,
        "segments":     segments,
        "bounding_box": bounding_box,
    }

# ── Heatmap ───────────────────────────────────────────────────────────────────

@app.post("/heatmap")
async def generate_heatmap(req: HeatmapRequest):
    grid: Dict[tuple, int] = {}
    for pt in req.points:
        cell = (round(pt.lat / req.grid_size) * req.grid_size, round(pt.lon / req.grid_size) * req.grid_size)
        grid[cell] = grid.get(cell, 0) + 1
    return {
        "cells": [{"lat": k[0], "lon": k[1], "count": v} for k, v in grid.items()],
        "total_points": len(req.points),
        "grid_size": req.grid_size,
    }

# ── Reverse Geocode (stub) ────────────────────────────────────────────────────

@app.get("/geocode/reverse")
async def reverse_geocode(lat: float, lon: float):
    # In production: call Nominatim/Google/HERE API
    return {"lat": lat, "lon": lon, "address": "Address lookup (configure geocoding API)", "country": "N/A"}

# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "healthy", "service": "geo", "zones": len(zones)}
