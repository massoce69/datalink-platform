import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { alertsApi, searchApi } from '../../api/client';

interface StatCard { label: string; value: string | number; icon: string; color: string; path: string; }

interface AlertItem {
  id: string;
  title: string;
  severity: 'critical' | 'high' | 'medium' | 'low';
  status: string;
  created_at: string;
}

interface Stats { total_alerts: number; by_severity: Record<string, number>; by_status: Record<string, number>; }

export default function Dashboard() {
  const navigate = useNavigate();
  const [stats, setStats]   = useState<Stats | null>(null);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      alertsApi.stats(),
      alertsApi.listAlerts(10, 0),
    ]).then(([s, a]) => {
      setStats(s.data);
      setAlerts(a.data?.slice(0, 8) ?? []);
    }).catch(console.error).finally(() => setLoading(false));
  }, []);

  const cards: StatCard[] = [
    { label: 'Alertes critiques', value: stats?.by_severity?.critical ?? '–', icon: '🔴', color: 'var(--color-critical)', path: '/alerts' },
    { label: 'Alertes actives',   value: stats?.by_status?.open ?? '–',       icon: '🔔', color: 'var(--color-warning)',  path: '/alerts' },
    { label: 'Total alertes',     value: stats?.total_alerts ?? '–',           icon: '📊', color: 'var(--color-primary)',  path: '/alerts' },
    { label: 'Résolues',          value: stats?.by_status?.resolved ?? '–',   icon: '✅', color: 'var(--color-success)',  path: '/alerts' },
  ];

  const severityBadge = (sev: string) => <span className={`badge badge-${sev}`}>{sev}</span>;

  const quickLinks = [
    { label: 'Graphe de connaissances', icon: '🕸️', path: '/graph' },
    { label: 'Carte géospatiale',       icon: '🌍', path: '/map' },
    { label: 'Timeline',                icon: '📅', path: '/timeline' },
    { label: 'Recherche fédérée',       icon: '🔍', path: '/search' },
    { label: 'Collaboration',           icon: '🤝', path: '/collaborate' },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 22, color: 'var(--text-primary)' }}>Tableau de bord</h1>
        <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: 13 }}>Vue d'ensemble de la plateforme en temps réel</p>
      </div>

      {/* Stat cards */}
      <div className="grid-4">
        {cards.map((c) => (
          <div key={c.label} className="stat-card" style={{ cursor: 'pointer' }} onClick={() => navigate(c.path)}>
            <div style={{ fontSize: 28 }}>{c.icon}</div>
            <div>
              <div style={{ fontSize: 28, fontWeight: 700, color: c.color, lineHeight: 1 }}>
                {loading ? <span className="spinner" style={{ width: 20, height: 20 }} /> : c.value}
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>{c.label}</div>
            </div>
          </div>
        ))}
      </div>

      <div className="grid-2">
        {/* Recent alerts */}
        <div className="card">
          <h3 style={{ margin: '0 0 16px', fontSize: 15 }}>Alertes récentes</h3>
          {loading ? (
            <div style={{ display: 'flex', justifyContent: 'center', padding: 24 }}><span className="spinner" /></div>
          ) : alerts.length === 0 ? (
            <p style={{ color: 'var(--text-muted)', textAlign: 'center', padding: 24 }}>Aucune alerte</p>
          ) : (
            <table className="table">
              <thead><tr><th>Titre</th><th>Sévérité</th><th>Statut</th></tr></thead>
              <tbody>
                {alerts.map((a) => (
                  <tr key={a.id} style={{ cursor: 'pointer' }} onClick={() => navigate('/alerts')}>
                    <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{a.title}</td>
                    <td>{severityBadge(a.severity)}</td>
                    <td><span className="chip">{a.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Quick links */}
        <div className="card">
          <h3 style={{ margin: '0 0 16px', fontSize: 15 }}>Navigation rapide</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {quickLinks.map((l) => (
              <button key={l.path} className="btn btn-ghost" style={{ justifyContent: 'flex-start', gap: 10 }} onClick={() => navigate(l.path)}>
                <span>{l.icon}</span> {l.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
