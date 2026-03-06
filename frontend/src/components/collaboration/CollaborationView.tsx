import React, { useEffect, useState, useCallback } from 'react';
import { collabApi } from '../../api/client';
import { useAuthStore } from '../../store/auth.store';

interface Annotation { id: string; entity_id: string; content: string; tags?: string[]; created_by: string; created_at: string; }
interface Analysis   { id: string; title: string; description: string; created_by: string; created_at: string; }
interface Team       { id: string; name: string; members: string[]; }

export default function CollaborationView() {
  const { user } = useAuthStore();
  const [tab, setTab]             = useState<'annotations' | 'analyses' | 'teams'>('annotations');
  const [annotations, setAnnot]   = useState<Annotation[]>([]);
  const [analyses, setAnalyses]   = useState<Analysis[]>([]);
  const [teams, setTeams]         = useState<Team[]>([]);
  const [loading, setLoading]     = useState(false);

  // Annotation form
  const [newAnnot, setNewAnnot]   = useState({ entity_id: '', content: '', tags: '' });
  // Analysis form
  const [newAnalysis, setNewAnal] = useState({ title: '', description: '' });
  // Team form
  const [newTeam, setNewTeam]     = useState({ name: '' });

  const reload = useCallback(() => {
    setLoading(true);
    Promise.all([
      collabApi.listAnnotations(undefined),
      collabApi.listAnalyses(),
      collabApi.listTeams(),
    ]).then(([a, an, t]) => {
      setAnnot(Array.isArray(a.data) ? a.data : []);
      setAnalyses(Array.isArray(an.data) ? an.data : []);
      setTeams(Array.isArray(t.data) ? t.data : []);
    }).catch(console.error).finally(() => setLoading(false));
  }, []);

  useEffect(() => { reload(); }, [reload]);

  const createAnnotation = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await collabApi.createAnnotation({ ...newAnnot, tags: newAnnot.tags.split(',').map((t) => t.trim()).filter(Boolean), created_by: user?.username ?? 'unknown' });
      setNewAnnot({ entity_id: '', content: '', tags: '' });
      reload();
    } catch (err) { console.error(err); }
  };

  const createAnalysis = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await collabApi.createAnalysis({ ...newAnalysis, created_by: user?.username ?? 'unknown' });
      setNewAnal({ title: '', description: '' });
      reload();
    } catch (err) { console.error(err); }
  };

  const createTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await collabApi.createTeam({ name: newTeam.name, members: [] });
      setNewTeam({ name: '' });
      reload();
    } catch (err) { console.error(err); }
  };

  const fmt = (iso: string) => new Date(iso).toLocaleDateString('fr-FR');

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <h1 style={{ margin: 0, fontSize: 20 }}>Collaboration &amp; annotations</h1>

      {/* Tabs */}
      <div style={{ display: 'flex', gap: 4 }}>
        {(['annotations', 'analyses', 'teams'] as const).map((t) => (
          <button key={t} className={`btn btn-sm ${tab === t ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setTab(t)}>
            {t === 'annotations' ? '🗒 Annotations' : t === 'analyses' ? '📂 Analyses' : '👥 Équipes'}
          </button>
        ))}
        <button className="btn btn-ghost btn-sm btn-icon" onClick={reload} title="Actualiser">🔄</button>
      </div>

      {loading ? <div style={{ display: 'flex', justifyContent: 'center', padding: 40 }}><span className="spinner" /></div> : null}

      {/* Annotations */}
      {tab === 'annotations' && !loading && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <h3 style={{ margin: 0, fontSize: 14 }}>Annotations ({annotations.length})</h3>
            {annotations.length === 0 && <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Aucune annotation</p>}
            {annotations.map((a) => (
              <div key={a.id} className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                  <span className="chip" style={{ fontSize: 10 }}>Entité: {a.entity_id}</span>
                  <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>{fmt(a.created_at)} · {a.created_by}</span>
                </div>
                <p style={{ margin: 0, fontSize: 13 }}>{a.content}</p>
                {a.tags && a.tags.length > 0 && (
                  <div style={{ marginTop: 6, display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                    {a.tags.map((tag) => <span key={tag} className="chip" style={{ fontSize: 10 }}>{tag}</span>)}
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="card">
            <h3 style={{ margin: '0 0 16px', fontSize: 14 }}>Nouvelle annotation</h3>
            <form onSubmit={createAnnotation} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="form-group">
                <label className="form-label">ID Entité</label>
                <input className="form-input" value={newAnnot.entity_id} onChange={(e) => setNewAnnot((p) => ({ ...p, entity_id: e.target.value }))} required />
              </div>
              <div className="form-group">
                <label className="form-label">Contenu</label>
                <textarea className="form-input" rows={4} value={newAnnot.content} onChange={(e) => setNewAnnot((p) => ({ ...p, content: e.target.value }))} required style={{ resize: 'vertical' }} />
              </div>
              <div className="form-group">
                <label className="form-label">Tags (séparés par virgule)</label>
                <input className="form-input" value={newAnnot.tags} onChange={(e) => setNewAnnot((p) => ({ ...p, tags: e.target.value }))} placeholder="tag1, tag2" />
              </div>
              <button className="btn btn-primary btn-sm" type="submit">Créer</button>
            </form>
          </div>
        </div>
      )}

      {/* Analyses */}
      {tab === 'analyses' && !loading && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <h3 style={{ margin: 0, fontSize: 14 }}>Analyses partagées ({analyses.length})</h3>
            {analyses.length === 0 && <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Aucune analyse</p>}
            {analyses.map((a) => (
              <div key={a.id} className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <strong style={{ fontSize: 14 }}>{a.title}</strong>
                  <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>{fmt(a.created_at)}</span>
                </div>
                <p style={{ margin: '4px 0', fontSize: 13, color: 'var(--text-secondary)' }}>{a.description}</p>
                <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>Par {a.created_by}</span>
              </div>
            ))}
          </div>
          <div className="card">
            <h3 style={{ margin: '0 0 16px', fontSize: 14 }}>Nouvelle analyse</h3>
            <form onSubmit={createAnalysis} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="form-group">
                <label className="form-label">Titre</label>
                <input className="form-input" value={newAnalysis.title} onChange={(e) => setNewAnal((p) => ({ ...p, title: e.target.value }))} required />
              </div>
              <div className="form-group">
                <label className="form-label">Description</label>
                <textarea className="form-input" rows={4} value={newAnalysis.description} onChange={(e) => setNewAnal((p) => ({ ...p, description: e.target.value }))} required style={{ resize: 'vertical' }} />
              </div>
              <button className="btn btn-primary btn-sm" type="submit">Créer</button>
            </form>
          </div>
        </div>
      )}

      {/* Teams */}
      {tab === 'teams' && !loading && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <h3 style={{ margin: 0, fontSize: 14 }}>Équipes ({teams.length})</h3>
            {teams.length === 0 && <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Aucune équipe</p>}
            {teams.map((t) => (
              <div key={t.id} className="card">
                <strong style={{ fontSize: 14 }}>{t.name}</strong>
                <div style={{ marginTop: 6, display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                  {t.members.length === 0
                    ? <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>Aucun membre</span>
                    : t.members.map((m) => <span key={m} className="chip" style={{ fontSize: 11 }}>{m}</span>)
                  }
                </div>
              </div>
            ))}
          </div>
          <div className="card">
            <h3 style={{ margin: '0 0 16px', fontSize: 14 }}>Nouvelle équipe</h3>
            <form onSubmit={createTeam} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="form-group">
                <label className="form-label">Nom de l'équipe</label>
                <input className="form-input" value={newTeam.name} onChange={(e) => setNewTeam({ name: e.target.value })} required />
              </div>
              <button className="btn btn-primary btn-sm" type="submit">Créer</button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
