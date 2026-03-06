import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useAuthStore } from './store/auth.store';
import Layout from './components/layout/Layout';
import LoginPage from './components/layout/LoginPage';
import Dashboard from './components/dashboard/Dashboard';
import GraphExplorer from './components/graph/GraphExplorer';
import GeoMap from './components/map/GeoMap';
import TimelineView from './components/timeline/TimelineView';
import SearchPanel from './components/search/SearchPanel';
import AlertsPanel from './components/alerts/AlertsPanel';
import CollaborationView from './components/collaboration/CollaborationView';
import AnalyticsPanel from './components/analytics/AnalyticsPanel';
import MLPanel from './components/ml/MLPanel';
import IngestionPanel from './components/ingestion/IngestionPanel';
import ExportPanel from './components/export/ExportPanel';
import ErrorBoundary from './components/layout/ErrorBoundary';

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const token = useAuthStore((s) => s.token);
  return token ? <>{children}</> : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <ErrorBoundary>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/*"
            element={
              <PrivateRoute>
                <Layout>
                  <Routes>
                    <Route path="/"            element={<Dashboard />} />
                    <Route path="/graph"       element={<GraphExplorer />} />
                    <Route path="/map"         element={<GeoMap />} />
                    <Route path="/timeline"    element={<TimelineView />} />
                    <Route path="/search"      element={<SearchPanel />} />
                    <Route path="/alerts"      element={<AlertsPanel />} />
                    <Route path="/collaborate" element={<CollaborationView />} />
                    <Route path="/analytics"   element={<AnalyticsPanel />} />
                    <Route path="/ml"          element={<MLPanel />} />
                    <Route path="/ingestion"   element={<IngestionPanel />} />
                    <Route path="/export"      element={<ExportPanel />} />
                    <Route path="*"            element={<Navigate to="/" replace />} />
                  </Routes>
                </Layout>
              </PrivateRoute>
            }
          />
        </Routes>
      </ErrorBoundary>
    </BrowserRouter>
  );
}
