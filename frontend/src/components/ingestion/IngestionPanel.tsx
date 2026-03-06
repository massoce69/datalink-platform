import React, { useEffect, useState, useCallback, useRef } from 'react';
import { ingestionApi } from '../../api/client';

type IngTab = 'connectors' | 'jobs' | 'upload';

interface Connector { id: string; name: string; type: string; url?: string; status: string; created_at: string; }
interface Job { id: string; connector_id?: string; status: string; records_processed?: number; created_at: string; }

export default function IngestionPanel() {
  const [tab,         setTab]       = useState<IngTab>('connectors');
  const [connectors,  setConn]      = useState<Connector[]>([]);
  const [jobs,        setJobs]       = useState<Job[]>([]);
  const [loading,     setLoading]   = useState(false);
  const [error,       setError]     = useState<string | null>(null);
  const [success,     setSuccess]   = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  // New connector form
  const [form, setForm] = useState({ name: '', type: 'http', url: '', method: 'GET', entity_type: 'entity', schedule: '' });

  const reload = useCallback(() => {
    setLoading(true);
    Promise.all([ingestionApi.listConnectors(), ingestionApi.listJobs(20, 0)])
      .then(([c, j]) => {
        setConn(Array.isArray(c.data) ? c.data : []);
        setJobs(Array.isArray(j.data) ? j.data : []);
      }).catch(console.error).finally(() => setLoading(false));
  }, []);

  useEffect(() => { reload(); }, [reload]);

  const createConnector = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null); setSuccess(null);
    try {
      await ingestionApi.createConnector(form);
      setSuccess('Connecteur créé avec succès');
      setForm({ name: '', type: 'http', url: '', method: 'GET', entity_type: 'entity', schedule: '' });
      reload();
    } catch (err: any) { setError(err.response?.data?.detail ?? err.message); }
  };

  const triggerJob = async (connId: string) => {
    try {
      await ingestionApi.triggerJob(connId);
      setSuccess('Job déclenché');
      setTimeout(() => reload(), 1000);
    } catch (err: any) { setError(err.message); }
  };

  const deleteConnector = async (id: string) => {
    try { await ingestionApi.deleteConnector(id); reload(); }
    catch (err: any) { setError(err.message); }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true); setError(null); setSuccess(null);
    try {
      const { data } = await ingestionApi.uploadFile(file, form.entity_type || 'entity');
      setSuccess(`Import réussi: ${data.processed ?? '?'} enregistrements`);
    } catch (err: any) { setError(err.response?.data?.detail ?? err.message); }
    finally { setLoading(false); if (fileRef.current) fileRef.current.value = ''; }
  };

  const statusColor = (s: string) => {
    if (s === 'success' || s === 'active') return 'var(--color-success)';
    if (s === 'running') return 'var(--color-warning)';
    if (s === 'error' || s === 'failed') return 'var(--color-danger)';
    return 'var(--text-muted)';
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 20 }}>Ingestion de données</h1>
        <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: 13 }}>
          {connectors.length} connecteurs · {jobs.length} jobs récents
        </p>
      </div>

      {(error || success) && (
        <div style={{
          background: error ? 'rgba(239,68,68,.12)' : 'rgba(16,185,129,.12)',
          color: error ? '#f87171' : '#34d399',
          borderRadius: 6, padding: '8px 12px', fontSize: 13
        }}>
          {error ?? success}
        </div>
      )}

      <div style={{ display: 'flex', gap: 4 }}>
        {([['connectors', 'Connecteurs'], ['jobs', 'Jobs'], ['upload', 'Import fichier']] as [IngTab, string][]).map(([k, l]) => (
          <button key={k} className={`btn btn-sm ${tab === k ? 'btn-primary' : 'btn-ghost'}`}
                  onClick={() => { setTab(k); setError(null); setSuccess(null); }}>
            {l}
          </button>
        ))}
        <button className="btn btn-ghost btn-sm btn-icon" onClick={reload} title="Actualiser">🔄</button>
      </div>

      {/* Connectors */}
      {tab === 'connectors' && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div className="card">
            <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Connecteurs ({connectors.length})</h3>
            {loading ? <div style={{ display: 'flex', justifyContent: 'center', padding: 20 }}><span className="spinner" /></div> :
            connectors.length === 0 ? <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Aucun connecteur</p> :
            connectors.map((c) => (
              <div key={c.id} className="card" style={{ marginBottom: 8 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div>
                    <strong style={{ fontSize: 14 }}>{c.name}</strong>
                    <div style={{ display: 'flex', gap: 6, marginTop: 4 }}>
                      <span className="chip" style={{ fontSize: 10 }}>{c.type}</span>
                      <span style={{ fontSize: 11, color: statusColor(c.status) }}>● {c.status}</span>
                    </div>
                    {c.url && <p style={{ margin: '4px 0 0', fontSize: 11, color: 'var(--text-muted)', wordBreak: 'break-all' }}>{c.url}</p>}
                  </div>
                  <div style={{ display: 'flex', gap: 4 }}>
                    <button className="btn btn-sm btn-primary" onClick={() => triggerJob(c.id)}>▶ Run</button>
                    <button className="btn btn-ghost btn-sm" style={{ color: 'var(--color-danger)' }}
                            onClick={() => deleteConnector(c.id)}>✕</button>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="card">
            <h3 style={{ margin: '0 0 16px', fontSize: 14 }}>Nouveau connecteur</h3>
            <form onSubmit={createConnector} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">Nom</label>
                <input className="form-input" value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} required />
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">Type</label>
                <select className="form-input form-select" value={form.type} onChange={(e) => setForm((p) => ({ ...p, type: e.target.value }))}>
                  {['http', 'csv', 'json', 'ftp', 'api_rest', 'kafka'].map((t) => <option key={t}>{t}</option>)}
                </select>
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">URL source</label>
                <input className="form-input" value={form.url} onChange={(e) => setForm((p) => ({ ...p, url: e.target.value }))} placeholder="https://..." />
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">Type d'entité cible</label>
                <select className="form-input form-select" value={form.entity_type} onChange={(e) => setForm((p) => ({ ...p, entity_type: e.target.value }))}>
                  {['entity', 'person', 'organisation', 'location', 'event', 'document'].map((t) => <option key={t}>{t}</option>)}
                </select>
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">Planification (optionnel)</label>
                <select className="form-input form-select" value={form.schedule} onChange={(e) => setForm((p) => ({ ...p, schedule: e.target.value }))}>
                  <option value="">Manuel</option>
                  <option value="hourly">Toutes les heures</option>
                  <option value="daily">Quotidien</option>
                  <option value="weekly">Hebdomadaire</option>
                </select>
              </div>
              <button className="btn btn-primary btn-sm" type="submit">Créer</button>
            </form>
          </div>
        </div>
      )}

      {/* Jobs */}
      {tab === 'jobs' && (
        <div className="card">
          <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Jobs récents ({jobs.length})</h3>
          {loading ? <div style={{ display: 'flex', justifyContent: 'center', padding: 32 }}><span className="spinner" /></div> :
          jobs.length === 0 ? <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Aucun job</p> : (
            <table className="table">
              <thead>
                <tr><th>ID</th><th>Connecteur</th><th>Statut</th><th>Enregistrements</th><th>Date</th></tr>
              </thead>
              <tbody>
                {jobs.map((j) => (
                  <tr key={j.id}>
                    <td style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{j.id.slice(0, 8)}…</td>
                    <td style={{ color: 'var(--text-muted)' }}>{j.connector_id?.slice(0, 8) ?? '—'}</td>
                    <td><span style={{ color: statusColor(j.status), fontSize: 12 }}>● {j.status}</span></td>
                    <td>{j.records_processed ?? '—'}</td>
                    <td style={{ color: 'var(--text-muted)', fontSize: 11 }}>{new Date(j.created_at).toLocaleString('fr-FR')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Upload */}
      {tab === 'upload' && (
        <div className="card" style={{ maxWidth: 480 }}>
          <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Import de fichier (CSV/JSON)</h3>
          <div className="form-group">
            <label className="form-label">Type d'entité cible</label>
            <select className="form-input form-select" value={form.entity_type} onChange={(e) => setForm((p) => ({ ...p, entity_type: e.target.value }))}>
              {['entity', 'person', 'organisation', 'location', 'event', 'document'].map((t) => <option key={t}>{t}</option>)}
            </select>
          </div>
          <div style={{ border: '2px dashed var(--border)', borderRadius: 'var(--radius-lg)', padding: 32, textAlign: 'center', cursor: 'pointer' }}
               onClick={() => fileRef.current?.click()}>
            <div style={{ fontSize: 32, marginBottom: 8 }}>📁</div>
            <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: 13 }}>Cliquez pour sélectionner un fichier CSV ou JSON</p>
            <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: 11 }}>Taille max : 50 Mio</p>
          </div>
          <input ref={fileRef} type="file" accept=".csv,.json,.ndjson" style={{ display: 'none' }} onChange={handleUpload} />
          {loading && <div style={{ display: 'flex', justifyContent: 'center', marginTop: 16 }}><span className="spinner" /></div>}
        </div>
      )}
    </div>
  );
}
