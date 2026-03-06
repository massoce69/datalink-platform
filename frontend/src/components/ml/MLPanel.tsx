import React, { useEffect, useState, useCallback } from 'react';
import { mlApi } from '../../api/client';

type MLTab = 'models' | 'train' | 'predict' | 'nlp';

interface ModelInfo {
  id: string; name: string; algorithm: string; target: string;
  accuracy?: number; r2?: number; created_at: string;
}

const ALGO_OPTIONS = ['RandomForestClassifier', 'LogisticRegression', 'GradientBoostingClassifier', 'SVC', 'LinearRegression', 'RandomForestRegressor'];

const SAMPLE_TRAIN = JSON.stringify({
  data: [
    { age: 25, salary: 35000, label: 0 },
    { age: 32, salary: 55000, label: 1 },
    { age: 47, salary: 80000, label: 1 },
    { age: 22, salary: 28000, label: 0 },
    { age: 38, salary: 62000, label: 1 },
  ],
  target: 'label',
  features: ['age', 'salary'],
  algorithm: 'RandomForestClassifier',
  model_name: 'salary_classifier',
}, null, 2);

export default function MLPanel() {
  const [tab,       setTab]       = useState<MLTab>('models');
  const [models,    setModels]    = useState<ModelInfo[]>([]);
  const [loading,   setLoading]   = useState(false);
  const [error,     setError]     = useState<string | null>(null);
  const [result,    setResult]    = useState<any>(null);

  // train form
  const [trainJson, setTrainJson] = useState(SAMPLE_TRAIN);
  // predict form
  const [selectedModel, selModel] = useState('');
  const [predictJson, setPredJson] = useState(JSON.stringify([{ age: 30, salary: 50000 }], null, 2));
  // NLP
  const [nlpTexts, setNlpTexts]  = useState('La plateforme est excellente.\nLes performances sont décevantes.\nCet outil révolutionne l\'analyse.');
  const [nlpMode, setNlpMode]    = useState<'keywords' | 'sentiment' | 'similarity'>('keywords');

  const loadModels = useCallback(() => {
    setLoading(true);
    mlApi.listModels().then(({ data }) => setModels(Array.isArray(data) ? data : []))
      .catch(console.error).finally(() => setLoading(false));
  }, []);

  useEffect(() => { if (tab === 'models') loadModels(); }, [tab, loadModels]);

  const trainModel = async () => {
    try {
      const body = JSON.parse(trainJson);
      setLoading(true); setError(null); setResult(null);
      const { data } = await mlApi.trainModel(body);
      setResult(data);
      loadModels();
    } catch (e: any) { setError(e.response?.data?.detail ?? e.message); }
    finally { setLoading(false); }
  };

  const runPredict = async () => {
    if (!selectedModel) { setError('Sélectionnez un modèle'); return; }
    try {
      const X = JSON.parse(predictJson);
      setLoading(true); setError(null); setResult(null);
      const { data } = await mlApi.predict({ model_id: selectedModel, X });
      setResult(data);
    } catch (e: any) { setError(e.response?.data?.detail ?? e.message); }
    finally { setLoading(false); }
  };

  const runNlp = async () => {
    const texts = nlpTexts.split('\n').map((t) => t.trim()).filter(Boolean);
    setLoading(true); setError(null); setResult(null);
    try {
      let res;
      if (nlpMode === 'keywords')   res = await mlApi.extractKeywords(texts);
      else if (nlpMode === 'sentiment') res = await mlApi.sentiment(texts);
      else                          res = await mlApi.similarity(texts);
      setResult(res.data);
    } catch (e: any) { setError(e.response?.data?.detail ?? e.message); }
    finally { setLoading(false); }
  };

  const deleteModel = async (id: string) => {
    try { await mlApi.deleteModel(id); loadModels(); }
    catch (e: any) { setError(e.message); }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 20 }}>Machine Learning</h1>
        <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: 13 }}>Entraînement, prédiction et NLP</p>
      </div>

      <div style={{ display: 'flex', gap: 4 }}>
        {([['models', 'Modèles'], ['train', 'Entraîner'], ['predict', 'Prédire'], ['nlp', 'NLP']] as [MLTab, string][]).map(([k, l]) => (
          <button key={k} className={`btn btn-sm ${tab === k ? 'btn-primary' : 'btn-ghost'}`}
                  onClick={() => { setTab(k); setResult(null); setError(null); }}>
            {l}
          </button>
        ))}
      </div>

      {error && (
        <div style={{ background: 'rgba(239,68,68,.12)', color: '#f87171', borderRadius: 6, padding: '8px 12px', fontSize: 13 }}>{error}</div>
      )}

      {/* Models list */}
      {tab === 'models' && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
            <h3 style={{ margin: 0, fontSize: 14 }}>Registre des modèles ({models.length})</h3>
            <button className="btn btn-ghost btn-sm btn-icon" onClick={loadModels} title="Actualiser">🔄</button>
          </div>
          {loading ? <div style={{ display: 'flex', justifyContent: 'center', padding: 32 }}><span className="spinner" /></div> :
          models.length === 0 ? (
            <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Aucun modèle entraîné. Utilisez l'onglet "Entraîner".</p>
          ) : (
            <table className="table">
              <thead><tr><th>Nom</th><th>Algorithme</th><th>Cible</th><th>Score</th><th>Créé</th><th></th></tr></thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.id}>
                    <td><strong>{m.name}</strong></td>
                    <td><span className="chip" style={{ fontSize: 11 }}>{m.algorithm}</span></td>
                    <td style={{ color: 'var(--text-muted)' }}>{m.target}</td>
                    <td>
                      {m.accuracy !== undefined && <span className="badge badge-low">{(m.accuracy * 100).toFixed(1)}% acc</span>}
                      {m.r2 !== undefined && <span className="badge badge-info">R²={m.r2?.toFixed(3)}</span>}
                    </td>
                    <td style={{ color: 'var(--text-muted)', fontSize: 11 }}>
                      {new Date(m.created_at).toLocaleDateString('fr-FR')}
                    </td>
                    <td>
                      <button className="btn btn-ghost btn-sm" style={{ color: 'var(--color-danger)' }}
                              onClick={() => deleteModel(m.id)}>Suppr.</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Train */}
      {tab === 'train' && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div className="card">
            <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Configuration d'entraînement</h3>
            <p style={{ color: 'var(--text-muted)', fontSize: 12, marginBottom: 8 }}>
              JSON: <code style={{ color: 'var(--color-primary-h)' }}>{'{ data, target, features?, algorithm?, model_name? }'}</code>
            </p>
            <textarea
              className="form-input"
              rows={14}
              value={trainJson}
              onChange={(e) => setTrainJson(e.target.value)}
              style={{ resize: 'vertical', fontFamily: 'var(--font-mono)', fontSize: 12 }}
            />
            <button className="btn btn-primary" style={{ marginTop: 12 }} onClick={trainModel} disabled={loading}>
              {loading ? <span className="spinner" style={{ width: 14, height: 14 }} /> : 'Lancer l\'entraînement'}
            </button>
          </div>
          <div className="card">
            <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Résultat</h3>
            {result ? (
              <pre style={{ fontSize: 11, overflow: 'auto', maxHeight: 380, margin: 0, fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
                {JSON.stringify(result, null, 2)}
              </pre>
            ) : <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Les métriques apparaîtront ici</p>}
          </div>
        </div>
      )}

      {/* Predict */}
      {tab === 'predict' && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div className="card">
            <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Prédiction</h3>
            <div className="form-group">
              <label className="form-label">Modèle</label>
              <select className="form-input form-select" value={selectedModel} onChange={(e) => selModel(e.target.value)}>
                <option value="">— Sélectionner un modèle —</option>
                {models.map((m) => <option key={m.id} value={m.id}>{m.name} ({m.algorithm})</option>)}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Données (JSON array d'objets)</label>
              <textarea
                className="form-input"
                rows={8}
                value={predictJson}
                onChange={(e) => setPredJson(e.target.value)}
                style={{ resize: 'vertical', fontFamily: 'var(--font-mono)', fontSize: 12 }}
              />
            </div>
            <button className="btn btn-primary" onClick={runPredict} disabled={loading}>
              {loading ? <span className="spinner" style={{ width: 14, height: 14 }} /> : 'Prédire'}
            </button>
          </div>
          <div className="card">
            <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Prédictions</h3>
            {result ? (
              <pre style={{ fontSize: 11, overflow: 'auto', maxHeight: 380, margin: 0, fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
                {JSON.stringify(result, null, 2)}
              </pre>
            ) : <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Les prédictions apparaîtront ici</p>}
          </div>
        </div>
      )}

      {/* NLP */}
      {tab === 'nlp' && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div className="card">
            <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Traitement du langage naturel</h3>
            <div className="form-group">
              <label className="form-label">Mode d'analyse</label>
              <div style={{ display: 'flex', gap: 6 }}>
                {(['keywords', 'sentiment', 'similarity'] as const).map((m) => (
                  <button key={m} className={`btn btn-sm ${nlpMode === m ? 'btn-primary' : 'btn-ghost'}`}
                          onClick={() => setNlpMode(m)}>
                    {m === 'keywords' ? 'Mots-clés' : m === 'sentiment' ? 'Sentiment' : 'Similarité'}
                  </button>
                ))}
              </div>
            </div>
            <div className="form-group">
              <label className="form-label">Textes (un par ligne)</label>
              <textarea
                className="form-input"
                rows={8}
                value={nlpTexts}
                onChange={(e) => setNlpTexts(e.target.value)}
                style={{ resize: 'vertical' }}
              />
            </div>
            <button className="btn btn-primary" onClick={runNlp} disabled={loading}>
              {loading ? <span className="spinner" style={{ width: 14, height: 14 }} /> : 'Analyser'}
            </button>
          </div>
          <div className="card">
            <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Résultat NLP</h3>
            {result ? (
              <pre style={{ fontSize: 11, overflow: 'auto', maxHeight: 380, margin: 0, fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
                {JSON.stringify(result, null, 2)}
              </pre>
            ) : <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Les résultats apparaîtront ici</p>}
          </div>
        </div>
      )}
    </div>
  );
}
