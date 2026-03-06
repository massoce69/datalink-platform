import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { geoApi } from '../../api/client';

// Fix leaflet default icon path issue with webpack
delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({ iconRetinaUrl: '', iconUrl: '', shadowUrl: '' });

const SEVERITY_COLORS: Record<string, string> = { critical: '#ef4444', high: '#f97316', medium: '#eab308', low: '#22c55e', default: '#6366f1' };

export default function GeoMap() {
  const mapRef       = useRef<L.Map | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [zones, setZones] = useState<any[]>([]);
  const [selected, setSelected] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, { center: [48.85, 2.35], zoom: 5 });
    mapRef.current = map;

    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      maxZoom: 19,
    }).addTo(map);

    return () => { map.remove(); mapRef.current = null; };
  }, []);

  // Load zones
  useEffect(() => {
    setLoading(true);
    geoApi.listZones().then(({ data }) => {
      setZones(data ?? []);
    }).catch(console.error).finally(() => setLoading(false));
  }, []);

  // Draw zones on map
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    map.eachLayer((l) => { if ((l as any)._datalinkZone) map.removeLayer(l); });

    zones.forEach((zone) => {
      let layer: L.Layer | null = null;
      if (zone.type === 'circle' && zone.center) {
        const [lat, lng] = zone.center;
        layer = L.circle([lat, lng], { radius: (zone.radius_km ?? 5) * 1000, color: '#6366f1', fillOpacity: 0.15, weight: 1.5 });
      } else if (zone.type === 'polygon' && zone.coordinates?.length) {
        const latlngs = zone.coordinates.map((c: [number, number]) => [c[1], c[0]] as [number, number]);
        layer = L.polygon(latlngs, { color: '#10b981', fillOpacity: 0.1, weight: 1.5 });
      }
      if (layer) {
        (layer as any)._datalinkZone = true;
        layer.addTo(map);
        (layer as any).bindPopup(`<strong>${zone.name}</strong><br/>${zone.description ?? ''}`);
        (layer as any).on('click', () => setSelected(zone));
      }
    });
  }, [zones]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 100px)', gap: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <h1 style={{ margin: 0, fontSize: 20 }}>Carte géospatiale</h1>
        {loading && <span className="spinner" style={{ width: 16, height: 16 }} />}
        <span style={{ color: 'var(--text-muted)', fontSize: 13 }}>{zones.length} zones chargées</span>
      </div>

      <div style={{ display: 'flex', flex: 1, gap: 12, overflow: 'hidden' }}>
        <div ref={containerRef} className="map-container" style={{ flex: 1, borderRadius: 'var(--radius-lg)', minHeight: 400 }} />

        {selected && (
          <div className="card" style={{ width: 260, overflowY: 'auto', flexShrink: 0 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
              <h3 style={{ margin: 0, fontSize: 14 }}>Zone sélectionnée</h3>
              <button className="btn btn-ghost btn-sm btn-icon" onClick={() => setSelected(null)}>✕</button>
            </div>
            <div style={{ fontSize: 13, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>NOM</strong><br />{selected.name}</div>
              <div><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>TYPE</strong><br /><span className="chip">{selected.type}</span></div>
              {selected.description && (
                <div><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>DESCRIPTION</strong><br />{selected.description}</div>
              )}
              {selected.metadata && (
                <div><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>MÉTADONNÉES</strong><br />
                  <pre style={{ fontSize: 10, background: 'var(--bg-elevated)', padding: 6, borderRadius: 4, overflow: 'auto' }}>
                    {JSON.stringify(selected.metadata, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Legend */}
      <div style={{ display: 'flex', gap: 16 }}>
        <span className="chip" style={{ background: '#6366f133', color: '#6366f1', borderColor: '#6366f155', fontSize: 11 }}>⬤ Zone circulaire</span>
        <span className="chip" style={{ background: '#10b98133', color: '#10b981', borderColor: '#10b98155', fontSize: 11 }}>⬤ Zone polygonale</span>
      </div>
    </div>
  );
}
