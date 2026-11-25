import React, { useRef } from 'react';
import {
  GraphEdge,
  GraphNode,
  historyDiffs,
  loginEdges,
  SAMPLE_CONNECTIONS,
  SAMPLE_NODES,
  SAMPLE_PAYLOADS,
} from '../data/sample';
import { edgePoints, nodeSubtext } from '../lib/layout';
import { button, contentGlass, glass } from '../styles/tokens';
import { Icon } from './Icon';

interface GraphCanvasProps {
  preview?: boolean;
  positioned: GraphNode[];
  nodes: GraphNode[];
  edges: GraphEdge[];
  connections: [number, number][];
  payloads: string[];
  pan: { x: number; y: number };
  zoom: number;
  light: boolean;
  view: string;
  impact: boolean;
  distances: Record<string, number>;
  riskColor: (id: string) => string;
  loginTrail: boolean;
  loginStep: number;
  hoverNode: string | null;
  setHoverNode: (id: string | null) => void;
  hoverEdge: number | null;
  setHoverEdge: (idx: number | null) => void;
  edgeDetail: number | null;
  setEdgeDetail: (idx: number | null) => void;
  selected: string | null;
  setSelected: (id: string | null) => void;
  setDetail: (v: boolean) => void;
  setPositions: React.Dispatch<React.SetStateAction<Record<string, { x: number; y: number }>>>;
  commit: number;
  pending: boolean;
  pulse: { id: string; key: number } | null;
  topFiles: (id: string) => string[];
  canvasWidth: number;
  canvasHeight: number;
}

export function GraphCanvas({
  preview = false,
  positioned,
  nodes,
  edges,
  connections,
  payloads,
  pan,
  zoom,
  light,
  view,
  impact,
  distances,
  riskColor,
  loginTrail,
  loginStep,
  hoverNode,
  setHoverNode,
  hoverEdge,
  setHoverEdge,
  edgeDetail,
  setEdgeDetail,
  selected,
  setSelected,
  setDetail,
  setPositions,
  commit,
  pending,
  pulse,
  topFiles,
  canvasWidth,
  canvasHeight,
}: GraphCanvasProps) {
  const nodeDrag = useRef<{ id: string; x: number; y: number; originX: number; originY: number; moved: boolean } | null>(null);
  const renderNodes = preview ? SAMPLE_NODES : positioned;
  const renderConnections = preview ? SAMPLE_CONNECTIONS : connections;
  const renderPayloads = preview ? SAMPLE_PAYLOADS : payloads;

  const edgeMid = edgeDetail === null || !connections[edgeDetail] ? null : edgePoints(positioned[connections[edgeDetail][0]], positioned[connections[edgeDetail][1]]);
  const anchorX = edgeMid ? canvasWidth / 2 + (edgeMid.mx - 395) * zoom + pan.x : 0;
  const anchorY = edgeMid ? 64 + edgeMid.my * zoom + pan.y : 0;
  const popoverLeft = Math.max(12, Math.min(canvasWidth - 300, anchorX - 144));
  const popoverBelow = anchorY + 240 < canvasHeight;
  const popoverTop = popoverBelow ? anchorY + 16 : anchorY - 16;

  return <div className={`relative ${preview ? 'h-[650px] w-[790px]' : 'h-full w-full'} overflow-hidden`}>
    <div className="absolute inset-0 bg-[radial-gradient(#818cf82b_1px,transparent_1px)] [background-size:24px_24px]"/>
    <div className="absolute left-1/2 top-16 h-[750px] w-[790px] origin-top" style={{ transform: `translateX(-50%) translate(${pan.x}px,${pan.y}px) scale(${preview ? .85 : zoom})` }}>
      <svg className="absolute inset-0 h-full w-full overflow-visible" role="img" aria-label={`Architecture: ${renderNodes.length} components and ${renderConnections.length} dependencies`}>
        <defs><marker id={preview ? 'preview-arrow' : 'graph-arrow'} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="none" stroke="#c4b5fd"/></marker></defs>
        {renderConnections.map(([a, b], i) => {
          const from = renderNodes[a], to = renderNodes[b];
          if (!from || !to) return null;
          const { sameRow, x1, y1, x2, y2 } = edgePoints(from, to);
          const path = `M${x1} ${y1} C${x1} ${y1 + (sameRow ? 0 : 30)},${x2} ${y2 - (sameRow ? 0 : 30)},${x2} ${y2}`;
          const onImpactPath = distances[from.id] !== undefined && distances[to.id] !== undefined && distances[from.id] === distances[to.id] + 1;
          const step = loginEdges.indexOf(i) + 1;
          const trail = loginTrail && step > 0 && loginStep >= step && !impact;
          const color = hoverEdge === i || edgeDetail === i ? (light ? '#6d28d9' : '#e9d5ff') : impact && onImpactPath ? riskColor(from.id) : trail ? (light ? '#0e7490' : '#67e8f9') : (light ? '#526080' : '#818cad');
          return <g key={i} style={{ opacity: impact && !onImpactPath ? .15 : 1 }}>
            <path d={path} stroke={color} strokeOpacity={trail || hoverEdge === i || onImpactPath ? 1 : .45} strokeWidth={trail || hoverEdge === i ? 3 : 1.5} fill="none" markerEnd={`url(#${preview ? 'preview-arrow' : 'graph-arrow'})`} style={{ filter: trail ? 'drop-shadow(0 0 7px #22d3ee)' : undefined }}/>
            {(!impact || onImpactPath) && <path d={path} stroke={color} strokeWidth="2" fill="none" strokeDasharray="5 16" className="pointer-events-none motion-safe:animate-[flow_3s_linear_infinite]"/>}
            <path d={path} stroke="transparent" strokeWidth="20" fill="none" tabIndex={preview ? -1 : 0} role="button" aria-label={`${from.name} to ${to.name}: ${renderPayloads[i]}`} className="cursor-pointer focus:outline-none" onPointerDown={e => e.stopPropagation()} onMouseEnter={() => setHoverEdge(i)} onMouseLeave={() => setHoverEdge(null)} onFocus={() => setHoverEdge(i)} onBlur={() => setHoverEdge(null)} onClick={() => setEdgeDetail(i)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setEdgeDetail(i); } }}/>
            {(view === 'Data Flow' || hoverEdge === i) && <g className="pointer-events-none"><rect x={(x1 + x2) / 2 - 67} y={(y1 + y2) / 2 - 11} width="134" height="22" rx="7" fill="var(--atlas-bg)"/><text x={(x1 + x2) / 2} y={(y1 + y2) / 2 + 4} textAnchor="middle" fill="var(--atlas-body)" fontSize="12" fontFamily="monospace">{renderPayloads[i]}</text></g>}
            {loginTrail && step > 0 && !impact && <g className="pointer-events-none" style={{ opacity: loginStep >= step ? 1 : .3 }}><circle cx={(x1 + x2) / 2} cy={(y1 + y2) / 2} r="15" fill="var(--atlas-bg)" stroke="#22d3ee" strokeWidth="2"/><text x={(x1 + x2) / 2} y={(y1 + y2) / 2 + 5} textAnchor="middle" fill="var(--atlas-text)" fontSize="14" fontWeight="600">{step}</text></g>}
          </g>;
        })}
      </svg>
      {renderNodes.map(n => {
        const diff = historyDiffs[commit]?.[n.id];
        const diffColor = diff === 'added' ? '#34d399' : diff === 'changed' ? '#fbbf24' : '#f87171';
        const nodeLang = n.language || (n.id === 'db' ? 'SQL' : 'TypeScript');
        const subline = nodeSubtext(n);
        return <button key={n.id} onMouseEnter={() => setHoverNode(n.id)} onMouseLeave={() => setHoverNode(null)} onFocus={() => setHoverNode(n.id)} onBlur={() => setHoverNode(null)}
          onPointerDown={e => { e.stopPropagation(); e.currentTarget.setPointerCapture(e.pointerId); nodeDrag.current = { id: n.id, x: e.clientX, y: e.clientY, originX: n.x, originY: n.y, moved: false }; }}
          onPointerMove={e => { const d = nodeDrag.current; if (!d || d.id !== n.id) return; const dx = e.clientX - d.x, dy = e.clientY - d.y; if (Math.abs(dx) + Math.abs(dy) > 4) d.moved = true; if (d.moved) { setHoverNode(null); setPositions(p => ({ ...p, [n.id]: { x: d.originX + dx / (preview ? .85 : zoom), y: d.originY + dy / (preview ? .85 : zoom) } })); } }}
          onPointerUp={() => { if (!nodeDrag.current?.moved) { setSelected(n.id); setDetail(!impact); } window.setTimeout(() => { nodeDrag.current = null; }, 0); }}
          onPointerCancel={() => { nodeDrag.current = null; }}
          onClick={e => { if (e.detail === 0) { setSelected(n.id); setDetail(!impact); } }}
          className={`absolute w-[230px] cursor-grab rounded-2xl p-4 text-left ${glass} hover:bg-white/[0.08] light:hover:bg-slate-900/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 ${selected === n.id ? 'ring-1 ring-violet-300' : ''}`}
          style={{ left: n.x, top: n.y, opacity: impact && distances[n.id] === undefined ? .25 : diff === 'removed' ? .35 : 1, borderColor: pending && ['api', 'redis'].includes(n.id) ? '#22d3ee' : impact ? riskColor(n.id) : diff ? diffColor : undefined, borderStyle: diff === 'added' ? 'dashed' : undefined, boxShadow: (pending && ['api', 'redis'].includes(n.id)) || (loginTrail && ['web', 'api', 'auth', 'redis', 'db'].includes(n.id)) ? '0 0 28px #22d3ee55,inset 0 1px 0 #ffffff18' : undefined }}>
          {pulse?.id === n.id && <span key={pulse.key} className="pointer-events-none absolute -inset-1 rounded-2xl ring-2 ring-cyan-300 motion-safe:animate-[citation-pulse_1s_ease-out_3]" />}
          {pending && ['api', 'redis'].includes(n.id) && <span className="absolute -top-3 left-3 rounded-md border border-cyan-300 bg-[var(--atlas-bg)] px-2 py-0.5 text-xs text-cyan-200 light:text-cyan-800">MODIFIED</span>}
          {diff && <span className="absolute -top-3 right-3 rounded-md border bg-[var(--atlas-bg)] px-2 py-0.5 text-xs" style={{ color: diffColor, borderColor: diffColor }}>{diff === 'added' ? 'NEW' : diff.toUpperCase()}</span>}
          <div className="mb-3 flex items-center gap-3"><span className="flex h-9 w-9 items-center justify-center rounded-xl border border-current/15 bg-current/5" style={{ color: light ? '#5459a8' : n.color }}><Icon name={n.icon} className="h-5 w-5"/></span><div className="min-w-0"><p className="truncate text-[12px] tracking-[.12em] text-[var(--atlas-muted)]">{n.label}</p><h3 className="mt-1 truncate text-sm font-medium text-[var(--atlas-text)]">{n.name}</h3></div><span className="ml-auto h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-300"/></div>
          <p className="truncate font-mono text-xs text-[var(--atlas-muted)]">{subline}</p><div className="mt-3 flex items-center justify-between border-t border-white/[0.07] light:border-slate-900/10 pt-2.5 text-xs text-[var(--atlas-muted)]"><span>{n.inferred ? `${n.evidence?.length || n.files} evidence` : `${n.files} files`}</span><span className="flex items-center gap-1.5"><span className={`h-1.5 w-1.5 rounded-full ${nodeLang === 'SQL' ? 'bg-sky-300' : nodeLang === 'Python' ? 'bg-cyan-300' : 'bg-indigo-300'}`}/>{nodeLang}</span></div>
          {hoverNode === n.id && !nodeDrag.current && <span role="tooltip" className={`${glass} pointer-events-none absolute bottom-full left-0 z-40 mb-3 block w-64 rounded-xl p-3 font-mono text-xs leading-6 text-[var(--atlas-text)]`}><span className="block text-cyan-200 light:text-cyan-800">{subline}</span>{n.inferred ? 'Evidence: ' : 'Top files: '}{(n.topFiles || topFiles(n.id)).join(', ')}</span>}
        </button>;
      })}
    </div>
    {edgeDetail !== null && !preview && edges[edgeDetail] && <div onPointerDown={e => e.stopPropagation()} className={`${contentGlass} absolute z-30 w-72 rounded-2xl p-4`} style={{ left: popoverLeft, top: popoverTop, transform: popoverBelow ? undefined : 'translateY(-100%)' }}>
      <span aria-hidden="true" className="absolute h-3 w-3 rotate-45 border-white/20 light:border-slate-900/10 bg-white/10" style={{ left: Math.max(14, Math.min(270, anchorX - popoverLeft - 6)), ...(popoverBelow ? { top: -7, borderTopWidth: 1, borderLeftWidth: 1 } : { bottom: -7, borderRightWidth: 1, borderBottomWidth: 1 }) }}/>
      <div className="flex items-center justify-between"><h3 className="text-sm font-medium">Connection details</h3><button className={button} aria-label="Close connection" onClick={() => setEdgeDetail(null)}><Icon name="close"/></button></div><p className="text-sm text-cyan-200 light:text-cyan-800">{nodes[edges[edgeDetail].fromIndex]?.name} → {nodes[edges[edgeDetail].toIndex]?.name}</p><p className="mt-3 text-sm text-[var(--atlas-muted)]">Payload: {edges[edgeDetail].label}</p><p className="mt-2 break-all font-mono text-xs leading-6 text-[var(--atlas-muted)]">{edges[edgeDetail].sourceFile}<br/>calls {edges[edgeDetail].targetFile}</p>
    </div>}
  </div>;
}
