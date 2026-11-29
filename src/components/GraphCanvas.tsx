import React, { useRef } from 'react';
import {
  GraphEdge,
  GraphNode,
  SAMPLE_CONNECTIONS,
  SAMPLE_NODES,
  SAMPLE_PAYLOADS,
} from '../data/sample';
import { edgePoints } from '../lib/layout';
import { button, contentGlass } from '../styles/tokens';
import { EdgeLayer } from './EdgeLayer';
import { Icon } from './Icon';
import { NodeCard } from './NodeCard';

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
  trailNodeIds?: string[];
  trailEdgeIndices?: number[];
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
  tourNode?: string | null;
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
  trailNodeIds,
  trailEdgeIndices,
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
  tourNode = null,
}: GraphCanvasProps) {
  const nodeDragRef = useRef<{ id: string; x: number; y: number; originX: number; originY: number; moved: boolean } | null>(null);
  const renderNodes = preview ? SAMPLE_NODES : positioned;
  const renderConnections = preview ? SAMPLE_CONNECTIONS : connections;
  const renderPayloads = preview ? SAMPLE_PAYLOADS : payloads;

  // Hover focus: the hovered node + its direct neighbours stay bright, everything else fades.
  // During the guided tour the current stop is focused the same way.
  const focusId = hoverNode || tourNode;
  const focusIds: Set<string> | null = (() => {
    if (!focusId || impact) return null;
    const ids = new Set<string>([focusId]);
    renderConnections.forEach(([a, b]) => {
      const from = renderNodes[a]?.id;
      const to = renderNodes[b]?.id;
      if (from === focusId && to) ids.add(to);
      if (to === focusId && from) ids.add(from);
    });
    return ids;
  })();

  const edgeMid = edgeDetail === null || !connections[edgeDetail] ? null : edgePoints(positioned[connections[edgeDetail][0]], positioned[connections[edgeDetail][1]]);
  const anchorX = edgeMid ? canvasWidth / 2 + (edgeMid.mx - 395) * zoom + pan.x : 0;
  const anchorY = edgeMid ? 64 + edgeMid.my * zoom + pan.y : 0;
  const popoverLeft = Math.max(12, Math.min(canvasWidth - 300, anchorX - 144));
  const popoverBelow = anchorY + 240 < canvasHeight;
  const popoverTop = popoverBelow ? anchorY + 16 : anchorY - 16;

  return (
    <div className={`relative ${preview ? 'h-[650px] w-[790px]' : 'h-full w-full'} overflow-hidden`}>
      <div className="absolute inset-0 bg-[radial-gradient(#818cf82b_1px,transparent_1px)] [background-size:24px_24px]" />
      <div className="absolute left-1/2 top-16 h-[750px] w-[790px] origin-top" style={{ transform: `translateX(-50%) translate(${pan.x}px,${pan.y}px) scale(${preview ? 0.85 : zoom})` }}>
        <EdgeLayer
          preview={preview}
          renderNodes={renderNodes}
          renderConnections={renderConnections}
          renderPayloads={renderPayloads}
          distances={distances}
          impact={impact}
          loginTrail={loginTrail}
          loginStep={loginStep}
          trailEdgeIndices={trailEdgeIndices}
          hoverEdge={hoverEdge}
          setHoverEdge={setHoverEdge}
          edgeDetail={edgeDetail}
          setEdgeDetail={setEdgeDetail}
          light={light}
          riskColor={riskColor}
          view={view}
          focusNode={focusIds ? focusId : null}
        />
        {renderNodes.map(n => (
          <NodeCard
            key={n.id}
            node={n}
            preview={preview}
            zoom={zoom}
            light={light}
            impact={impact}
            distances={distances}
            riskColor={riskColor}
            loginTrail={loginTrail}
            trailNodeIds={trailNodeIds}
            hoverNode={hoverNode}
            setHoverNode={setHoverNode}
            selected={selected}
            setSelected={setSelected}
            setDetail={setDetail}
            setPositions={setPositions}
            commit={commit}
            pending={pending}
            pulse={pulse}
            topFiles={topFiles}
            nodeDragRef={nodeDragRef}
            dimmed={!!focusIds && !focusIds.has(n.id)}
          />
        ))}
      </div>
      {edgeDetail !== null && !preview && edges[edgeDetail] && (
        <div
          onPointerDown={e => e.stopPropagation()}
          className={`${contentGlass} absolute z-30 w-72 rounded-2xl p-4`}
          style={{ left: popoverLeft, top: popoverTop, transform: popoverBelow ? undefined : 'translateY(-100%)' }}
        >
          <span
            aria-hidden="true"
            className="absolute h-3 w-3 rotate-45 border-white/20 light:border-slate-900/10 bg-white/10"
            style={{
              left: Math.max(14, Math.min(270, anchorX - popoverLeft - 6)),
              ...(popoverBelow ? { top: -7, borderTopWidth: 1, borderLeftWidth: 1 } : { bottom: -7, borderRightWidth: 1, borderBottomWidth: 1 }),
            }}
          />
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium">Connection details</h3>
            <button className={button} aria-label="Close connection" onClick={() => setEdgeDetail(null)}>
              <Icon name="close" />
            </button>
          </div>
          <p className="text-sm text-cyan-200 light:text-cyan-800">
            {nodes[edges[edgeDetail].fromIndex]?.name} → {nodes[edges[edgeDetail].toIndex]?.name}
          </p>
          <p className="mt-3 text-sm text-[var(--atlas-muted)]">Payload: {edges[edgeDetail].label}</p>
          {edges[edgeDetail].evidence && edges[edgeDetail].evidence!.length > 0 ? (
            <div className="mt-2 max-h-36 space-y-1.5 overflow-y-auto font-mono text-xs leading-5 text-[var(--atlas-muted)]">
              {edges[edgeDetail].evidence!.slice(0, 4).map((ev, idx) => (
                <p key={idx} className="break-all">
                  <span className="text-violet-200 light:text-violet-800">{ev.symbol}</span>: {ev.source_file}:{ev.source_line}
                  <br />→ {ev.external || ev.target_line === null ? `${ev.target_file} (external)` : `${ev.target_file}:${ev.target_line}`}
                </p>
              ))}
            </div>
          ) : (
            <p className="mt-2 break-all font-mono text-xs leading-6 text-[var(--atlas-muted)]">
              {edges[edgeDetail].sourceFile}
              <br />
              calls {edges[edgeDetail].targetFile}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
