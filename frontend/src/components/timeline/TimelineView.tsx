import React, { useEffect, useState } from 'react';
import { alertsApi } from '../../api/client';

interface Alert { id: string; title: string; message: string; severity: string; status: string; created_at: string; source?: string; }

const SEV_COLOR: Record<string, string> = { critical: '#ef4444', high: '#f97316', medium: '#eab308', low: '#22c55e' };

export default function TimelineView() {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [loading, setLoading] = useState(false);
  const [filter, setFilter]   = useState<string>('all');
  const [expanded, setExpanded] = useState<string | null>(null);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo]   = useState('');

  useEffect(() => {
    setLoading(true);
    alertsApi.listAlerts(100, 0).then(({ data }) => {
      setAlerts(Array.isArray(data) ? data.sort((a: Alert, b: Alert) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()) : []);
    }).catch(console.error).finally(() => setLoading(false));
  }, []);

  const visible = alerts.filter((a) => {
    if (filter !== 'all' && a.severity !== filter) return false;
    if (dateFrom && new Date(a.created_at) < new Date(dateFrom)) return false;
    if (dateTo   && new Date(a.created_at) > new Date(dateTo))   return false;
    return true;
  });

  const fmt = (iso: string) => {
    const d = new Date(iso);
    return isNaN(d.getTime()) ? iso : d.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 20 }}>Timeline des événements</h1>
        <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: 13 }}>{visible.length} événements affichés</p>
      </div>

      {/* Filters */}
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
        <div style={{ display: 'flex', gap: 8 }}>
          {['all', 'critical', 'high', 'medium', 'low'].map((s) => (
            <button key={s} className={`btn btn-sm ${filter === s ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setFilter(s)}>
              {s === 'all' ? 'Tous' : s}
            </button>
          ))}
        </div>
        <input className="form-input" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} style={{ width: 160, fontSize: 13 }} />
        <input className="form-input" type="date" value={dateTo}   onChange={(e) => setDateTo(e.target.value)}   style={{ width: 160, fontSize: 13 }} />
        {(dateFrom || dateTo) && (
          <button className="btn btn-ghost btn-sm" onClick={() => { setDateFrom(''); setDateTo(''); }}>✕ Réinitialiser</button>
        )}
      </div>

      {/* Timeline */}
      {loading ? (
        <div style={{ display: 'flex', justifyContent: 'center', padding: 48 }}><span className="spinner" /></div>
      ) : (
        <div className="timeline" style={{ position: 'relative', paddingLeft: 28 }}>
          <div style={{ position: 'absolute', left: 10, top: 0, bottom: 0, width: 2, background: 'var(--border-color)' }} />
          {visible.length === 0 && (
            <p style={{ color: 'var(--text-muted)', textAlign: 'center' }}>Aucun événement</p>
          )}
          {visible.map((a, i) => {
            const color = SEV_COLOR[a.severity] ?? '#64748b';
            const isExp = expanded === a.id;
            return (
              <div key={a.id} style={{ position: 'relative', marginBottom: 16 }}>
                <div style={{ position: 'absolute', left: -22, top: 4, width: 12, height: 12, borderRadius: '50%', background: color, boxShadow: `0 0 6px ${color}88`, zIndex: 1 }} />
                <div className="card" style={{ cursor: 'pointer', borderLeft: `3px solid ${color}` }} onClick={() => setExpanded(isExp ? null : a.id)}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                    <div style={{ flex: 1 }}>
                      <span className={`badge badge-${a.severity}`} style={{ marginRight: 8 }}>{a.severity}</span>
                      <strong style={{ fontSize: 14 }}>{a.title}</strong>
                    </div>
                    <span style={{ color: 'var(--text-muted)', fontSize: 11, whiteSpace: 'nowrap' }}>{fmt(a.created_at)}</span>
                  </div>
                  {isExp && (
                    <div style={{ marginTop: 10, fontSize: 13, color: 'var(--text-secondary)' }}>
                      <p style={{ margin: '0 0 6px' }}>{a.message}</p>
                      {a.source && <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>Source : {a.source}</span>}
                      <span className="chip" style={{ fontSize: 10, marginLeft: 8 }}>{a.status}</span>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
