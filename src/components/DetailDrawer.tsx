import { GraphEdge, GraphNode } from '../data/sample';
import { plainRole } from '../lib/layout';
import { button, contentGlass, primary } from '../styles/tokens';
import { Icon } from './Icon';

interface DetailDrawerProps {
  active: GraphNode;
  repoName: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  topFiles: (id: string) => string[];
  openFilePreview: (path: string) => void;
  setDetail: (v: boolean) => void;
  setSelected: (id: string | null) => void;
  ask: (text: string) => void;
  setMode: (m: string) => void;
}

function Chips({ title, items, onPick }: { title: string; items: GraphNode[]; onPick: (id: string) => void }) {
  if (!items.length) return null;
  return (
    <div className="mt-5">
      <p className="mb-2 text-xs tracking-widest text-[var(--atlas-muted)]">{title}</p>
      <div className="flex flex-wrap gap-1.5">
        {items.map(n => (
          <button
            key={n.id}
            onClick={() => onPick(n.id)}
            className="flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 text-xs transition hover:border-violet-300/40 light:border-slate-900/10"
          >
            <Icon name={n.icon} className="h-3.5 w-3.5" />
            {n.name}
          </button>
        ))}
      </div>
    </div>
  );
}

/** Plain-English summary of one component: what it is, what it talks to, where to start reading. */
export function DetailDrawer({ active, repoName, nodes, edges, topFiles, openFilePreview, setDetail, setSelected, ask, setMode }: DetailDrawerProps) {
  const byId = new Map(nodes.map(n => [n.id, n]));
  const uniq = (ids: string[]) => Array.from(new Set(ids)).map(id => byId.get(id)).filter((n): n is GraphNode => !!n);
  const talksTo = uniq(edges.filter(e => e.sourceId === active.id).map(e => e.targetId));
  const usedBy = uniq(edges.filter(e => e.targetId === active.id).map(e => e.sourceId));

  const files = active.inferred
    ? (active.evidence || []).map(p => ({ name: p.split('/').pop() || p, path: p }))
    : active.keyFiles?.length
      ? active.keyFiles.map(k => ({ name: k.name, path: k.path }))
      : active.grouped
        ? (active.memberFiles || []).map(p => ({ name: p.split('/').pop() || p, path: p }))
        : topFiles(active.id).map(f => ({ name: f, path: `${(active.path || '').replace(/^\/+/, '')}/${f}` }));

  return (
    <div className={`${contentGlass} absolute inset-x-3 bottom-5 top-5 z-20 mx-auto max-w-md overflow-y-auto rounded-2xl p-5 shadow-2xl md:inset-x-auto md:right-5 md:w-[340px]`}>
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-current/15 bg-current/5" style={{ color: active.color }}>
          <Icon name={active.icon} className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-lg font-semibold">{active.name}</h2>
          <p className="text-sm text-[var(--atlas-muted)]">{plainRole(active)}</p>
        </div>
        <button className={button} aria-label="Close details" onClick={() => setDetail(false)}>
          <Icon name="close" />
        </button>
      </div>

      <p className="mt-4 text-sm leading-6 text-[var(--atlas-body)]">
        {active.description || `Part of ${repoName.split('/')[1] || repoName}.`}
      </p>

      <div className="mt-5 grid grid-cols-2 gap-2">
        <button
          className={`${primary} justify-center`}
          onClick={() => {
            ask(`Explain ${active.name} in simple terms: what it does, and how it connects to the rest of the project.`);
            setDetail(false);
          }}
        >
          Explain simply
        </button>
        <button
          className={`${button} border border-white/15 light:border-slate-900/10`}
          onClick={() => {
            setMode('Impact');
            setDetail(false);
          }}
        >
          What breaks if I change it?
        </button>
      </div>

      <Chips title="USES" items={talksTo} onPick={id => setSelected(id)} />
      <Chips title="USED BY" items={usedBy} onPick={id => setSelected(id)} />

      {files.length > 0 && (
        <div className="mt-5">
          <p className="mb-1 text-xs tracking-widest text-[var(--atlas-muted)]">{active.inferred ? 'FOUND IN' : 'START READING HERE'}</p>
          {files.slice(0, 5).map(f => (
            <button key={f.path} className={`${button} flex min-h-9 w-full items-center gap-2 text-left font-mono text-xs text-[var(--atlas-muted)]`} onClick={() => openFilePreview(f.path)}>
              <Icon name="code" />
              <span className="truncate">{f.path}</span>
            </button>
          ))}
          {files.length > 5 && <p className="px-3 text-xs text-[var(--atlas-muted)]">+{files.length - 5} more</p>}
        </div>
      )}
    </div>
  );
}
