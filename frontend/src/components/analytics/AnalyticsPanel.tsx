import React, { useState } from 'react';
import { analyticsApi } from '../../api/client';

interface DescribeResult { [col: string]: { count: number; mean: number; std: number; min: number; max: number; p25: number; p50: number; p75: number } }

const SAMPLE_DATA = [
  { value: 12.5, score: 88, count: 3 },
  { value: 7.2,  score: 72, count: 5 },
  { value: 15.1, score: 91, count: 2 },
  { value: 3.4,  score: 55, count: 8 },
  { value: 22.0, score: 95, count: 1 },
];

export default function AnalyticsPanel() {
  const [tab,        setTab]        = useState<'describe' | 'cluster' | 'anomaly'>('describe');
  const [rawData,    setRawData]    = useState(JSON.stringify(SAMPLE_DATA, null, 2));
  const [dataError,  setDataError]  = useState<string | null>(null);
  const [result,     setResult]     = useState<any>(null);
  const [loading,    setLoading]    = useState(false);
  const [error,      setError]      = useState<string | null>(null);
  // cluster params
  const [nClusters, setNClusters]   = useState(3);
  const [features,  setFeatures]    = useState('value,score');
  // anomaly params
  const [anomalySeries, setAnom]    = useState('12.5,7.2,99.9,3.4,22.0,4.1,1200');

  const parseData = (): any[] | null => {
    try {
      const d = JSON.parse(rawData);
      setDataError(null);
      return Array.isArray(d) ? d : null;
    } catch { setDataError('JSON invalide'); return null; }
  };

  const runDescribe = async () => {
    const data = parseData();
    if (!data) return;
    setLoading(true); setError(null); setResult(null);
    try {
      const { data: res } = await analyticsApi.describe(data);
      setResult(res);
    } catch (e: any) { setError(e.response?.data?.detail ?? e.message); }
    finally { setLoading(false); }
  };

  const runCluster = async () => {
    const data = parseData();
    if (!data) return;
    const featureCols = features.split(',').map((f) => f.trim()).filter(Boolean);
    setLoading(true); setError(null); setResult(null);
    try {
      const { data: res } = await analyticsApi.cluster({ data, n_clusters: nClusters, features: featureCols });
      setResult(res);
    } catch (e: any) { setError(e.response?.data?.detail ?? e.message); }
    finally { setLoading(false); }
  };

  const runAnomaly = async () => {
    const nums = anomalySeries.split(',').map(Number).filter((n) => !isNaN(n));
    setLoading(true); setError(null); setResult(null);
    try {
      const { data: res } = await analyticsApi.anomalies(nums);
      setResult(res);
    } catch (e: any) { setError(e.response?.data?.detail ?? e.message); }
    finally { setLoading(false); }
  };

  const handleRun = () => {
    if (tab === 'describe') runDescribe();
    else if (tab === 'cluster') runCluster();
    else runAnomaly();
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 20 }}>Analytique</h1>
        <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: 13 }}>Statistiques descriptives, clustering et détection d'anomalies</p>
      </div>

      {/* Tabs */}
      <div style={{ display: 'flex', gap: 4 }}>
        {([['describe', 'Statistiques'], ['cluster', 'Clustering K-Means'], ['anomaly', 'Anomalies']] as [string, string][]).map(([key, label]) => (
          <button key={key} className={`btn btn-sm ${tab === key ? 'btn-primary' : 'btn-ghost'}`}
                  onClick={() => { setTab(key as any); setResult(null); setError(null); }}>
            {label}
          </button>
        ))}
      </div>

      <div className="grid-2" style={{ alignItems: 'start' }}>
        {/* Input */}
        <div className="card">
          {tab !== 'anomaly' && (
            <>
              <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Données (JSON array)</h3>
              <textarea
                className="form-input"
                rows={10}
                value={rawData}
                onChange={(e) => setRawData(e.target.value)}
                style={{ resize: 'vertical', fontFamily: 'var(--font-mono)', fontSize: 12 }}
              />
              {dataError && <p style={{ color: 'var(--color-danger)', fontSize: 12, margin: '4px 0' }}>{dataError}</p>}
            </>
          )}

          {tab === 'cluster' && (
            <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">Nombre de clusters</label>
                <input className="form-input" type="number" min={2} max={20} value={nClusters}
                       onChange={(e) => setNClusters(+e.target.value)} />
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">Colonnes features (séparées par virgule)</label>
                <input className="form-input" value={features} onChange={(e) => setFeatures(e.target.value)} placeholder="col1,col2" />
              </div>
            </div>
          )}

          {tab === 'anomaly' && (
            <div>
              <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Série numérique (valeurs séparées par virgule)</h3>
              <textarea
                className="form-input"
                rows={4}
                value={anomalySeries}
                onChange={(e) => setAnom(e.target.value)}
                style={{ fontFamily: 'var(--font-mono)', fontSize: 12, resize: 'vertical' }}
                placeholder="12.5, 7.2, 99.9, 3.4"
              />
              <p style={{ color: 'var(--text-muted)', fontSize: 12, marginTop: 6 }}>
                {anomalySeries.split(',').filter((s) => !isNaN(Number(s.trim()))).length} valeurs
              </p>
            </div>
          )}

          <button className="btn btn-primary" style={{ marginTop: 16 }} onClick={handleRun} disabled={loading}>
            {loading ? <span className="spinner" style={{ width: 14, height: 14 }} /> : 'Analyser'}
          </button>
        </div>

        {/* Results */}
        <div className="card">
          <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Résultats</h3>
          {error && <div style={{ background: 'rgba(239,68,68,.12)', color: '#f87171', borderRadius: 6, padding: '8px 12px', fontSize: 13, marginBottom: 12 }}>{error}</div>}
          {result ? (
            <pre style={{ fontSize: 11, color: 'var(--text-secondary)', overflow: 'auto', maxHeight: 440, margin: 0, fontFamily: 'var(--font-mono)' }}>
              {JSON.stringify(result, null, 2)}
            </pre>
          ) : (
            <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Lancez une analyse pour voir les résultats</p>
          )}
        </div>
      </div>
    </div>
  );
}
