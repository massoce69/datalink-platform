import React, { useState } from 'react';
import { exportApi, downloadBlob } from '../../api/client';

type ExportFormat = 'csv' | 'json' | 'excel' | 'pdf' | 'ndjson';

const SAMPLE_DATA = [
  { id: '1', name: 'Alice Martin',    type: 'person',       score: 92, date: '2024-01-15' },
  { id: '2', name: 'ACME Corp',       type: 'organisation', score: 75, date: '2024-02-20' },
  { id: '3', name: 'Paris, France',   type: 'location',     score: 60, date: '2024-03-10' },
  { id: '4', name: 'Conférence 2024', type: 'event',        score: 88, date: '2024-04-05' },
];

const FORMAT_ICONS: Record<ExportFormat, string> = {
  csv: '📄', json: '📋', excel: '📊', pdf: '📑', ndjson: '📝',
};

export default function ExportPanel() {
  const [format,    setFormat]   = useState<ExportFormat>('csv');
  const [filename,  setFilename] = useState('datalink_export');
  const [rawData,   setRawData]  = useState(JSON.stringify(SAMPLE_DATA, null, 2));
  const [columns,   setColumns]  = useState('');
  const [loading,   setLoading]  = useState(false);
  const [error,     setError]    = useState<string | null>(null);
  const [success,   setSuccess]  = useState<string | null>(null);

  const handleExport = async () => {
    setError(null); setSuccess(null);
    let data: any[];
    try { data = JSON.parse(rawData); }
    catch { setError('JSON invalide'); return; }
    if (!Array.isArray(data) || data.length === 0) { setError('Données vides'); return; }

    const cols = columns.split(',').map((c) => c.trim()).filter(Boolean);
    setLoading(true);
    try {
      const res = await exportApi.exportData(data, format, filename, cols.length ? cols : undefined);
      const extMap: Record<ExportFormat, string> = { csv: 'csv', json: 'json', excel: 'xlsx', pdf: 'pdf', ndjson: 'ndjson' };
      downloadBlob(res.data as Blob, `${filename}.${extMap[format]}`);
      setSuccess(`Export ${format.toUpperCase()} téléchargé`);
    } catch (e: any) { setError(e.response?.data?.detail ?? e.message); }
    finally { setLoading(false); }
  };

  const formatExt: Record<ExportFormat, string> = { csv: '.csv', json: '.json', excel: '.xlsx', pdf: '.pdf', ndjson: '.ndjson' };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 20 }}>Export de données</h1>
        <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: 13 }}>Exporter en CSV, JSON, Excel, PDF ou NDJSON</p>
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

      <div className="grid-2" style={{ alignItems: 'start' }}>
        {/* Config */}
        <div className="card">
          <h3 style={{ margin: '0 0 16px', fontSize: 14 }}>Configuration</h3>

          {/* Format picker */}
          <div className="form-group">
            <label className="form-label">Format d'export</label>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {(['csv', 'json', 'excel', 'pdf', 'ndjson'] as ExportFormat[]).map((f) => (
                <button key={f} className={`btn btn-sm ${format === f ? 'btn-primary' : 'btn-ghost'}`}
                        onClick={() => setFormat(f)} style={{ gap: 6 }}>
                  {FORMAT_ICONS[f]} {f.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          <div className="form-group">
            <label className="form-label">Nom du fichier (sans extension)</label>
            <input className="form-input" value={filename} onChange={(e) => setFilename(e.target.value)} />
            <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: 11 }}>
              → {filename}{formatExt[format]}
            </p>
          </div>

          <div className="form-group">
            <label className="form-label">Colonnes à inclure (vide = toutes)</label>
            <input className="form-input" value={columns} onChange={(e) => setColumns(e.target.value)}
                   placeholder="id, name, type, score" />
          </div>

          <div className="form-group">
            <label className="form-label">Données (JSON array)</label>
            <textarea
              className="form-input"
              rows={12}
              value={rawData}
              onChange={(e) => setRawData(e.target.value)}
              style={{ resize: 'vertical', fontFamily: 'var(--font-mono)', fontSize: 12 }}
            />
          </div>

          <button className="btn btn-primary" onClick={handleExport} disabled={loading}
                  style={{ justifyContent: 'center' }}>
            {loading
              ? <><span className="spinner" style={{ width: 14, height: 14 }} /> Export en cours…</>
              : <>{FORMAT_ICONS[format]} Exporter en {format.toUpperCase()}</>}
          </button>
        </div>

        {/* Export info */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card">
            <h3 style={{ margin: '0 0 12px', fontSize: 14 }}>Formats disponibles</h3>
            {[
              { fmt: 'CSV',   icon: '📄', desc: 'Compatible Excel, LibreOffice. BOM UTF-8 pour l\'internationalisation.' },
              { fmt: 'Excel', icon: '📊', desc: 'Format XLSX avec en-têtes stylisés et couleurs alternées.' },
              { fmt: 'PDF',   icon: '📑', desc: 'Rapport paysage A4, prêt à imprimer.' },
              { fmt: 'JSON',  icon: '📋', desc: 'Tableau JSON compact, idéal pour les API.' },
              { fmt: 'NDJSON',icon: '📝', desc: 'Newline-delimited JSON, optimal pour le streaming.' },
            ].map((f) => (
              <div key={f.fmt} style={{ display: 'flex', gap: 10, marginBottom: 10 }}>
                <span style={{ fontSize: 20 }}>{f.icon}</span>
                <div>
                  <strong style={{ fontSize: 13 }}>{f.fmt}</strong>
                  <p style={{ margin: '2px 0 0', fontSize: 12, color: 'var(--text-muted)' }}>{f.desc}</p>
                </div>
              </div>
            ))}
          </div>

          <div className="card">
            <h3 style={{ margin: '0 0 8px', fontSize: 14 }}>Astuce</h3>
            <p style={{ margin: 0, fontSize: 13, color: 'var(--text-secondary)' }}>
              Copiez les données depuis le résultat d'une recherche ou d'une requête analytique
              pour les exporter directement dans le format de votre choix.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
