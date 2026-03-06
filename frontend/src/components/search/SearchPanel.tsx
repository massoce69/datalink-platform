import React, { useState, useCallback, useRef } from 'react';
import { searchApi } from '../../api/client';

type Tab = 'all' | 'entities' | 'alerts' | 'documents' | 'geo';

interface Hit { _id: string; _score: number; _source: Record<string, any>; highlight?: Record<string, string[]>; }

export default function SearchPanel() {
  const [query, setQuery]         = useState('');
  const [tab, setTab]             = useState<Tab>('all');
  const [hits, setHits]           = useState<Hit[]>([]);
  const [suggestions, setSugg]    = useState<string[]>([]);
  const [loading, setLoading]     = useState(false);
  const [total, setTotal]         = useState(0);
  const [showSugg, setShowSugg]   = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const doSearch = useCallback(async (q: string, t: Tab) => {
    if (!q.trim()) { setHits([]); setTotal(0); return; }
    setLoading(true);
    try {
      const { data } = await searchApi.search(q, 20, 0, t === 'all' ? undefined : t);
      setHits(data.hits?.hits ?? []);
      setTotal(data.hits?.total?.value ?? data.hits?.total ?? 0);
    } catch (err: any) { console.error(err); }
    finally { setLoading(false); }
  }, []);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = e.target.value;
    setQuery(v);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      doSearch(v, tab);
      if (v.length >= 2) {
        searchApi.suggest(v).then(({ data }) => {
          setSugg(data?.suggestions ?? []);
          setShowSugg(true);
        }).catch(() => {});
      } else { setSugg([]); setShowSugg(false); }
    }, 300);
  };

  const handleTabChange = (t: Tab) => { setTab(t); doSearch(query, t); };

  const pickSugg = (s: string) => { setQuery(s); setShowSugg(false); doSearch(s, tab); };

  const renderHighlight = (hit: Hit) => {
    if (!hit.highlight) return null;
    const fragments = Object.values(hit.highlight).flat().slice(0, 2);
    return fragments.map((f, i) => (
      <p key={i} style={{ margin: '4px 0', fontSize: 12, color: 'var(--text-secondary)' }}
         dangerouslySetInnerHTML={{ __html: `…${f}…` }} />
    ));
  };

  const tabs: { key: Tab; label: string }[] = [
    { key: 'all', label: 'Tous' }, { key: 'entities', label: 'Entités' },
    { key: 'alerts', label: 'Alertes' }, { key: 'documents', label: 'Documents' }, { key: 'geo', label: 'Geo' },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <h1 style={{ margin: 0, fontSize: 20 }}>Recherche fédérée</h1>

      {/* Search bar with suggestions */}
      <div style={{ position: 'relative', maxWidth: 640 }}>
        <input
          className="form-input"
          style={{ width: '100%', fontSize: 16, padding: '10px 14px' }}
          placeholder="Recherche globale: entités, alertes, documents, lieux…"
          value={query}
          onChange={handleChange}
          onFocus={() => suggestions.length && setShowSugg(true)}
          onBlur={() => setTimeout(() => setShowSugg(false), 150)}
          autoFocus
        />
        {showSugg && suggestions.length > 0 && (
          <div style={{ position: 'absolute', top: '100%', left: 0, right: 0, background: 'var(--bg-elevated)', border: '1px solid var(--border-color)', borderRadius: 'var(--radius)', zIndex: 100, overflow: 'hidden' }}>
            {suggestions.map((s, i) => (
              <div key={i} style={{ padding: '8px 14px', cursor: 'pointer', fontSize: 13, color: 'var(--text-secondary)' }}
                   onMouseDown={() => pickSugg(s)}>
                🔍 {s}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Tabs */}
      <div style={{ display: 'flex', gap: 4 }}>
        {tabs.map((t) => (
          <button key={t.key} className={`btn btn-sm ${tab === t.key ? 'btn-primary' : 'btn-ghost'}`} onClick={() => handleTabChange(t.key)}>
            {t.label}
          </button>
        ))}
      </div>

      {/* Results */}
      {loading ? (
        <div style={{ display: 'flex', justifyContent: 'center', padding: 48 }}><span className="spinner" /></div>
      ) : hits.length > 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 0 }}>
          <p style={{ color: 'var(--text-muted)', fontSize: 12, marginBottom: 12 }}>{total} résultats trouvés</p>
          {hits.map((hit) => (
            <div key={hit._id} className="card" style={{ marginBottom: 8 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 4 }}>
                <strong style={{ fontSize: 14 }}>
                  {hit._source.label ?? hit._source.title ?? hit._source.name ?? hit._id}
                </strong>
                <span style={{ color: 'var(--text-muted)', fontSize: 10 }}>score: {hit._score?.toFixed(2)}</span>
              </div>
              {hit._source.type && <span className="chip" style={{ marginRight: 6, fontSize: 10 }}>{hit._source.type}</span>}
              {hit._source.severity && <span className={`badge badge-${hit._source.severity}`}>{hit._source.severity}</span>}
              {renderHighlight(hit)}
            </div>
          ))}
        </div>
      ) : query && !loading ? (
        <div style={{ textAlign: 'center', padding: 48, color: 'var(--text-muted)' }}>
          Aucun résultat pour « {query} »
        </div>
      ) : (
        <div style={{ textAlign: 'center', padding: 48, color: 'var(--text-muted)' }}>
          Commencez à saisir pour rechercher dans toute la plateforme
        </div>
      )}
    </div>
  );
}
