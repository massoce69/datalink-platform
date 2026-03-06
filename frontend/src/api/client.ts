import axios from 'axios';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:3000';

// helper: download a blob response
export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a   = document.createElement('a');
  a.href = url; a.download = filename;
  document.body.appendChild(a); a.click();
  document.body.removeChild(a); URL.revokeObjectURL(url);
}

export const api = axios.create({
  baseURL: `${API_URL}/api/v1`,
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('dl_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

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

// Auth
export const authApi = {
  login:           (username: string, password: string, totpCode?: string) =>
    api.post('/auth/login', { username, password, totpCode }),
  register:        (data: { username: string; email: string; password: string; role?: string }) =>
    api.post('/auth/register', data),
  logout:          () => api.post('/auth/logout'),
  me:              () => api.get('/auth/me'),
  updateProfile:   (data: any) => api.patch('/auth/profile', data),
  changePassword:  (currentPassword: string, newPassword: string) =>
    api.post('/auth/change-password', { currentPassword, newPassword }),
  setupMfa:        () => api.post('/auth/mfa/setup'),
  verifyMfa:       (token: string) => api.post('/auth/mfa/verify', { token }),
  disableMfa:      () => api.post('/auth/mfa/disable'),
  listUsers:       (params?: { role?: string; limit?: number; offset?: number }) =>
    api.get('/auth/users', { params }),
  adminUpdateUser: (id: string, data: any) => api.patch(`/auth/users/${id}`, data),
  deleteUser:      (id: string) => api.delete(`/auth/users/${id}`),
  getAuditLog:     (params?: { limit?: number; offset?: number }) =>
    api.get('/auth/audit-log', { params }),
};

// Ingestion
export const ingestionApi = {
  listConnectors:  ()                => api.get('/ingest/connectors'),
  getConnector:    (id: string)      => api.get(`/ingest/connectors/${id}`),
  createConnector: (data: any)       => api.post('/ingest/connectors', data),
  updateConnector: (id: string, d: any) => api.patch(`/ingest/connectors/${id}`, d),
  deleteConnector: (id: string)      => api.delete(`/ingest/connectors/${id}`),
  triggerJob:      (connId: string)  => api.post(`/ingest/jobs?connector_id=${connId}`),
  listJobs:        (limit = 50, offset = 0) => api.get('/ingest/jobs', { params: { limit, offset } }),
  getJob:          (id: string)      => api.get(`/ingest/jobs/${id}`),
  uploadFile:      (file: File, entityType: string) => {
    const fd = new FormData();
    fd.append('file', file);
    return api.post(`/ingest/upload?entity_type=${entityType}`, fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
};

// Graph
export const graphApi = {
  createNode:     (data: any)                              => api.post('/graph/nodes', data),
  getNode:        (id: string)                             => api.get(`/graph/nodes/${id}`),
  updateNode:     (id: string, d: any)                     => api.patch(`/graph/nodes/${id}`, d),
  deleteNode:     (id: string)                             => api.delete(`/graph/nodes/${id}`),
  searchNodes:    (label?: string, page = 1, filter?: string, limit = 50) =>
    api.get('/graph/nodes', { params: { label, page, filter, limit } }),
  createRelation: (data: any)                              => api.post('/graph/relations', data),
  deleteRelation: (id: string)                             => api.delete(`/graph/relations/${id}`),
  getNeighbours:  (id: string, depth = 2, limit = 100)    =>
    api.get(`/graph/nodes/${id}/neighbours`, { params: { depth, limit } }),
  centrality:     (label?: string)                         => api.get('/graph/analytics/centrality', { params: { label } }),
  communities:    ()                                       => api.get('/graph/analytics/communities'),
  shortestPath:   (src: string, tgt: string)              =>
    api.get('/graph/analytics/shortest-path', { params: { source_id: src, target_id: tgt } }),
  stats:          ()                                       => api.get('/graph/stats'),
};

// Search
export const searchApi = {
  search:    (query: string, size = 20, offset = 0, index?: string) =>
    api.get('/search', { params: { q: query, size, from: offset, index } }),
  geoSearch: (lat: number, lon: number, radiusKm: number, size = 20) =>
    api.post('/search/search/geo', { lat, lon, radius_km: radiusKm, size }),
  aggregate: (index?: string, field = 'type') =>
    api.get('/search/search/aggregate', { params: { index, field } }),
  suggest:   (q: string) => api.get('/search/suggest', { params: { q } }),
  temporal:  (from: string, to: string, index?: string, interval = 'day') =>
    api.get('/search/search/temporal', { params: { from, to, index, interval } }),
};

// Analytics
export const analyticsApi = {
  describe:        (data: any[])   => api.post('/analytics/stats/describe', { data }),
  correlation:     (data: any[])   => api.post('/analytics/stats/correlation', { data }),
  cluster:         (req: any)      => api.post('/analytics/cluster', req),
  anomalies:       (data: number[], threshold?: number) =>
    api.post('/analytics/anomalies/detect', data, { params: { threshold } }),
  temporalAnalyse: (req: any)      => api.post('/analytics/temporal/analyse', req),
  regression:      (req: any)      => api.post('/analytics/regression', req),
};

// ML
export const mlApi = {
  trainModel:      (req: any)         => api.post('/ml/train', req),
  predict:         (req: any)         => api.post('/ml/predict', req),
  detectAnomalies: (req: any)         => api.post('/ml/anomalies', req),
  extractKeywords: (texts: string[])  => api.post('/ml/nlp/keywords', { texts }),
  similarity:      (texts: string[])  => api.post('/ml/nlp/similarity', { texts }),
  sentiment:       (texts: string[])  => api.post('/ml/nlp/sentiment', { texts }),
  listModels:      ()                 => api.get('/ml/models'),
  getModel:        (id: string)       => api.get(`/ml/models/${id}`),
  deleteModel:     (id: string)       => api.delete(`/ml/models/${id}`),
};

// Alerts
export const alertsApi = {
  listAlerts:   (limit = 50, offset = 0, filters?: { status?: string; severity?: string }) =>
    api.get('/alerts/alerts', { params: { limit, offset, ...filters } }),
  getAlert:     (id: string)                 => api.get(`/alerts/alerts/${id}`),
  createAlert:  (data: any)                  => api.post('/alerts/alerts', data),
  updateAlert:  (id: string, data: any)      => api.patch(`/alerts/alerts/${id}`, data),
  bulkUpdate:   (ids: string[], status: string) =>
    api.post('/alerts/alerts/bulk-update', { ids, status }),
  stats:        ()                           => api.get('/alerts/alerts/stats/summary'),
  listRules:    ()                           => api.get('/alerts/rules'),
  getRule:      (id: string)                 => api.get(`/alerts/rules/${id}`),
  createRule:   (data: any)                  => api.post('/alerts/rules', data),
  updateRule:   (id: string, data: any)      => api.patch(`/alerts/rules/${id}`, data),
  deleteRule:   (id: string)                 => api.delete(`/alerts/rules/${id}`),
  listChannels: ()                           => api.get('/alerts/channels'),
  createChannel:(data: any)                  => api.post('/alerts/channels', data),
};

// Geo
export const geoApi = {
  listZones:          ()                               => api.get('/geo/zones'),
  getZone:            (id: string)                     => api.get(`/geo/zones/${id}`),
  createZone:         (data: any)                      => api.post('/geo/zones', data),
  updateZone:         (id: string, d: any)             => api.patch(`/geo/zones/${id}`, d),
  deleteZone:         (id: string)                     => api.delete(`/geo/zones/${id}`),
  zoneContains:       (id: string, point: { lat: number; lon: number }) =>
    api.post(`/geo/zones/${id}/contains`, point),
  listLocations:      (limit = 100)                    => api.get('/geo/locations', { params: { limit } }),
  updateLocation:     (entityId: string, data: any)    => api.post(`/geo/locations/${entityId}`, data),
  analyseTrajectory:  (data: any)                      => api.post('/geo/trajectory/analyse', data),
  heatmap:            (data: any)                      => api.post('/geo/heatmap', data),
  cluster:            (points: any[], eps?: number)    => api.post('/geo/cluster', { points, eps }),
  distanceMatrix:     (points: any[], unit?: string)   => api.post('/geo/distance-matrix', { points, unit }),
  proximity:          (lat: number, lon: number, radiusKm: number, limit = 50) =>
    api.get('/geo/proximity', { params: { lat, lon, radius_km: radiusKm, limit } }),
  geocode:            (query: string)                  => api.get('/geo/geocode', { params: { q: query } }),
};

// Collaboration
export const collabApi = {
  listTeams:          ()                               => api.get('/collab/teams'),
  getTeam:            (id: string)                     => api.get(`/collab/teams/${id}`),
  createTeam:         (data: any)                      => api.post('/collab/teams', data),
  updateTeam:         (id: string, d: any)             => api.patch(`/collab/teams/${id}`, d),
  addMember:          (teamId: string, userId: string, role?: string) =>
    api.post(`/collab/teams/${teamId}/members`, { user_id: userId, role }),
  removeMember:       (teamId: string, userId: string) =>
    api.delete(`/collab/teams/${teamId}/members/${userId}`),
  listWorkspaces:     ()                               => api.get('/collab/workspaces'),
  createWorkspace:    (data: any)                      => api.post('/collab/workspaces', data),
  listAnnotations:    (entityId?: string)              =>
    api.get('/collab/annotations', { params: { entity_id: entityId } }),
  getAnnotation:      (id: string)                     => api.get(`/collab/annotations/${id}`),
  createAnnotation:   (data: any)                      => api.post('/collab/annotations', data),
  updateAnnotation:   (id: string, d: any)             => api.patch(`/collab/annotations/${id}`, d),
  deleteAnnotation:   (id: string)                     => api.delete(`/collab/annotations/${id}`),
  annotationHistory:  (id: string)                     => api.get(`/collab/annotations/${id}/history`),
  listComments:       (targetId: string)               =>
    api.get('/collab/comments', { params: { target_id: targetId } }),
  createComment:      (data: any)                      => api.post('/collab/comments', data),
  listAnalyses:       ()                               => api.get('/collab/analyses'),
  getAnalysis:        (id: string)                     => api.get(`/collab/analyses/${id}`),
  createAnalysis:     (data: any)                      => api.post('/collab/analyses', data),
  forkAnalysis:       (id: string)                     => api.post(`/collab/analyses/${id}/fork`),
  activityFeed:       (limit = 50)                     => api.get('/collab/activity', { params: { limit } }),
};

// Export
export const exportApi = {
  exportData:  (data: any[], format = 'csv', filename = 'export', columns?: string[]) =>
    api.post('/export/export', { data, format, filename, columns }, { responseType: 'blob' }),
  exportCsv:   (data: any[], filename = 'export') => exportApi.exportData(data, 'csv', filename),
  exportExcel: (data: any[], filename = 'export') => exportApi.exportData(data, 'excel', filename),
  exportPdf:   (data: any[], filename = 'export') => exportApi.exportData(data, 'pdf', filename),
  listJobs:    ()           => api.get('/export/jobs'),
  createJob:   (data: any)  => api.post('/export/jobs', data),
  deleteJob:   (id: string) => api.delete(`/export/jobs/${id}`),
  history:     (limit = 50) => api.get('/export/history', { params: { limit } }),
};

// Notification
export const notifApi = {
  send:             (data: any)               => api.post('/notify/send', data),
  sendBulk:         (notifications: any[])    => api.post('/notify/send/bulk', { notifications }),
  listNotifications:(userId: string, params?: { status?: string; limit?: number }) =>
    api.get('/notify/notifications', { params: { user_id: userId, ...params } }),
  markRead:         (id: string)              => api.patch(`/notify/notifications/${id}/read`),
  listTemplates:    ()                        => api.get('/notify/templates'),
  createTemplate:   (data: any)               => api.post('/notify/templates', data),
  previewTemplate:  (id: string, vars: any)   => api.post(`/notify/templates/${id}/preview`, vars),
  listChannels:     ()                        => api.get('/notify/channels'),
  createChannel:    (data: any)               => api.post('/notify/channels', data),
  getPreferences:   (userId: string)          => api.get(`/notify/preferences/${userId}`),
  updatePreferences:(userId: string, data: any) => api.put(`/notify/preferences/${userId}`, data),
  subscribe:        (userId: string, topic: string) =>
    api.post('/notify/subscriptions', { user_id: userId, topic }),
  unsubscribe:      (userId: string, topic: string) =>
    api.delete(`/notify/subscriptions/${userId}/${topic}`),
};