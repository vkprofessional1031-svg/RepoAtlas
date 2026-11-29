import { GraphNode, loginEdges } from '../data/sample';
import { edgePoints } from '../lib/layout';

interface EdgeLayerProps {
  preview: boolean;
  renderNodes: GraphNode[];
  renderConnections: [number, number][];
  renderPayloads: string[];
  distances: Record<string, number>;
  impact: boolean;
  loginTrail: boolean;
  loginStep: number;
  trailEdgeIndices?: number[];
  hoverEdge: number | null;
  setHoverEdge: (idx: number | null) => void;
  edgeDetail: number | null;
  setEdgeDetail: (idx: number | null) => void;
  light: boolean;
  riskColor: (id: string) => string;
  view: string;
  focusNode?: string | null;
}

export function EdgeLayer({
  preview,
  renderNodes,
  renderConnections,
  renderPayloads,
  distances,
  impact,
  loginTrail,
  loginStep,
  trailEdgeIndices,
  hoverEdge,
  setHoverEdge,
  edgeDetail,
  setEdgeDetail,
  light,
  riskColor,
  view,
  focusNode = null,
}: EdgeLayerProps) {
  const activeTrailEdges = trailEdgeIndices && trailEdgeIndices.length > 0 ? trailEdgeIndices : loginEdges;
  return (
    <svg className="absolute inset-0 h-full w-full overflow-visible" role="img" aria-label={`Architecture: ${renderNodes.length} components and ${renderConnections.length} dependencies`}>
      <defs>
        <marker id={preview ? 'preview-arrow' : 'graph-arrow'} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
          <path d="M0 0L8 4L0 8" fill="none" stroke="#c4b5fd" />
        </marker>
      </defs>
      {renderConnections.map(([a, b], i) => {
        const from = renderNodes[a];
        const to = renderNodes[b];
        if (!from || !to) return null;
        const { sameRow, x1, y1, x2, y2 } = edgePoints(from, to);
        const path = `M${x1} ${y1} C${x1} ${y1 + (sameRow ? 0 : 30)},${x2} ${y2 - (sameRow ? 0 : 30)},${x2} ${y2}`;
        const touchesFocus = !!focusNode && (from.id === focusNode || to.id === focusNode);
        const onImpactPath = distances[from.id] !== undefined && distances[to.id] !== undefined && distances[from.id] === distances[to.id] + 1;
        const step = activeTrailEdges.indexOf(i) + 1;
        const trail = loginTrail && step > 0 && loginStep >= step && !impact;
        const color =
          hoverEdge === i || edgeDetail === i || touchesFocus
            ? light
              ? '#6d28d9'
              : '#e9d5ff'
            : impact && onImpactPath
              ? riskColor(from.id)
              : trail
                ? light
                  ? '#0e7490'
                  : '#67e8f9'
                : light
                  ? '#526080'
                  : '#818cad';

        return (
          <g key={i} style={{ opacity: (impact && !onImpactPath) || (focusNode && !touchesFocus) ? 0.12 : 1, transition: 'opacity 200ms' }}>
            <path
              d={path}
              stroke={color}
              strokeOpacity={trail || hoverEdge === i || onImpactPath || touchesFocus ? 1 : 0.45}
              strokeWidth={trail || hoverEdge === i || touchesFocus ? 2.5 : 1.5}
              fill="none"
              markerEnd={`url(#${preview ? 'preview-arrow' : 'graph-arrow'})`}
              style={{ filter: trail ? 'drop-shadow(0 0 7px #22d3ee)' : undefined }}
            />
            {(!impact || onImpactPath) && (
              <path d={path} stroke={color} strokeWidth="2" fill="none" strokeDasharray="5 16" className="pointer-events-none motion-safe:animate-[flow_3s_linear_infinite]" />
            )}
            <path
              d={path}
              stroke="transparent"
              strokeWidth="20"
              fill="none"
              tabIndex={preview ? -1 : 0}
              role="button"
              aria-label={`${from.name} to ${to.name}: ${renderPayloads[i]}`}
              className="cursor-pointer focus:outline-none"
              onPointerDown={e => e.stopPropagation()}
              onMouseEnter={() => setHoverEdge(i)}
              onMouseLeave={() => setHoverEdge(null)}
              onFocus={() => setHoverEdge(i)}
              onBlur={() => setHoverEdge(null)}
              onClick={() => setEdgeDetail(i)}
              onKeyDown={e => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  setEdgeDetail(i);
                }
              }}
            />
            {(view === 'Data Flow' || hoverEdge === i || touchesFocus) && (
              <g className="pointer-events-none">
                <rect x={(x1 + x2) / 2 - 67} y={(y1 + y2) / 2 - 11} width="134" height="22" rx="7" fill="var(--atlas-bg)" />
                <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 + 4} textAnchor="middle" fill="var(--atlas-body)" fontSize="12" fontFamily="monospace">
                  {renderPayloads[i]}
                </text>
              </g>
            )}
            {loginTrail && step > 0 && !impact && (
              <g className="pointer-events-none" style={{ opacity: loginStep >= step ? 1 : 0.3 }}>
                <circle cx={(x1 + x2) / 2} cy={(y1 + y2) / 2} r="15" fill="var(--atlas-bg)" stroke="#22d3ee" strokeWidth="2" />
                <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 + 5} textAnchor="middle" fill="var(--atlas-text)" fontSize="14" fontWeight="600">
                  {step}
                </text>
              </g>
            )}
          </g>
        );
      })}
    </svg>
  );
}
