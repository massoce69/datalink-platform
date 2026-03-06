import React, { useEffect, useRef, useState, useCallback } from 'react';
import * as d3 from 'd3';
import { graphApi } from '../../api/client';

interface NodeDatum extends d3.SimulationNodeDatum { id: string; label: string; type: string; properties?: Record<string, any>; }
interface LinkDatum { source: string | NodeDatum; target: string | NodeDatum; type: string; }

const TYPE_COLORS: Record<string, string> = {
  person: '#6366f1', organisation: '#8b5cf6', location: '#10b981', event: '#f59e0b', document: '#ef4444', default: '#64748b',
};

export default function GraphExplorer() {
  const svgRef   = useRef<SVGSVGElement>(null);
  const [nodes,  setNodes]    = useState<NodeDatum[]>([]);
  const [links,  setLinks]    = useState<LinkDatum[]>([]);
  const [selected, setSelected] = useState<NodeDatum | null>(null);
  const [search, setSearch]   = useState('');
  const [loading, setLoading] = useState(false);
  const [error,   setError]   = useState<string | null>(null);
  const [query,   setQuery]   = useState('');
  const simRef = useRef<d3.Simulation<NodeDatum, LinkDatum> | null>(null);

  const loadNeighbours = useCallback(async (nodeId: string) => {
    try {
      const { data } = await graphApi.getNeighbours(nodeId, 2);
      const nMap = new Map<string, NodeDatum>();
      const lArr: LinkDatum[] = [];
      data.nodes?.forEach((n: any) => nMap.set(n.id, { id: n.id, label: n.label ?? n.id, type: n.type ?? 'default', properties: n.properties }));
      data.relations?.forEach((r: any) => lArr.push({ source: r.source ?? r.from, target: r.target ?? r.to, type: r.type ?? '' }));
      setNodes(Array.from(nMap.values()));
      setLinks(lArr);
    } catch {/* ignore */}
  }, []);

  // D3 render
  useEffect(() => {
    if (!svgRef.current || nodes.length === 0) return;
    const svg = d3.select(svgRef.current);
    svg.selectAll('*').remove();

    const width  = svgRef.current.clientWidth || 800;
    const height = svgRef.current.clientHeight || 500;

    const g = svg.append('g');
    svg.call(d3.zoom<SVGSVGElement, unknown>().scaleExtent([0.1, 5]).on('zoom', (e) => g.attr('transform', e.transform)));

    const sim = d3.forceSimulation<NodeDatum>(nodes)
      .force('link', d3.forceLink<NodeDatum, LinkDatum>(links).id((d) => d.id).distance(90))
      .force('charge', d3.forceManyBody().strength(-200))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force('collision', d3.forceCollide(30));

    simRef.current = sim;

    // Links
    const link = g.append('g').selectAll('line').data(links).enter().append('line')
      .attr('stroke', '#334155').attr('stroke-width', 1.5).attr('stroke-opacity', 0.6);

    // Link labels
    const linkLabel = g.append('g').selectAll('text').data(links).enter().append('text')
      .text((d) => d.type).attr('fill', '#64748b').attr('font-size', 9).attr('text-anchor', 'middle');

    // Nodes
    const drag = d3.drag<SVGCircleElement, NodeDatum>()
      .on('start', (e, d) => { if (!e.active) sim.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; })
      .on('drag',  (e, d) => { d.fx = e.x; d.fy = e.y; })
      .on('end',   (e, d) => { if (!e.active) sim.alphaTarget(0); d.fx = null; d.fy = null; });

    const node = g.append('g').selectAll('circle').data(nodes).enter().append('circle')
      .attr('r', 14).attr('fill', (d) => TYPE_COLORS[d.type] ?? TYPE_COLORS.default)
      .attr('stroke', '#1e293b').attr('stroke-width', 2).style('cursor', 'pointer')
      .on('click', (_, d) => { setSelected(d); loadNeighbours(d.id); })
      .call(drag as any);

    const label = g.append('g').selectAll('text').data(nodes).enter().append('text')
      .text((d) => d.label.slice(0, 18)).attr('fill', '#e2e8f0').attr('font-size', 10)
      .attr('text-anchor', 'middle').attr('dy', 26).style('pointer-events', 'none');

    sim.on('tick', () => {
      link.attr('x1', (d) => (d.source as NodeDatum).x!).attr('y1', (d) => (d.source as NodeDatum).y!)
          .attr('x2', (d) => (d.target as NodeDatum).x!).attr('y2', (d) => (d.target as NodeDatum).y!);
      linkLabel.attr('x', (d) => ((d.source as NodeDatum).x! + (d.target as NodeDatum).x!) / 2)
               .attr('y', (d) => ((d.source as NodeDatum).y! + (d.target as NodeDatum).y!) / 2);
      node.attr('cx', (d) => d.x!).attr('cy', (d) => d.y!);
      label.attr('x', (d) => d.x!).attr('y', (d) => d.y!);
    });
  }, [nodes, links, loadNeighbours]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true); setError(null);
    try {
      const { data } = await graphApi.searchNodes(query, 1, undefined, 50);
      const nodeList: NodeDatum[] = data.map((n: any) => ({ id: n.id, label: n.label ?? n.id, type: n.type ?? 'default', properties: n.properties }));
      setNodes(nodeList); setLinks([]);
    } catch (err: any) { setError(err.message); }
    finally { setLoading(false); }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 100px)', gap: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <h1 style={{ margin: 0, fontSize: 20 }}>Graphe de connaissances</h1>
        <form onSubmit={handleSearch} style={{ display: 'flex', gap: 8, flex: 1, maxWidth: 480 }}>
          <input className="form-input" style={{ flex: 1 }} placeholder="Rechercher des entités…" value={query} onChange={(e) => setQuery(e.target.value)} />
          <button className="btn btn-primary btn-sm" type="submit" disabled={loading}>{loading ? <span className="spinner" style={{ width: 14, height: 14 }} /> : '🔍'}</button>
        </form>
        {error && <span style={{ color: 'var(--color-danger)', fontSize: 12 }}>{error}</span>}
      </div>

      <div style={{ display: 'flex', flex: 1, gap: 12, overflow: 'hidden' }}>
        <svg ref={svgRef} className="graph-canvas" style={{ flex: 1, borderRadius: 'var(--radius-lg)' }}>
          {nodes.length === 0 && (
            <text x="50%" y="50%" textAnchor="middle" fill="#475569" fontSize={14} dominantBaseline="middle">
              Recherchez des entités pour afficher le graphe
            </text>
          )}
        </svg>

        {selected && (
          <div className="card" style={{ width: 260, overflowY: 'auto', flexShrink: 0 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
              <h3 style={{ margin: 0, fontSize: 14 }}>Détails</h3>
              <button className="btn btn-ghost btn-sm btn-icon" onClick={() => setSelected(null)}>✕</button>
            </div>
            <div style={{ fontSize: 13 }}>
              <div style={{ marginBottom: 8 }}><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>LABEL</strong><br />{selected.label}</div>
              <div style={{ marginBottom: 8 }}><strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>TYPE</strong><br />
                <span className="chip" style={{ background: TYPE_COLORS[selected.type] ?? TYPE_COLORS.default }}>{selected.type}</span>
              </div>
              {selected.properties && Object.entries(selected.properties).map(([k, v]) => (
                <div key={k} style={{ marginBottom: 6 }}>
                  <strong style={{ color: 'var(--text-muted)', fontSize: 11 }}>{k.toUpperCase()}</strong><br />
                  <span style={{ wordBreak: 'break-word' }}>{String(v)}</span>
                </div>
              ))}
            </div>
            <button className="btn btn-ghost btn-sm" style={{ width: '100%', marginTop: 8 }} onClick={() => loadNeighbours(selected.id)}>
              Charger voisins
            </button>
          </div>
        )}
      </div>

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        {Object.entries(TYPE_COLORS).filter(([k]) => k !== 'default').map(([type, color]) => (
          <span key={type} className="chip" style={{ background: color + '33', color, borderColor: color + '55', fontSize: 11 }}>● {type}</span>
        ))}
      </div>
    </div>
  );
}
