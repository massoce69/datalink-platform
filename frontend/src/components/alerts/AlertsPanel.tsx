import React, { useEffect, useState, useCallback } from 'react';
import { alertsApi } from '../../api/client';

type Severity = 'critical' | 'high' | 'medium' | 'low';
type Status   = 'open' | 'acknowledged' | 'resolved' | 'false_positive';

interface Alert { id: string; title: string; message: string; severity: Severity; status: Status; rule_id?: string; assignee?: string; created_at: string; updated_at?: string; }
interface Stats { total_alerts: number; by_severity: Record<Severity, number>; by_status: Record<Status, number>; }

const STATUS_ACTIONS: { label: string; next: Status; btn: string }[] = [
  { label: 'Accuser réception', next: 'acknowledged', btn: 'btn-primary' },
  { label: 'Résoudre', next: 'resolved', btn: 'btn-success' },
  { label: 'Faux positif', next: 'false_positive', btn: 'btn-ghost' },
];

export default function AlertsPanel() {
  const [alerts,   setAlerts]   = useState<Alert[]>([]);
  const [stats,    setStats]    = useState<Stats | null>(null);
  const [selected, setSelected] = useState<Alert | null>(null);
  const [loading,  setLoading]  = useState(false);
  const [sevFilter, setSev]     = useState<string>('all');
  const [statFilter, setStat]   = useState<string>('all');

  const reload = useCallback(() => {
    setLoading(true);
    Promise.all([alertsApi.listAlerts(100, 0), alertsApi.stats()])
      .then(([a, s]) => { setAlerts(Array.isArray(a.data) ? a.data : []); setStats(s.data); })
      .catch(console.error).finally(() => setLoading(false));
  }, []);

  useEffect(() => { reload(); }, [reload]);

  const updateStatus = async (id: string, status: Status) => {
    try {
      await alertsApi.updateAlert(id, { status });
      reload();
      if (selected?.id === id) setSelected((p) => p ? { ...p, status } : null);
    } catch (e) { console.error(e); }
  };

  const visible = alerts.filter((a) => {
    if (sevFilter  !== 'all' && a.severity !== sevFilter)  return false;
    if (statFilter !== 'all' && a.status   !== statFilter) return false;
    return true;
  });

  const fmt = (iso: string) => new Date(iso).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 20 }}>Gestion des alertes</h1>
        <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: 13 }}>{visible.length} alertes affichées</p>
      </div>

      {/* Stats */}
      {stats && (
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {(['critical', 'high', 'medium', 'low'] as Severity[]).map((s) => (
            <span key={s} className={`badge badge-${s}`} style={{ fontSize: 12, padding: '4px 10px' }}>
              {s}: {stats.by_severity[s] ?? 0}
            </span>
          ))}
          <span className="chip">Total: {stats.total_alerts}</span>
          <span className="chip">Ouvertes: {stats.by_status.open ?? 0}</span>
          <span className="chip">Résolues: {stats.by_status.resolved ?? 0}</span>
        </div>
      )}

      {/* Filters */}
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', gap: 6 }}>
          {['all', 'critical', 'high', 'medium', 'low'].map((s) => (
            <button key={s} className={`btn btn-sm ${sevFilter === s ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setSev(s)}>
              {s === 'all' ? 'Sévérité' : s}
            </button>
          ))}
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          {['all', 'open', 'acknowledged', 'resolved', 'false_positive'].map((s) => (
            <button key={s} className={`btn btn-sm ${statFilter === s ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setStat(s)}>
              {s === 'all' ? 'Statut' : s}
            </button>
          ))}
        </div>
        <button className="btn btn-ghost btn-sm btn-icon" onClick={reload} title="Actualiser">🔄</button>
      </div>

      <div style={{ display: 'flex', gap: 16, flex: 1 }}>
        {/* Table */}
        <div style={{ flex: 1, overflow: 'auto' }}>
          {loading ? (
            <div style={{ display: 'flex', justifyContent: 'center', padding: 40 }}><span className="spinner" /></div>
          ) : (
            <table className="table">
              <thead>
                <tr><th>Titre</th><th>Sévérité</th><th>Statut</th><th>Date</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {visible.map((a) => (
                  <tr key={a.id} style={{ cursor: 'pointer', background: selected?.id === a.id ? 'var(--bg-elevated)' : '' }}
                      onClick={() => setSelected(a)}>
                    <td style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{a.title}</td>
                    <td><span className={`badge badge-${a.severity}`}>{a.severity}</span></td>
                    <td><span className="chip">{a.status}</span></td>
                    <td style={{ color: 'var(--text-muted)', fontSize: 12 }}>{fmt(a.created_at)}</td>
                    <td onClick={(e) => e.stopPropagation()}>
                      {a.status === 'open' && (
                        <button className="btn btn-sm btn-primary" onClick={() => updateStatus(a.id, 'acknowledged')}>Ack</button>
                      )}
                      {a.status !== 'resolved' && a.status !== 'false_positive' && (
                        <button className="btn btn-sm btn-success" style={{ marginLeft: 4 }} onClick={() => updateStatus(a.id, 'resolved')}>✓</button>
                      )}
                    </td>
                  </tr>
                ))}
                {visible.length === 0 && (
                  <tr><td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)', padding: 32 }}>Aucune alerte</td></tr>
                )}
              </tbody>
            </table>
          )}
        </div>

        {/* Detail panel */}
        {selected && (
          <div className="card" style={{ width: 300, flexShrink: 0, alignSelf: 'flex-start' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
              <h3 style={{ margin: 0, fontSize: 14 }}>Détail</h3>
              <button className="btn btn-ghost btn-sm btn-icon" onClick={() => setSelected(null)}>✕</button>
            </div>
            <div style={{ fontSize: 13, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>TITRE</strong><br />{selected.title}</div>
              <div><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>MESSAGE</strong><br />{selected.message}</div>
              <div style={{ display: 'flex', gap: 8 }}>
                <span className={`badge badge-${selected.severity}`}>{selected.severity}</span>
                <span className="chip">{selected.status}</span>
              </div>
              {selected.assignee && <div><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>ASSIGNÉ À</strong><br />{selected.assignee}</div>}
              <div><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>CRÉÉE LE</strong><br />{fmt(selected.created_at)}</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
                {STATUS_ACTIONS.filter((a) => a.next !== selected.status).map((ac) => (
                  <button key={ac.next} className={`btn btn-sm ${ac.btn}`} onClick={() => updateStatus(selected.id, ac.next)}>
                    {ac.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
