# ⚡ Datalink — Data Intelligence Platform

> Enterprise-grade SaaS platform for data analysis, knowledge graph investigation and analytical intelligence.

[![CI/CD](https://github.com/massoce69/datalink-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/massoce69/datalink-platform/actions)
![License](https://img.shields.io/badge/license-MIT-blue)
![Version](https://img.shields.io/badge/version-1.0.0-informational)

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                      React SPA (dark theme)                         │
│   Dashboard · Graph · Map · Timeline · Search · Alerts · Collab     │
└──────────────────────────┬──────────────────────────────────────────┘
                           │ REST / GraphQL (port 3000)
                    ┌──────▼──────┐
                    │   Gateway   │  NestJS · JWT Auth · Proxy · GraphQL
                    └──────┬──────┘
          ┌────────────────┼────────────────────────────┐
          │                │                            │
   ┌──────▼──────┐  ┌──────▼──────┐   ┌────────────────▼─────────────┐
   │    Auth     │  │  Ingestion  │   │  Graph · Search · Analytics  │
   │   NestJS    │  │   FastAPI   │   │  ML · Alerts · Geo · Export  │
   │  JWT + MFA  │  │  Kafka/Mongo│   │  Collaboration · Notification│
   └──────┬──────┘  └──────┬──────┘   └────────────────┬─────────────┘
          │                │                            │
   ┌──────▼─────────────────▼────────────────────────────▼─────────────┐
   │  PostgreSQL · MongoDB · Neo4j · Elasticsearch · Redis · Kafka     │
   └────────────────────────────────────────────────────────────────────┘
```

---

## Services Map

| Service        | Port | Stack               | Role |
|----------------|------|---------------------|------|
| **gateway**    | 3000 | NestJS 10 / Fastify | REST + GraphQL API proxy, JWT validation |
| **auth**       | 3001 | NestJS 10 / TypeORM | JWT auth, MFA (TOTP), RBAC, account lockout |
| **ingestion**  | 8001 | FastAPI / Motor     | Connectors, jobs, file upload, Kafka streams |
| **graph**      | 8002 | FastAPI / Neo4j 5   | Knowledge graph CRUD, analytics, Cypher |
| **search**     | 8003 | FastAPI / ES 8      | Full-text, geo, temporal search; aggregations |
| **analytics**  | 8004 | FastAPI / pandas    | Descriptive stats, correlation, clustering |
| **ml**         | 8005 | FastAPI / sklearn   | Train/inference, anomaly detection, NLP |
| **alerts**     | 8006 | FastAPI             | Rules engine, alert lifecycle management |
| **geo**        | 8007 | FastAPI             | Zones, trajectories, heatmaps, distance |
| **export**     | 8008 | FastAPI             | CSV / JSON / NDJSON streaming export |
| **collaboration** | 8009 | FastAPI          | Annotations, analyses, team management |
| **notification** | 8010 | FastAPI           | Email / webhook / Slack / Teams dispatch |

---

## Quick Start

### Prerequisites
- Docker ≥ 24, Docker Compose ≥ 2.24
- Node.js 20 (for local development)

### 1. Clone & configure
```bash
git clone https://github.com/massoce69/datalink-platform.git
cd datalink-platform
cp .env.example .env
# Edit .env and set all *_PASSWORD / JWT_SECRET values
```

### 2. Start the full stack
```bash
cd infrastructure/docker
docker compose up -d
```

### 3. Development mode (hot-reload)
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```

### 4. Frontend only (Vite/CRA dev server)
```bash
cd frontend
npm install
npm start          # proxies /api/* to localhost:3000
```

---

## Authentication

- **POST /api/auth/login** `{ username, password, totpCode? }` → `{ accessToken, user }`
- **POST /api/auth/refresh** `{ refreshToken }` → `{ accessToken }`
- **GET  /api/auth/me** (Bearer) → current user profile
- **POST /api/auth/mfa/setup** (Bearer) → QR code dataURL for TOTP

### Roles
| Role          | Description |
|---------------|-------------|
| `admin`       | Full access, user management |
| `analyst`     | Read/write all analytical data |
| `investigator`| Graph, search, geo, alerts |
| `viewer`      | Read-only across all modules |
| `auditor`     | Audit log access |

---

## Environment Variables

See [.env.example](.env.example) for the full list.  
Critical variables: `JWT_SECRET`, `POSTGRES_PASSWORD`, `NEO4J_PASSWORD`, `ELASTIC_PASSWORD`.

---

## Kubernetes Deployment

```bash
kubectl apply -f infrastructure/kubernetes/deployment.yaml
# Set image tags and secrets before applying in production
```

---

## CI/CD

GitHub Actions workflow at [.github/workflows/ci.yml](.github/workflows/ci.yml):
- **Lint + build** Node services (gateway, auth)
- **Syntax check** all Python services
- **Frontend** TypeScript type-check + production build
- **Docker smoke build** for all 12 services
- **Push** to container registry (main branch only)

---

## Technology Stack

| Layer          | Technology |
|----------------|------------|
| Frontend       | React 18, TypeScript, React Router v6, Zustand, Axios, Leaflet, D3, Chart.js |
| API Gateway    | NestJS 10, Fastify, Apollo GraphQL, ThrottlerModule, Terminus |
| Auth           | NestJS, TypeORM, PostgreSQL, bcrypt, otplib, passport-jwt |
| Python services| FastAPI 0.110, Pydantic v2, uvicorn |
| Graph DB       | Neo4j 5 + GDS plugin |
| Search         | Elasticsearch 8 |
| Document DB    | MongoDB 7 |
| Relational     | PostgreSQL 15 |
| Cache          | Redis 7 |
| Messaging      | Apache Kafka (Confluent) |
| ML             | scikit-learn, pandas, numpy |
| Monitoring     | Prometheus + Grafana |
| CI/CD          | GitHub Actions |
| Container      | Docker, Kubernetes |

---

## License

MIT © 2024 Datalink Intelligence GmbH
