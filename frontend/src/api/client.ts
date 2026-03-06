import axios from 'axios';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:3000';

export const api = axios.create({
  baseURL: `${API_URL}/api/v1`,
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
});

// Attach token from localStorage on every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('dl_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Global 401 handler
api.interceptors.response.use(
  (r) => r,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('dl_token');
      localStorage.removeItem('dl_user');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  },
);

// ── Auth ──────────────────────────────────────────────────────────────────────
export const authApi = {
  login:   (username: string, password: string, totpCode?: string) =>
    api.post('/auth/login', { username, password, totpCode }),
  refresh: () => api.post('/auth/refresh'),
  me:      () => api.get('/auth/me'),
  setupMfa:() => api.post('/auth/mfa/setup'),
};

// ── Ingestion ─────────────────────────────────────────────────────────────────
export const ingestionApi = {
  listConnectors:   ()          => api.get('/ingest/connectors'),
  createConnector:  (data: any) => api.post('/ingest/connectors', data),
  deleteConnector:  (id: string) => api.delete(`/ingest/connectors/${id}`),
  triggerJob:       (connId: string) => api.post(`/ingest/jobs?connector_id=${connId}`),
  listJobs:         ()          => api.get('/ingest/jobs'),
  uploadFile:       (file: File, entityType: string) => {
    const fd = new FormData();
    fd.append('file', file);
    return api.post(`/ingest/upload?entity_type=${entityType}`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
  },
};

// ── Graph ─────────────────────────────────────────────────────────────────────
export const graphApi = {
  createNode:    (data: any)    => api.post('/graph/nodes', data),
  getNode:       (id: string)   => api.get(`/graph/nodes/${id}`),
  searchNodes:   (label?: string, limit = 50) => api.get('/graph/nodes', { params: { label, limit } }),
  deleteNode:    (id: string)   => api.delete(`/graph/nodes/${id}`),
  createRelation:(data: any)    => api.post('/graph/relations', data),
  getNeighbours: (id: string, depth = 2, limit = 100) =>
    api.get(`/graph/nodes/${id}/neighbours`, { params: { depth, limit } }),
  centrality:    (label?: string) => api.get('/graph/analytics/centrality', { params: { label } }),
  shortestPath:  (src: string, tgt: string) =>
    api.get('/graph/analytics/shortest-path', { params: { source_id: src, target_id: tgt } }),
};

// ── Search ────────────────────────────────────────────────────────────────────
export const searchApi = {
  search:    (query: string, index?: string, size = 20) =>
    api.get('/search', { params: { q: query, index, size } }),
  geoSearch: (lat: number, lon: number, radiusKm: number, size = 20) =>
    api.post('/search/search/geo', { lat, lon, radius_km: radiusKm, size }),
  aggregate: (index?: string, field = 'type') =>
    api.get('/search/search/aggregate', { params: { index, field } }),
  suggest:   (q: string)  => api.get('/search/suggest', { params: { q } }),
};

// ── Analytics ─────────────────────────────────────────────────────────────────
export const analyticsApi = {
  describe:         (data: any[]) => api.post('/analytics/stats/describe', { data }),
  cluster:          (req: any)    => api.post('/analytics/cluster', req),
  anomalies:        (data: number[], threshold?: number) =>
    api.post('/analytics/anomalies/detect', data, { params: { threshold } }),
  temporalAnalyse:  (req: any)    => api.post('/analytics/temporal/analyse', req),
};

// ── ML ────────────────────────────────────────────────────────────────────────
export const mlApi = {
  trainModel:    (req: any) => api.post('/ml/train', req),
  predict:       (req: any) => api.post('/ml/predict', req),
  detectAnomalies:(req: any) => api.post('/ml/anomalies', req),
  extractKeywords:(texts: string[]) => api.post('/ml/nlp/keywords', { texts }),
  listModels:    ()         => api.get('/ml/models'),
};

// ── Alerts ────────────────────────────────────────────────────────────────────
export const alertsApi = {
  listAlerts:  (params?: { status?: string; severity?: string; limit?: number }) =>
    api.get('/alerts/alerts', { params }),
  getAlert:    (id: string) => api.get(`/alerts/alerts/${id}`),
  createAlert: (data: any)  => api.post('/alerts/alerts', data),
  updateAlert: (id: string, data: any) => api.patch(`/alerts/alerts/${id}`, data),
  stats:       ()           => api.get('/alerts/alerts/stats/summary'),
  createRule:  (data: any)  => api.post('/alerts/rules', data),
  listRules:   ()           => api.get('/alerts/rules'),
};

// ── Geo ───────────────────────────────────────────────────────────────────────
export const geoApi = {
  createZone:        (data: any) => api.post('/geo/zones', data),
  listZones:         ()          => api.get('/geo/zones'),
  analyseTrajectory: (data: any) => api.post('/geo/trajectory/analyse', data),
  heatmap:           (data: any) => api.post('/geo/heatmap', data),
  distanceMatrix:    (points: any[]) => api.post('/geo/distance-matrix', points),
};

// ── Collaboration ─────────────────────────────────────────────────────────────
export const collabApi = {
  createAnnotation:  (data: any)   => api.post('/collab/annotations', data),
  listAnnotations:   (entityId?: string) => api.get('/collab/annotations', { params: { entity_id: entityId } }),
  createAnalysis:    (data: any)   => api.post('/collab/analyses', data),
  listAnalyses:      ()             => api.get('/collab/analyses'),
  listTeams:         ()             => api.get('/collab/teams'),
  createTeam:        (data: any)   => api.post('/collab/teams', data),
};

// ── Export ────────────────────────────────────────────────────────────────────
export const exportApi = {
  exportData: (data: any[], format = 'csv', filename = 'export', columns?: string[]) =>
    api.post('/export/export', { data, format, filename, columns }, { responseType: 'blob' }),
};
