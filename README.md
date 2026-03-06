# DataLink Intelligence Platform

> **Production-ready intelligence & analytics microservices platform**
> Full stack: 12 FastAPI microservices + 2 NestJS services + React 18 SPA

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

---

## Overview

DataLink is a commercial-grade data intelligence platform designed for analysts, investigators, and data scientists. It provides:

- **Federated search** across all data sources in real time
- **Knowledge graph** exploration with D3 force-directed layout
- **Geospatial analysis** with Leaflet maps, zone management and trajectory analysis
- **Alert engine** with configurable rules (threshold, pattern, geo-entry, ML anomaly)
- **Machine learning** pipelines: train/predict (RF, GBT, SVM, LR) + NLP (TF-IDF, sentiment)
- **Analytics** engine: statistics, K-Means clustering, anomaly detection
- **Data ingestion** from HTTP/CSV/JSON/Kafka sources with scheduling
- **Multi-format export**: CSV, Excel, PDF, JSON, NDJSON
- **Collaboration**: shared analyses, versioned annotations, threaded comments, teams
- **Notification** system: templates, Jinja2 rendering, retry, topic subscriptions
- **RBAC authentication** with JWT, MFA (TOTP), audit log
- **API Gateway** with rate limiting, request tracing, metrics

---

## Architecture

```
Browser (React 18 SPA)
        |
  [API Gateway :3000]   JWT verification, rate-limit 200/60s, request ID
        |
  
   auth:3001  ingestion:8001  graph:8002  search:8003  analytics:8004 
   ml:8005    alerts:8006     geo:8007    export:8008  collab:8009    
   notification:8010                                                  
  
        |
  PostgreSQL  MongoDB  Neo4j  Elasticsearch  Redis  Kafka
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| API Gateway | NestJS 10 + Fastify + `@nestjs/jwt` |
| Auth | NestJS + TypeORM + PostgreSQL + `otplib` TOTP |
| Python services (10) | FastAPI 0.110 + Pydantic v2 + Uvicorn |
| ML / Analytics | scikit-learn, pandas, numpy |
| Graph | Neo4j 5 + in-memory fallback |
| Search | Elasticsearch 8 + in-memory fallback |
| Geo | Leaflet, DBSCAN, haversine |
| Export | openpyxl (Excel), reportlab (PDF) |
| Notifications | Jinja2 templating, httpx, asyncio retry |
| Frontend | React 18 + TypeScript + D3 v7 + Leaflet + Zustand + Axios |
| Infra | Docker Compose, Kubernetes (manifests), Prometheus + Grafana |

---

## Quick Start (Docker Compose)

### Prerequisites
- Docker >= 24
- Docker Compose v2

### 1. Clone and configure
```bash
git clone https://github.com/massoce69/datalink-platform.git
cd datalink-platform
cp .env.example .env
# Edit .env  change ALL passwords and JWT_SECRET before production
```

### 2. Start the stack
```bash
cd infrastructure/docker
docker compose up -d
```

Services start order: databases  gateway + auth  Python microservices  frontend

### 3. Access
| Service | URL |
|---|---|
| Frontend | http://localhost |
| API Gateway | http://localhost:3000 |
| Grafana | http://localhost:3030 (admin / see GRAFANA_ADMIN_PASSWORD) |
| Prometheus | http://localhost:9090 |

### Default accounts (auto-seeded on first boot)
| Username | Password | Role |
|---|---|---|
| admin | admin1234 | admin |
| analyst | analyst1234 | analyst |
| viewer | viewer1234 | viewer |
| auditor | auditor1234 | auditor |

> **Change all passwords before exposing to the internet.**

---

## Development Mode

### Python services
```bash
cd services/<service>
python -m venv .venv && .venv/Scripts/activate   # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### NestJS services
```bash
cd services/auth   # or services/gateway
npm install
npm run start:dev
```

### React frontend
```bash
cd frontend
npm install
REACT_APP_API_URL=http://localhost:3000 npm start
```

---

## API Reference

All routes are prefixed `/api/v1` through the gateway.

### Auth (`/api/v1/auth/`)
| Method | Path | Description |
|---|---|---|
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Login  JWT |
| POST | `/auth/logout` | Invalidate token |
| GET | `/auth/me` | Profile |
| PATCH | `/auth/profile` | Update profile |
| POST | `/auth/change-password` | Change password |
| POST | `/auth/mfa/setup` | Generate TOTP QR |
| POST | `/auth/mfa/verify` | Enable MFA |
| POST | `/auth/mfa/disable` | Disable MFA |
| GET | `/auth/users` | List users (admin) |
| GET | `/auth/audit-log` | Audit log (admin) |

### Graph (`/api/v1/graph/`)
| Method | Path | Description |
|---|---|---|
| POST | `/graph/nodes` | Create node |
| GET | `/graph/nodes` | Search nodes |
| GET | `/graph/nodes/:id/neighbours` | BFS neighbours |
| GET | `/graph/analytics/centrality` | Degree/betweenness |
| GET | `/graph/analytics/shortest-path` | Dijkstra |

### Alerts (`/api/v1/alerts/`)
Rule types: `threshold`, `rate_change`, `pattern`, `missing_data`, `geo_entry`, `ml_anomaly`, `relation`

| Method | Path | Description |
|---|---|---|
| GET | `/alerts/alerts` | List alerts |
| POST | `/alerts/rules` | Create rule |
| GET | `/alerts/alerts/stats/summary` | Stats |
| POST | `/alerts/alerts/bulk-update` | Bulk status update |

### ML (`/api/v1/ml/`)
Algorithms: `RandomForestClassifier`, `LogisticRegression`, `GradientBoostingClassifier`, `SVC`, `LinearRegression`, `RandomForestRegressor`

| Method | Path | Description |
|---|---|---|
| POST | `/ml/train` | Train model |
| POST | `/ml/predict` | Predict |
| POST | `/ml/anomalies` | IsolationForest |
| POST | `/ml/nlp/keywords` | TF-IDF keywords |
| POST | `/ml/nlp/sentiment` | Sentiment analysis |
| POST | `/ml/nlp/similarity` | Cosine similarity |

### Export (`/api/v1/export/`)
| Method | Path | Description |
|---|---|---|
| POST | `/export/export` | Export (csv/json/excel/pdf/ndjson) |
| POST | `/export/jobs` | Schedule export job |
| GET | `/export/history` | Export history |

*Full OpenAPI docs available at `http://localhost:800X/docs` for each Python service.*

---

## Environment Variables

Copy `.env.example` to `.env`. Key variables:

```dotenv
JWT_SECRET=<256-bit random string>     # REQUIRED - change in production
POSTGRES_PASSWORD=<strong password>
MONGO_PASSWORD=<strong password>
NEO4J_PASSWORD=<strong password>
ELASTIC_PASSWORD=<strong password>
```

---

## Production Deployment

### Security checklist
- [ ] Change all default passwords in `.env`
- [ ] Set `NODE_ENV=production` in gateway and auth services
- [ ] Use HTTPS (add nginx/Traefik TLS termination in front)
- [ ] Restrict Elasticsearch and Neo4j ports  do not expose publicly
- [ ] Enable Elasticsearch security (`xpack.security.enabled=true`)
- [ ] Rotate JWT_SECRET periodically
- [ ] Set `synchronize: false` in TypeORM (use migrations)

### Kubernetes
Kubernetes manifests are in `infrastructure/kubernetes/deployment.yaml`.

```bash
kubectl apply -f infrastructure/kubernetes/deployment.yaml
```

### Scaling
Each service is stateless (in-memory stores fall back gracefully when external DBs are absent):
```bash
docker compose up -d --scale ml=3 --scale search=2
```

---

## Monitoring

- **Prometheus**: scrapes all 12 services + databases (config: `infrastructure/docker/monitoring/prometheus.yml`)
- **Grafana**: pre-configured at port 3030  import dashboards from `docs/grafana/`
- **Gateway metrics**: `GET /api/v1/proxy/metrics`  per-service request counts, avg latency, error rates

---

## Frontend Modules

| Route | Component | Description |
|---|---|---|
| `/` | Dashboard | KPI cards, recent alerts, quick navigation |
| `/search` | SearchPanel | Full-text federated search with suggestions |
| `/alerts` | AlertsPanel | Alert table, filters, lifecycle management |
| `/graph` | GraphExplorer | D3 force graph, BFS neighbour expansion |
| `/map` | GeoMap | Leaflet map, zones (circle/polygon), popups |
| `/timeline` | TimelineView | Chronological event timeline with date filters |
| `/analytics` | AnalyticsPanel | Describe stats, K-Means clustering, anomaly detection |
| `/ml` | MLPanel | Model registry, train/predict, NLP analysis |
| `/ingestion` | IngestionPanel | Connector CRUD, job monitoring, file upload |
| `/export` | ExportPanel | CSV/Excel/PDF/JSON/NDJSON export |
| `/collaborate` | CollaborationView | Annotations, shared analyses, teams |

---

## Service Ports (local)

| Service | Port | Docs |
|---|---|---|
| Frontend | 80 |  |
| Gateway | 3000 |  |
| Auth | 3001 |  |
| Ingestion | 8001 | http://localhost:8001/docs |
| Graph | 8002 | http://localhost:8002/docs |
| Search | 8003 | http://localhost:8003/docs |
| Analytics | 8004 | http://localhost:8004/docs |
| ML | 8005 | http://localhost:8005/docs |
| Alerts | 8006 | http://localhost:8006/docs |
| Geo | 8007 | http://localhost:8007/docs |
| Export | 8008 | http://localhost:8008/docs |
| Collaboration | 8009 | http://localhost:8009/docs |
| Notification | 8010 | http://localhost:8010/docs |

---

## License

MIT  see [LICENSE](LICENSE) for details.

---

## Contributing

1. Fork the repo
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Commit (`git commit -m 'feat: ...'`)
4. Push and open a Pull Request

---

*Built with FastAPI  NestJS  React  D3  Leaflet  scikit-learn  Neo4j  Elasticsearch*