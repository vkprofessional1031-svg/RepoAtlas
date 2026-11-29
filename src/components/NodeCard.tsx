import React from 'react';
import { GraphNode, historyDiffs } from '../data/sample';
import { NODE_H, plainRole } from '../lib/layout';
import { glass } from '../styles/tokens';
import { Icon } from './Icon';

interface NodeCardProps {
  node: GraphNode;
  preview: boolean;
  zoom: number;
  light: boolean;
  impact: boolean;
  distances: Record<string, number>;
  riskColor: (id: string) => string;
  loginTrail: boolean;
  trailNodeIds?: string[];
  hoverNode: string | null;
  setHoverNode: (id: string | null) => void;
  selected: string | null;
  setSelected: (id: string | null) => void;
  setDetail: (v: boolean) => void;
  setPositions: React.Dispatch<React.SetStateAction<Record<string, { x: number; y: number }>>>;
  commit: number;
  pending: boolean;
  pulse: { id: string; key: number } | null;
  topFiles: (id: string) => string[];
  nodeDragRef: React.MutableRefObject<{ id: string; x: number; y: number; originX: number; originY: number; moved: boolean } | null>;
  dimmed?: boolean;
}

export function NodeCard({
  node: n,
  preview,
  zoom,
  light,
  impact,
  distances,
  riskColor,
  loginTrail,
  trailNodeIds,
  hoverNode,
  setHoverNode,
  selected,
  setSelected,
  setDetail,
  setPositions,
  commit,
  pending,
  pulse,
  topFiles,
  nodeDragRef,
  dimmed = false,
}: NodeCardProps) {
  const diff = historyDiffs[commit]?.[n.id];
  const diffColor = diff === 'added' ? '#34d399' : diff === 'changed' ? '#fbbf24' : '#f87171';
  const nodeLang = n.language || (n.id === 'db' ? 'SQL' : 'TypeScript');
  const meta = n.inferred
    ? `External · ${n.language || 'service'}`
    : `${n.files} ${n.files === 1 ? 'file' : 'files'} · ${nodeLang}`;

  return (
    <button
      onMouseEnter={() => setHoverNode(n.id)}
      onMouseLeave={() => setHoverNode(null)}
      onFocus={() => setHoverNode(n.id)}
      onBlur={() => setHoverNode(null)}
      onPointerDown={e => {
        e.stopPropagation();
        e.currentTarget.setPointerCapture(e.pointerId);
        nodeDragRef.current = { id: n.id, x: e.clientX, y: e.clientY, originX: n.x, originY: n.y, moved: false };
      }}
      onPointerMove={e => {
        const d = nodeDragRef.current;
        if (!d || d.id !== n.id) return;
        const dx = e.clientX - d.x;
        const dy = e.clientY - d.y;
        if (Math.abs(dx) + Math.abs(dy) > 4) d.moved = true;
        if (d.moved) {
          setHoverNode(null);
          setPositions(p => ({
            ...p,
            [n.id]: { x: d.originX + dx / (preview ? 0.85 : zoom), y: d.originY + dy / (preview ? 0.85 : zoom) },
          }));
        }
      }}
      onPointerUp={() => {
        if (!nodeDragRef.current?.moved) {
          setSelected(n.id);
          setDetail(!impact);
        }
        window.setTimeout(() => {
          nodeDragRef.current = null;
        }, 0);
      }}
      onPointerCancel={() => {
        nodeDragRef.current = null;
      }}
      onClick={e => {
        if (e.detail === 0) {
          setSelected(n.id);
          setDetail(!impact);
        }
      }}
      className={`absolute w-[230px] cursor-grab rounded-2xl p-4 text-left ${glass} hover:bg-white/[0.08] light:hover:bg-slate-900/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 ${selected === n.id ? 'ring-1 ring-violet-300' : ''}`}
      style={{
        left: n.x,
        top: n.y,
        height: NODE_H,
        opacity: impact && distances[n.id] === undefined ? 0.25 : diff === 'removed' ? 0.35 : dimmed ? 0.3 : 1,
        transition: 'opacity 200ms, transform 200ms',
        borderColor: pending && ['api', 'redis'].includes(n.id) ? '#22d3ee' : impact ? riskColor(n.id) : diff ? diffColor : undefined,
        borderStyle: diff === 'added' ? 'dashed' : undefined,
        boxShadow:
          (pending && ['api', 'redis'].includes(n.id)) ||
          (loginTrail && (trailNodeIds && trailNodeIds.length > 0 ? trailNodeIds.includes(n.id) : ['web', 'api', 'auth', 'redis', 'db'].includes(n.id)))
            ? '0 0 28px #22d3ee55,inset 0 1px 0 #ffffff18'
            : undefined,
      }}
    >
      {pulse?.id === n.id && (
        <span key={pulse.key} className="pointer-events-none absolute -inset-1 rounded-2xl ring-2 ring-cyan-300 motion-safe:animate-[citation-pulse_1s_ease-out_3]" />
      )}
      {pending && ['api', 'redis'].includes(n.id) && (
        <span className="absolute -top-3 left-3 rounded-md border border-cyan-300 bg-[var(--atlas-bg)] px-2 py-0.5 text-xs text-cyan-200 light:text-cyan-800">
          MODIFIED
        </span>
      )}
      {diff && (
        <span className="absolute -top-3 right-3 rounded-md border bg-[var(--atlas-bg)] px-2 py-0.5 text-xs" style={{ color: diffColor, borderColor: diffColor }}>
          {diff === 'added' ? 'NEW' : diff.toUpperCase()}
        </span>
      )}
      <div className="flex items-center gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-current/15 bg-current/5" style={{ color: light ? '#5459a8' : n.color }}>
          <Icon name={n.icon} className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <h3 className="truncate text-[15px] font-semibold text-[var(--atlas-text)]">{n.name}</h3>
          <p className="truncate text-xs text-[var(--atlas-muted)]">{plainRole(n)}</p>
        </div>
      </div>
      <p className="mt-4 border-t border-white/[0.07] pt-2.5 text-xs text-[var(--atlas-muted)] light:border-slate-900/10">{meta}</p>
    </button>
  );
}
