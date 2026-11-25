import { useEffect, useRef, useState } from 'react';
import ELK from 'elkjs/lib/elk.bundled.js';
import {
  apiClient,
  ApiClientError,
  DbTableItem,
  FileTreeEntry,
  IndexingStage,
  KeyFileItem,
} from './api/client';

type IconName = 'sun' | 'moon' | 'map' | 'search' | 'code' | 'branch' | 'chevron' | 'arrow' | 'plus' | 'minus' | 'fit' | 'chat' | 'spark' | 'layers' | 'clock' | 'close' | 'check' | 'database' | 'server' | 'globe' | 'shield' | 'box' | 'credit' | 'activity' | 'settings' | 'folder';
function Icon({ name, className = 'w-4 h-4' }: { name: IconName; className?: string }) {
  const paths: Record<IconName, React.ReactNode> = {
    sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></>,
    moon: <path d="M20.7 13.2A9 9 0 0 1 10.8 3.3a9 9 0 1 0 9.9 9.9Z"/>,
    map: <><circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18M5 6h14M5 18h14"/></>,
    search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></>,
    code: <><path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-14-2 18"/></>,
    branch: <><circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M6 7v10m0-4c8 0 12-2 12-6"/></>,
    chevron: <path d="m9 5 7 7-7 7"/>, arrow: <path d="M5 12h14m-5-5 5 5-5 5"/>,
    plus: <path d="M12 5v14M5 12h14"/>, minus: <path d="M5 12h14"/>,
    fit: <><path d="M9 3H3v6m12-6h6v6M3 15v6h6m6 0h6v-6"/><rect x="8" y="8" width="8" height="8" rx="1"/></>,
    chat: <path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l-2 2V11.5a9.5 9.5 0 0 1 19 0Z"/>,
    spark: <><path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3Z"/><path d="M21 2v4m-2-2h4"/></>,
    layers: <><path d="m12 3 10 6-10 6L2 9l10-6Zm-9 11 9 5 9-5M3 19l9 5 9-5"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    close: <path d="m6 6 12 12M6 18 18 6"/>, check: <path d="m5 12 4 4L19 6"/>,
    database: <><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/></>,
    server: <><rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6h.01M7 17h.01M12 6h5m-5 11h5"/></>,
    globe: <><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c-6 6-6 12 0 18 6-6 6-12 0-18Z"/></>,
    shield: <path d="m12 2 8 4v6c0 5-8 10-8 10S4 17 4 12V6l8-4Zm-4 10 3 3 5-6"/>,
    box: <><path d="m12 3 9 5v9l-9 5-9-5V8l9-5ZM3 8l9 5 9-5m-9 5v9M7 5l10 6"/></>,
    credit: <><rect x="2" y="4" width="20" height="16" rx="3"/><path d="M2 9h20M6 15h4"/></>,
    activity: <path d="M2 12h5l3-8 4 16 3-8h5"/>,
    settings: <><circle cx="12" cy="12" r="4"/><path d="m9 3 3-1 3 1 1 3 3 1 2 3-1 3-2 2v4l-4 2-3-1-3 1-4-3v-3l-2-3 1-4 3-1 3-3Z"/></>,
    folder: <path d="M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v10H3V6Z"/>,
  };
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className={`${className} shrink-0`} aria-hidden="true">{paths[name] || paths.box}</svg>;
}

export interface GraphNode {
  id: string;
  name: string;
  label: string;
  path: string;
  files: number;
  functions?: number;
  language?: string;
  icon: IconName;
  x: number;
  y: number;
  color: string;
  topFiles?: string[];
  keyFiles?: KeyFileItem[];
  description?: string;
}

export interface GraphEdge {
  fromIndex: number;
  toIndex: number;
  sourceId: string;
  targetId: string;
  label: string;
  sourceFile: string;
  targetFile: string;
}

const SAMPLE_NODES: GraphNode[] = [
  { id: 'web', name: 'Next.js Frontend', label: 'FRONTEND', path: '/apps/web', files: 48, functions: 86, language: 'TypeScript', icon: 'globe', x: 280, y: 38, color: '#a5b4fc', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'api', name: 'API Gateway', label: 'GATEWAY', path: '/services/api', files: 24, functions: 52, language: 'TypeScript', icon: 'server', x: 280, y: 207, color: '#67e8f9', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'auth', name: 'Auth Service', label: 'SERVICE', path: '/services/auth', files: 18, functions: 41, language: 'TypeScript', icon: 'shield', x: 20, y: 390, color: '#c4b5fd', topFiles: ['login.ts', 'session.ts'] },
  { id: 'product', name: 'Product Service', label: 'SERVICE', path: '/services/products', files: 32, functions: 64, language: 'TypeScript', icon: 'box', x: 280, y: 390, color: '#a5b4fc', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'payments', name: 'Payments Service', label: 'SERVICE · STRIPE', path: '/services/payments', files: 16, functions: 38, language: 'TypeScript', icon: 'credit', x: 540, y: 390, color: '#f9a8d4', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'redis', name: 'Redis Cache', label: 'CACHE', path: '/infra/redis', files: 6, functions: 12, language: 'TypeScript', icon: 'layers', x: 20, y: 589, color: '#fda4af', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'db', name: 'PostgreSQL', label: 'DATABASE', path: '/infra/postgres', files: 12, functions: 24, language: 'SQL', icon: 'database', x: 280, y: 589, color: '#7dd3fc', topFiles: ['schema.sql', 'migrations.sql'] },
  { id: 'worker', name: 'Order Worker', label: 'QUEUE WORKER', path: '/workers/orders', files: 14, functions: 25, language: 'TypeScript', icon: 'activity', x: 540, y: 589, color: '#fcd34d', topFiles: ['index.ts', 'handlers.ts'] },
];
const SAMPLE_CONNECTIONS: [number, number][] = [[0, 1], [1, 2], [1, 3], [1, 4], [2, 5], [2, 6], [3, 6], [4, 7], [7, 6]];
const SAMPLE_PAYLOADS = ['HTTPS request', 'Session token', 'Product query', 'Payment intent', 'Session lookup', 'User lookup', 'Product rows', 'Order event', 'Order insert'];
const SAMPLE_FILES: FileTreeEntry[] = [
  { path: 'apps', name: 'apps', isDir: true, depth: 0, size: 0, functions: 0, language: 'Folder' },
  { path: 'apps/web', name: 'web', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'services', name: 'services', isDir: true, depth: 0, size: 0, functions: 0, language: 'Folder' },
  { path: 'services/api', name: 'api', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'services/auth', name: 'auth', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'services/products', name: 'products', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'services/payments', name: 'payments', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'workers', name: 'workers', isDir: true, depth: 0, size: 0, functions: 0, language: 'Folder' },
  { path: 'workers/orders', name: 'orders', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'infra', name: 'infra', isDir: true, depth: 0, size: 0, functions: 0, language: 'Folder' },
  { path: 'infra/postgres', name: 'postgres', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'infra/redis', name: 'redis', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
];

const loginEdges = [0, 1, 4, 5];
const historyDiffs: Record<number, Record<string, 'added' | 'changed' | 'removed'>> = {
  0: {}, 1: { worker: 'added', payments: 'changed', db: 'changed' },
  2: { payments: 'added', api: 'changed', worker: 'removed' },
  3: { auth: 'added', api: 'changed', redis: 'removed' },
};

const elk = new ELK();

async function computeElkLayout(
  rawNodes: Omit<GraphNode, 'x' | 'y'>[],
  rawEdges: { sourceId: string; targetId: string }[],
): Promise<GraphNode[]> {
  if (!rawNodes.length) return [];
  const nodeIds = new Set(rawNodes.map(n => n.id));
  const validEdges = rawEdges.filter(e => nodeIds.has(e.sourceId) && nodeIds.has(e.targetId) && e.sourceId !== e.targetId);

  const graph = {
    id: 'root',
    layoutOptions: {
      'elk.algorithm': 'layered',
      'elk.direction': 'DOWN',
      'elk.spacing.nodeNode': '40',
      'elk.layered.spacing.nodeNodeBetweenLayers': '65',
      'elk.layered.nodePlacement.strategy': 'BRANDES_KOEPF',
      'elk.alignment': 'CENTER',
    },
    children: rawNodes.map(n => ({
      id: n.id,
      width: 230,
      height: 148,
    })),
    edges: validEdges.map((e, i) => ({
      id: `e_${i}`,
      sources: [e.sourceId],
      targets: [e.targetId],
    })),
  };

  try {
    const laidOut = await elk.layout(graph);
    const children = laidOut.children || [];
    const xs = children.map(c => c.x ?? 0);
    const minX = xs.length ? Math.min(...xs) : 0;
    const maxX = xs.length ? Math.max(...xs.map(x => x + 230)) : 790;
    const totalW = maxX - minX;
    // Center horizontally inside the 790px reference canvas
    const offsetX = Math.max(10, Math.round((790 - totalW) / 2) - minX);

    const coordMap: Record<string, { x: number; y: number }> = {};
    children.forEach(c => {
      coordMap[c.id] = {
        x: Math.round((c.x ?? 0) + offsetX),
        y: Math.round((c.y ?? 0) + 28),
      };
    });

    return rawNodes.map((n, idx) => ({
      ...n,
      x: coordMap[n.id]?.x ?? (idx % 3) * 260 + 20,
      y: coordMap[n.id]?.y ?? Math.floor(idx / 3) * 190 + 38,
    }));
  } catch {
    return rawNodes.map((n, idx) => ({
      ...n,
      x: (idx % 3) * 260 + 20,
      y: Math.floor(idx / 3) * 190 + 38,
    }));
  }
}

function edgePoints(from: { x: number; y: number }, to: { x: number; y: number }) {
  const sameRow = Math.abs(from.y - to.y) < 80;
  const x1 = from.x + (sameRow ? 230 : 115), y1 = from.y + (sameRow ? 70 : 150);
  const x2 = to.x + (sameRow ? 0 : 115), y2 = to.y + (sameRow ? 70 : 0);
  return { x1, y1, x2, y2, sameRow, mx: (x1 + x2) / 2, my: (y1 + y2) / 2 };
}
function repositoryName(value: string) {
  try {
    return new URL(value.trim()).pathname.split('/').filter(Boolean).slice(0, 2).join('/').replace(/\.git$/, '') || 'repository';
  } catch {
    return value.trim().replace(/^\/+|\/+$/g, '').replace(/\.git$/, '') || 'repository';
  }
}
const glass = 'border border-white/[0.14] light:border-slate-900/10 bg-white/[0.06] backdrop-blur-2xl light:bg-white/55 light:backdrop-blur-[32px] shadow-[0_8px_32px_#00000015,inset_0_1px_0_#ffffff18]';
const contentGlass = 'border border-white/[0.14] light:border-slate-900/10 bg-white/[0.10] backdrop-blur-3xl light:bg-white/55 light:backdrop-blur-[32px] shadow-[0_8px_32px_#00000035,inset_0_1px_0_#ffffff20]';
const button = 'min-h-11 rounded-xl px-3 text-sm transition duration-250 hover:bg-white/10 light:hover:bg-slate-900/10 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300';
const primary = `${button} bg-gradient-to-r from-cyan-300 to-violet-400 font-semibold text-slate-950 hover:shadow-[0_0_25px_#8b5cf650]`;
type Message = { role: 'user'; text: string } | { role: 'atlas'; text: string; citation: string; nodeId: string };

function Modal({ title, onClose, children, compact = false }: { title: string; onClose: () => void; children: React.ReactNode; compact?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const before = document.activeElement as HTMLElement;
    (ref.current?.querySelector('input') as HTMLElement | null)?.focus();
    if (!ref.current?.contains(document.activeElement)) ref.current?.focus();
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'Tab') {
        const items = ref.current?.querySelectorAll<HTMLElement>('button,input,textarea,[tabindex="0"]');
        if (!items?.length) return;
        const first = items[0], last = items[items.length - 1];
        if (e.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener('keydown', handler);
    return () => { document.removeEventListener('keydown', handler); before?.focus(); };
  }, []);
  return <div className={`fixed inset-0 z-50 flex justify-center bg-black/50 p-4 backdrop-blur-sm ${compact ? 'items-start pt-[20vh]' : 'items-center'}`} onMouseDown={onClose}>
    <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className={`${contentGlass} max-h-[75vh] w-full ${compact ? 'max-w-xl p-4' : 'max-w-3xl p-7'} overflow-y-auto rounded-3xl outline-none`} onMouseDown={e => e.stopPropagation()}>
      <div className="mb-6 flex items-center justify-between"><h2 className="text-xl font-semibold">{title}</h2><button className={button} aria-label="Close dialog" onClick={onClose}><Icon name="close"/></button></div>{children}
    </div>
  </div>;
}

function CommandPalette({ onClose, items }: { onClose: () => void; items: { title: string; sub: string; group: string; run: () => void }[] }) {
  const [query, setQuery] = useState('');
  const [index, setIndex] = useState(0);
  const list = items.filter(x => `${x.title} ${x.sub}`.toLowerCase().includes(query.toLowerCase()));
  const run = (i: number) => { list[i]?.run(); onClose(); };
  return <Modal title="Search RepoAtlas" compact onClose={onClose}>
    <div onKeyDown={e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        const next = list.length ? (index + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length : 0;
        setIndex(next);
        document.getElementById(`command-${next}`)?.scrollIntoView({ block: 'nearest' });
      }
      if (e.key === 'Enter' && list.length) { e.preventDefault(); run(index); }
    }}>
      <div className="flex items-center gap-3 rounded-xl border border-white/[0.14] light:border-slate-900/10 px-3"><Icon name="search"/><input role="combobox" aria-expanded="true" aria-controls="command-results" aria-activedescendant={list.length ? `command-${index}` : undefined} aria-label="Search components, files and actions" value={query} onChange={e => { setQuery(e.target.value); setIndex(0); }} placeholder="Components, files, actions…" className="min-h-11 w-full bg-transparent text-sm outline-none"/></div>
      <div id="command-results" role="listbox" className="mt-3 max-h-[35vh] overflow-y-auto">
        {['Components', 'Files', 'Actions'].map(group => <div key={group}>{list.some(x => x.group === group) && <p className="px-3 pb-1 pt-3 text-xs tracking-widest text-[var(--atlas-muted)]">{group.toUpperCase()}</p>}{list.filter(x => x.group === group).map(x => { const i = list.indexOf(x); return <button key={`${group}-${x.title}-${x.sub}`} id={`command-${i}`} role="option" aria-selected={i === index} className={`${button} flex w-full items-center justify-between gap-3 text-left ${i === index ? 'bg-violet-300/15 text-white light:text-slate-950' : 'text-[var(--atlas-body)]'}`} onMouseEnter={() => setIndex(i)} onClick={() => run(i)}><span className="truncate">{x.title}</span><span className="truncate font-mono text-xs text-[var(--atlas-muted)]">{x.sub}</span></button>; })}</div>)}
        {!list.length && <p className="p-5 text-sm text-[var(--atlas-muted)]">No results found.</p>}
      </div><div className="mt-3 flex gap-4 border-t border-white/10 light:border-slate-900/10 pt-3 text-xs text-[var(--atlas-muted)]"><span>↑ ↓ Navigate</span><span>↵ Open</span><span className="ml-auto">Esc Close</span></div>
    </div>
  </Modal>;
}

function SequenceDiagram({ nodes, edges }: { nodes: GraphNode[]; edges: GraphEdge[] }) {
  const actors = nodes.length >= 3 ? nodes.slice(0, 5).map(n => n.name.slice(0, 18)) : ['Frontend', 'API Gateway', 'Auth', 'Redis', 'PostgreSQL'];
  const steps: [number, number, string][] = edges.length >= 2
    ? edges.slice(0, 9).map(e => [
        Math.min(actors.length - 1, e.fromIndex % actors.length),
        Math.min(actors.length - 1, e.toIndex % actors.length === e.fromIndex % actors.length ? (e.toIndex + 1) % actors.length : e.toIndex % actors.length),
        e.label,
      ])
    : [[0, 1, 'POST /login · credentials'], [1, 2, 'Validate credentials'], [2, 3, 'GET session key'], [3, 2, 'Cache miss'], [2, 4, 'SELECT user by email'], [4, 2, 'User record + password hash'], [2, 3, 'SET session · TTL 24h'], [2, 1, 'Signed session token'], [1, 0, '200 OK · session cookie']];
  return <div className="h-full overflow-auto px-5 pb-20 pt-20">
    <svg viewBox="0 0 850 650" className="mx-auto w-full min-w-[600px] max-w-4xl" role="img" aria-label="Request and dependency sequence across components">
      <defs><marker id="sequence-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="#c4b5fd"/></marker></defs>
      {actors.map((actor, i) => <g key={`${actor}-${i}`}>
        <rect x={i * 166 + 8} y="0" width="142" height="48" rx="12" className="fill-white/[0.06] stroke-white/[0.14] light:fill-slate-900/5 light:stroke-slate-900/10"/>
        <text x={i * 166 + 79} y="29" textAnchor="middle" fill="var(--atlas-text)" fontSize="14">{actor}</text>
        <path d={`M${i * 166 + 79} 48V625`} className="stroke-indigo-300/40 light:stroke-slate-900/30" strokeDasharray="5 7"/>
      </g>)}
      {steps.map(([a, b, text], i) => { const y = 93 + i * 59; return <g key={`${text}-${i}`}><path d={`M${a * 166 + 79} ${y}H${b * 166 + 79}`} stroke={a < b ? '#67e8f9' : '#c4b5fd'} strokeWidth="1.5" strokeDasharray={a > b ? '5 4' : undefined} markerEnd="url(#sequence-arrow)"/><text x={(a + b) * 83 + 79} y={y - 10} textAnchor="middle" fill="var(--atlas-body)" fontSize="12">{i + 1}. {text}</text><rect x={b * 166 + 75} y={y} width="8" height="24" rx="2" fill="#a5b4fc"/></g>; })}
    </svg>
  </div>;
}

function DatabaseDiagram({ dbTables }: { dbTables: DbTableItem[] }) {
  const defaultTables = [
    { name: 'users', x: 20, y: 30, fields: ['id · uuid · PK', 'email · varchar(255)', 'password_hash · text', 'created_at · timestamp'] },
    { name: 'orders', x: 370, y: 30, fields: ['id · uuid · PK', 'user_id · uuid · FK', 'total · decimal', 'status · order_status'] },
    { name: 'products', x: 20, y: 330, fields: ['id · uuid · PK', 'name · varchar(255)', 'price · decimal', 'stock · integer'] },
    { name: 'order_items', x: 370, y: 330, fields: ['id · uuid · PK', 'order_id · uuid · FK', 'product_id · uuid · FK', 'quantity · integer'] },
  ];
  const tables = dbTables.length
    ? dbTables.slice(0, 4).map((t, i) => ({
        name: t.name,
        x: i % 2 === 0 ? 20 : 370,
        y: i < 2 ? 30 : 330,
        fields: t.fields.length ? t.fields : ['id · uuid · PK'],
      }))
    : defaultTables;
  return <div className="h-full overflow-auto px-5 pb-20 pt-20"><div className="relative mx-auto h-[600px] w-[650px]">
    <svg className="absolute inset-0 h-full w-full" role="img" aria-label="Database schema relationships">{tables.length > 1 && ['M280 115H370', ...(tables.length > 2 ? ['M500 250V330'] : []), ...(tables.length > 3 ? ['M280 415H370'] : [])].map((d, i) => <g key={d}><path d={d} fill="none" stroke="#a5b4fc" strokeWidth="2"/><text x={i === 1 ? 510 : 294} y={i === 0 ? 104 : i === 1 ? 295 : 404} fill="var(--atlas-body)" fontSize="12">1 : N</text></g>)}</svg>
    {tables.map(t => <div key={t.name} className={`${glass} absolute w-[260px] rounded-2xl`} style={{ left: t.x, top: t.y }}><h3 className="flex items-center gap-2 border-b border-white/15 light:border-slate-900/10 p-4 font-mono text-sm font-medium text-cyan-200 light:text-cyan-800"><Icon name="database"/>{t.name}</h3><div className="p-3">{t.fields.map(field => <p key={field} className="px-1 py-2 font-mono text-sm text-[var(--atlas-body)]">{field}</p>)}</div></div>)}
  </div></div>;
}

export default function App() {
  const [screen, setScreen] = useState('landing');
  const [light, setLight] = useState(false);
  const [mapped, setMapped] = useState(false);
  const [pending, setPending] = useState(false);
  const [pulse, setPulse] = useState<{ id: string; key: number } | null>(null);
  const [repo, setRepo] = useState('');
  const [activeRepoId, setActiveRepoId] = useState<string | null>(null);
  const [activeRepoName, setActiveRepoName] = useState('');
  const repoName = activeRepoName || repositoryName(repo);
  const [progress, setProgress] = useState(0);
  const [indexingStage, setIndexingStage] = useState<IndexingStage>('cloning');
  const [indexingMessage, setIndexingMessage] = useState('');
  const [indexedFilesCount, setIndexedFilesCount] = useState(0);
  const [indexedFunctionsCount, setIndexedFunctionsCount] = useState(0);
  const [errorState, setErrorState] = useState<{ title: string; message: string; code: string } | null>(null);

  const [nodes, setNodes] = useState<GraphNode[]>(SAMPLE_NODES);
  const [edges, setEdges] = useState<GraphEdge[]>(() =>
    SAMPLE_CONNECTIONS.map(([a, b], i) => ({
      fromIndex: a,
      toIndex: b,
      sourceId: SAMPLE_NODES[a].id,
      targetId: SAMPLE_NODES[b].id,
      label: SAMPLE_PAYLOADS[i],
      sourceFile: `${SAMPLE_NODES[a].path}/index.ts`,
      targetFile: `${SAMPLE_NODES[b].path}/handlers.ts`,
    })),
  );
  const [fileTree, setFileTree] = useState<FileTreeEntry[]>(SAMPLE_FILES);
  const [techStack, setTechStack] = useState<string[]>(['TypeScript', 'Next.js', 'PostgreSQL']);
  const [dbTables, setDbTables] = useState<DbTableItem[]>([]);
  const [fileContentModal, setFileContentModal] = useState<{ path: string; content: string; language: string; loading: boolean } | null>(null);

  const [view, setView] = useState('System');
  const [mode, setMode] = useState('Explore');
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState(false);
  const [sidebar, setSidebar] = useState(true);
  const [chatOpen, setChatOpen] = useState(true);
  const [search, setSearch] = useState('');
  const [command, setCommand] = useState(false);
  const [modal, setModal] = useState<string | null>(null);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [thinking, setThinking] = useState(false);
  const [toast, setToast] = useState('');
  const [timeline, setTimeline] = useState(false);
  const [commit, setCommit] = useState(0);
  const [zoom, setZoom] = useState(0.62);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number } | null>(null);
  const [branch, setBranch] = useState('main');
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});
  const nodeDrag = useRef<{ id: string; x: number; y: number; originX: number; originY: number; moved: boolean } | null>(null);
  const [hoverNode, setHoverNode] = useState<string | null>(null);
  const [hoverEdge, setHoverEdge] = useState<number | null>(null);
  const [edgeDetail, setEdgeDetail] = useState<number | null>(null);
  const [loginTrail, setLoginTrail] = useState(false);
  const [loginStep, setLoginStep] = useState(0);

  const connections = edges.map(e => [e.fromIndex, e.toIndex] as [number, number]);
  const payloads = edges.map(e => e.label);

  const topFiles = (id: string) => {
    const found = nodes.find(n => n.id === id);
    if (found?.topFiles?.length) return found.topFiles;
    return id === 'db' ? ['schema.sql', 'migrations.sql'] : id === 'auth' ? ['login.ts', 'session.ts'] : ['index.ts', 'handlers.ts'];
  };

  useEffect(() => {
    setLoginStep(0);
    if (!loginTrail) return;
    let step = 0;
    const timer = window.setInterval(() => { step++; setLoginStep(step); if (step === 4) window.clearInterval(timer); }, 650);
    return () => window.clearInterval(timer);
  }, [loginTrail]);

  const canvasRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      setZoom(Math.min(.9, (entry.contentRect.width - 24) / 790, (entry.contentRect.height - 90) / 750));
      setPan({ x: 0, y: 0 });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [screen, sidebar, chatOpen, mapped]);

  const active = nodes.find(n => n.id === selected);
  const totalFiles = indexedFilesCount || nodes.reduce((sum, n) => sum + n.files, 0);
  const notify = (text: string) => { setToast(text); window.setTimeout(() => setToast(''), 4500); };

  useEffect(() => {
    const key = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key === 'k') { e.preventDefault(); setCommand(v => !v); } };
    window.addEventListener('keydown', key); return () => window.removeEventListener('keydown', key);
  }, []);

  function formatErrorTitle(code: string): string {
    if (code === 'invalid_url') return 'Invalid GitHub URL';
    if (code === 'private_repo') return 'Private or inaccessible repository';
    if (code === 'too_large') return 'Repository exceeds size limit';
    if (code === 'parse_failed') return 'Repository parsing failed';
    return 'Unable to map repository';
  }

  async function startMappingRepository(targetUrl?: string) {
    const urlToMap = (targetUrl ?? repo).trim();
    if (!urlToMap) return;
    setErrorState(null);
    setProgress(5);
    setIndexingStage('cloning');
    setIndexingMessage(`Validating ${repositoryName(urlToMap)}…`);
    setIndexedFilesCount(0);
    setIndexedFunctionsCount(0);
    setActiveRepoName(repositoryName(urlToMap));
    setScreen('indexing');

    try {
      const created = await apiClient.createRepo(urlToMap);
      setActiveRepoId(created.repo_id);
      setActiveRepoName(created.name);
    } catch (err) {
      const code = err instanceof ApiClientError ? err.code : 'invalid_url';
      const message = err instanceof Error ? err.message : 'Could not start repository indexing.';
      setErrorState({
        title: formatErrorTitle(code),
        message,
        code,
      });
    }
  }

  function loadSampleWorkspace() {
    setErrorState(null);
    setActiveRepoId(null);
    setRepo('https://github.com/acme/shopflow');
    setActiveRepoName('acme/shopflow');
    setBranch('main');
    setNodes(SAMPLE_NODES);
    setEdges(
      SAMPLE_CONNECTIONS.map(([a, b], i) => ({
        fromIndex: a,
        toIndex: b,
        sourceId: SAMPLE_NODES[a].id,
        targetId: SAMPLE_NODES[b].id,
        label: SAMPLE_PAYLOADS[i],
        sourceFile: `${SAMPLE_NODES[a].path}/index.ts`,
        targetFile: `${SAMPLE_NODES[b].path}/handlers.ts`,
      })),
    );
    setFileTree(SAMPLE_FILES);
    setTechStack(['TypeScript', 'Next.js', 'PostgreSQL']);
    setDbTables([]);
    setIndexedFilesCount(SAMPLE_NODES.reduce((s, n) => s + n.files, 0));
    setIndexedFunctionsCount(342);
    setPositions({});
    setSelected(null);
    setDetail(false);
    setEdgeDetail(null);
    setMapped(true);
    setScreen('workspace');
    notify('Sample architecture map loaded');
  }

  async function openFilePreview(filePath: string) {
    const cleanPath = filePath.replace(/^\/+/, '');
    setModal(filePath.startsWith('/') ? filePath : `/${filePath}`);
    if (!activeRepoId) {
      setFileContentModal({
        path: cleanPath,
        language: 'TypeScript',
        loading: false,
        content: `export async function handler(request: Request) {\n  const session = await validateSession(request);\n  if (!session) return unauthorized();\n\n  return { user: session.user, status: "ok" };\n}`,
      });
      return;
    }
    setFileContentModal({ path: cleanPath, content: '', language: '', loading: true });
    try {
      const res = await apiClient.getRepoFileContent(activeRepoId, cleanPath);
      setFileContentModal({
        path: res.path,
        content: res.content || '// Empty file',
        language: res.language,
        loading: false,
      });
    } catch (err) {
      setFileContentModal({
        path: cleanPath,
        content: err instanceof Error ? `// ${err.message}` : '// Could not load file content',
        language: 'Text',
        loading: false,
      });
    }
  }

  // Poll /repos/{id}/status while on indexing screen
  useEffect(() => {
    if (screen !== 'indexing' || !activeRepoId || errorState) return;
    let cancelled = false;

    const poll = async () => {
      try {
        const status = await apiClient.getRepoStatus(activeRepoId);
        if (cancelled) return;
        setIndexingStage(status.stage);
        setProgress(status.progress);
        setIndexedFilesCount(status.files);
        setIndexedFunctionsCount(status.functions);
        setIndexingMessage(status.message);
        if (status.branch) setBranch(status.branch);

        if (status.stage === 'error') {
          const code = status.error_code || 'parse_failed';
          setErrorState({
            title: formatErrorTitle(code),
            message: status.message || 'An error occurred while indexing this repository.',
            code,
          });
          return;
        }

        if (status.stage === 'done') {
          const [graphRes, filesRes] = await Promise.all([
            apiClient.getRepoGraph(activeRepoId),
            apiClient.getRepoFiles(activeRepoId),
          ]);
          if (cancelled) return;

          const rawNodes: Omit<GraphNode, 'x' | 'y'>[] = graphRes.nodes.map(n => ({
            id: n.id,
            name: n.name,
            label: n.label,
            path: n.path,
            files: n.files,
            functions: n.functions,
            language: n.language,
            icon: (n.icon as IconName) || 'box',
            color: n.color || '#a5b4fc',
            topFiles: n.topFiles?.length ? n.topFiles : ['index.ts'],
            keyFiles: n.keyFiles || [],
            description: n.description,
          }));

          const laidOutNodes = await computeElkLayout(
            rawNodes,
            graphRes.edges.map(e => ({ sourceId: e.source, targetId: e.target })),
          );
          if (cancelled) return;

          const nodeIndexById: Record<string, number> = {};
          laidOutNodes.forEach((n, idx) => {
            nodeIndexById[n.id] = idx;
          });

          const mappedEdges: GraphEdge[] = graphRes.edges
            .filter(e => nodeIndexById[e.source] !== undefined && nodeIndexById[e.target] !== undefined)
            .map(e => ({
              fromIndex: nodeIndexById[e.source],
              toIndex: nodeIndexById[e.target],
              sourceId: e.source,
              targetId: e.target,
              label: e.label || 'imports',
              sourceFile: e.sourceFile || `${laidOutNodes[nodeIndexById[e.source]].path}/index`,
              targetFile: e.targetFile || `${laidOutNodes[nodeIndexById[e.target]].path}/index`,
            }));

          setNodes(laidOutNodes);
          setEdges(mappedEdges);
          setFileTree(filesRes.files || []);
          setActiveRepoName(graphRes.name);
          setBranch(graphRes.branch || 'main');
          setTechStack(graphRes.techStack?.length ? graphRes.techStack : ['Python', 'TypeScript']);
          setDbTables(graphRes.database || []);
          setIndexedFilesCount(graphRes.files);
          setIndexedFunctionsCount(graphRes.functions);
          setPositions({});
          setSelected(null);
          setDetail(false);
          setEdgeDetail(null);
          setMapped(true);
          setScreen('workspace');
          notify('Your architecture map is ready');
        }
      } catch (err) {
        if (cancelled) return;
        const code = err instanceof ApiClientError ? err.code : 'parse_failed';
        const message = err instanceof Error ? err.message : 'Failed to fetch indexing status.';
        setErrorState({
          title: formatErrorTitle(code),
          message,
          code,
        });
      }
    };

    poll();
    const timer = window.setInterval(poll, 900);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [screen, activeRepoId, errorState]);

  function proposeChange() {
    setPending(true); setMode('Changes'); setLoginTrail(false); setView('System'); setDetail(false); setModal('Review change');
  }
  function discardChange() { setPending(false); setMode('Explore'); setModal(null); notify('Change request discarded'); }
  function citeNode(id: string) {
    const target = nodes.find(item => item.id === id) || nodes[0];
    if (!target) return;
    setSelected(target.id); setView('System'); setDetail(false); setMode('Explore'); setEdgeDetail(null);
    const el = canvasRef.current;
    const n = { ...target, ...(positions[target.id] || {}) };
    if (el) setPan({ x: -(n.x + 115 - 395) * zoom, y: el.clientHeight / 2 - 64 - (n.y + 75) * zoom });
    setPulse({ id: target.id, key: Date.now() });
  }
  function ask(text: string) {
    if (!text.trim()) return;
    setInput(''); setChatOpen(true);
    setMessages(v => [...v, { role: 'user', text }]);
    if (/add|implement|rate limit/i.test(text)) {
      const apiNode = nodes.find(n => n.id.includes('api') || n.label.includes('API')) || nodes[0];
      setMessages(v => [...v, { role: 'atlas', text: `Proposed a Redis-backed rate limiter for ${apiNode?.name || 'API Gateway'}. Review the two-file change before approving.`, citation: `${apiNode?.path.slice(1) || 'api'}/${topFiles(apiNode?.id || 'api')[0]}:12`, nodeId: apiNode?.id || 'api' }]);
      proposeChange(); return;
    }
    setThinking(true);
    window.setTimeout(() => {
      const redis = /redis|cache/i.test(text);
      if (/login/i.test(text)) { setLoginTrail(false); window.setTimeout(() => setLoginTrail(true), 30); setView('System'); setMode('Explore'); setDetail(false); setPan({ x: 0, y: 0 }); }
      const subject = (redis ? nodes.find(n => n.id.includes('redis') || n.label.includes('CACHE')) : undefined)
        || nodes.find(n => text.toLowerCase().includes(n.name.toLowerCase()))
        || nodes.find(n => n.id.includes('auth') || n.id.includes('api'))
        || nodes[0];
      const topF = topFiles(subject.id)[0] || 'index.ts';
      setMessages(v => [...v, {
        role: 'atlas',
        text: subject.description || `${subject.name} handles requests in ${subject.path} across ${subject.files} files. Select its citation to inspect the component and its connections.`,
        citation: `${subject.path.slice(1)}/${topF}:12`,
        nodeId: subject.id,
      }]);
      setThinking(false);
    }, 600);
  }

  const impact = mode === 'Impact';
  const distances: Record<string, number> = {};
  if (selected) {
    distances[selected] = 0;
    for (let depth = 0; depth < nodes.length; depth++) {
      connections.forEach(([a, b]) => {
        if (nodes[b] && nodes[a] && distances[nodes[b].id] === depth && distances[nodes[a].id] === undefined) {
          distances[nodes[a].id] = depth + 1;
        }
      });
    }
  }
  const affected = nodes.filter(n => (distances[n.id] ?? 0) > 0);
  const riskColor = (id: string) => distances[id] === 0 ? (light ? '#6d28d9' : '#c4b5fd') : distances[id] === 1 ? (light ? '#b91c1c' : '#f87171') : distances[id] === 2 ? (light ? '#92400e' : '#fbbf24') : (light ? '#047857' : '#34d399');
  const positioned = nodes.map(n => ({ ...n, ...(positions[n.id] || {}) }));
  const edgeMid = edgeDetail === null || !connections[edgeDetail] ? null : edgePoints(positioned[connections[edgeDetail][0]], positioned[connections[edgeDetail][1]]);
  const canvasWidth = canvasRef.current?.clientWidth || 800;
  const canvasHeight = canvasRef.current?.clientHeight || 600;
  const anchorX = edgeMid ? canvasWidth / 2 + (edgeMid.mx - 395) * zoom + pan.x : 0;
  const anchorY = edgeMid ? 64 + edgeMid.my * zoom + pan.y : 0;
  const popoverLeft = Math.max(12, Math.min(canvasWidth - 300, anchorX - 144));
  const popoverBelow = anchorY + 240 < canvasHeight;
  const popoverTop = popoverBelow ? anchorY + 16 : anchorY - 16;

  const stageOrder: IndexingStage[] = ['cloning', 'parsing', 'graphing', 'embedding', 'done'];
  const currentStageIndex = stageOrder.indexOf(indexingStage);

  const map = (preview = false) => {
    const renderNodes = preview ? SAMPLE_NODES : positioned;
    const renderConnections = preview ? SAMPLE_CONNECTIONS : connections;
    const renderPayloads = preview ? SAMPLE_PAYLOADS : payloads;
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
        {renderNodes.map(n => { const diff = historyDiffs[commit]?.[n.id]; const diffColor = diff === 'added' ? '#34d399' : diff === 'changed' ? '#fbbf24' : '#f87171';
          const nodeLang = n.language || (n.id === 'db' ? 'SQL' : 'TypeScript');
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
          <p className="truncate font-mono text-xs text-[var(--atlas-muted)]">{n.path}</p><div className="mt-3 flex items-center justify-between border-t border-white/[0.07] light:border-slate-900/10 pt-2.5 text-xs text-[var(--atlas-muted)]"><span>{n.files} files</span><span className="flex items-center gap-1.5"><span className={`h-1.5 w-1.5 rounded-full ${nodeLang === 'SQL' ? 'bg-sky-300' : nodeLang === 'Python' ? 'bg-cyan-300' : 'bg-indigo-300'}`}/>{nodeLang}</span></div>
          {hoverNode === n.id && !nodeDrag.current && <span role="tooltip" className={`${glass} pointer-events-none absolute bottom-full left-0 z-40 mb-3 block w-64 rounded-xl p-3 font-mono text-xs leading-6 text-[var(--atlas-text)]`}><span className="block text-cyan-200 light:text-cyan-800">{n.path}</span>Top files: {(n.topFiles || topFiles(n.id)).join(', ')}</span>}
        </button>; })}
      </div>
      {edgeDetail !== null && !preview && edges[edgeDetail] && <div onPointerDown={e => e.stopPropagation()} className={`${contentGlass} absolute z-30 w-72 rounded-2xl p-4`} style={{ left: popoverLeft, top: popoverTop, transform: popoverBelow ? undefined : 'translateY(-100%)' }}>
        <span aria-hidden="true" className="absolute h-3 w-3 rotate-45 border-white/20 light:border-slate-900/10 bg-white/10" style={{ left: Math.max(14, Math.min(270, anchorX - popoverLeft - 6)), ...(popoverBelow ? { top: -7, borderTopWidth: 1, borderLeftWidth: 1 } : { bottom: -7, borderRightWidth: 1, borderBottomWidth: 1 }) }}/>
        <div className="flex items-center justify-between"><h3 className="text-sm font-medium">Connection details</h3><button className={button} aria-label="Close connection" onClick={() => setEdgeDetail(null)}><Icon name="close"/></button></div><p className="text-sm text-cyan-200 light:text-cyan-800">{nodes[edges[edgeDetail].fromIndex]?.name} → {nodes[edges[edgeDetail].toIndex]?.name}</p><p className="mt-3 text-sm text-[var(--atlas-muted)]">Payload: {edges[edgeDetail].label}</p><p className="mt-2 break-all font-mono text-xs leading-6 text-[var(--atlas-muted)]">{edges[edgeDetail].sourceFile}<br/>calls {edges[edgeDetail].targetFile}</p>
      </div>}
    </div>;
  };

  return <div data-theme={light ? 'light' : 'dark'} style={{ '--atlas-bg': light ? '#eef1f8' : '#070a13', '--atlas-text': light ? '#182236' : '#f1f5f9', '--atlas-body': light ? '#334155' : '#e2e8f0', '--atlas-muted': light ? '#475569' : '#cbd5e1' } as React.CSSProperties} className={`relative overflow-x-hidden bg-[var(--atlas-bg)] font-sans text-[var(--atlas-text)] selection:bg-violet-500/40 ${screen === 'workspace' ? 'flex h-dvh flex-col overflow-hidden' : 'min-h-dvh'}`}>
    <div className="pointer-events-none fixed inset-0 overflow-hidden"><div className="absolute -left-40 -top-72 h-[650px] w-[800px] rounded-full bg-indigo-600/15 light:bg-indigo-300/30 blur-[140px] motion-safe:animate-[drift_24s_ease-in-out_infinite]"/><div className="absolute -right-60 top-20 h-[800px] w-[700px] rounded-full bg-violet-600/15 light:bg-indigo-200/35 blur-[150px] motion-safe:animate-[drift_31s_ease-in-out_infinite_reverse]"/><div className="absolute bottom-[-500px] left-1/3 h-[800px] w-[700px] rounded-full bg-cyan-500/15 light:bg-cyan-200/35 blur-[150px] motion-safe:animate-[drift_39s_ease-in-out_infinite]"/></div>
    <svg aria-hidden="true" className="pointer-events-none fixed inset-0 h-full w-full opacity-[0.035]" xmlns="http://www.w3.org/2000/svg"><filter id="noise"><feTurbulence type="fractalNoise" baseFrequency=".8" numOctaves="3" stitchTiles="stitch"/></filter><rect width="100%" height="100%" filter="url(#noise)"/></svg>
    <header className="relative z-20 flex h-16 shrink-0 items-center justify-between gap-4 border-b border-white/[0.07] light:border-slate-900/10 px-5 lg:px-7">
      <div className="flex min-w-0 items-center gap-6"><button onClick={() => setScreen('landing')} className="flex min-h-11 items-center gap-2.5 text-xl font-semibold tracking-tight focus-visible:ring-2 focus-visible:ring-cyan-300"><span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-200 to-violet-400 text-slate-950 shadow-[0_0_25px_#8b5cf630]"><Icon name="map" className="h-6 w-6"/></span>RepoAtlas<span className="ml-1 rounded-md border border-violet-300/20 bg-violet-400/10 px-1.5 py-0.5 text-xs font-normal tracking-normal text-violet-200 light:text-violet-800">BETA</span></button></div>
      <div className="flex items-center gap-2 md:gap-4"><button aria-label={light ? 'Switch to dark theme' : 'Switch to light theme'} aria-pressed={light} onClick={() => setLight(v => !v)} className={`${button} flex items-center gap-2 border border-white/15 light:border-slate-900/10`}><Icon name={light ? 'moon' : 'sun'}/><span className="hidden md:inline">{light ? 'Dark' : 'Light'}</span></button><button className={`${button} hidden md:block`} onClick={() => { setMapped(false); setRepo(''); setActiveRepoId(null); setActiveRepoName(''); setErrorState(null); setTimeline(false); setPending(false); setMessages([]); setModal(null); setDetail(false); setLoginTrail(false); setScreen('workspace'); }}>New workspace</button>{screen === 'workspace' ? <><button className={`${button} hidden items-center gap-3 border border-white/10 light:border-slate-900/10 text-[var(--atlas-muted)] md:flex`} onClick={() => setCommand(true)}><Icon name="search"/>Search anything…<kbd className="ml-8 rounded border border-white/15 light:border-slate-900/10 px-1.5 font-sans text-xs">⌘ K</kbd></button><button onClick={() => setModal('Share workspace')} className={`${button} hidden items-center gap-2 border border-white/15 light:border-slate-900/10 md:flex`}><Icon name="plus"/>Share</button><span className="flex h-9 w-9 items-center justify-center rounded-full border border-violet-300/30 bg-violet-400/20 text-sm text-violet-100 light:text-violet-800">JD</span></> : <><button className={button} onClick={() => setModal('Documentation')}>Docs</button><button className={button} onClick={() => setModal('Pricing')}>Pricing</button><button className={button} onClick={() => window.open('https://github.com', '_blank', 'noopener,noreferrer')}>GitHub</button><button className={`${button} border border-white/15 light:border-slate-900/10`} onClick={() => setModal('Sign in')}>Sign in</button></>}</div>
    </header>
    {screen === 'landing' && <main className="relative mx-auto max-w-6xl px-6 pb-14 pt-20 text-center">
      <h1 className="mx-auto mt-7 max-w-4xl text-5xl font-semibold leading-[1.1] tracking-[-.05em] md:text-7xl">See your codebase<br/><span className="bg-gradient-to-r from-cyan-200 via-indigo-200 to-violet-300 light:from-cyan-800 light:via-indigo-700 light:to-violet-800 bg-clip-text text-transparent">from above.</span></h1>
      <p className="mt-6 text-lg text-[var(--atlas-muted)]">Map, understand, and change any codebase.<br/>Turn a GitHub repository into a living architecture map you can talk to.</p>
      <form onSubmit={e => { e.preventDefault(); startMappingRepository(); }} className={`${glass} mx-auto mt-9 flex max-w-2xl flex-wrap gap-3 rounded-2xl p-3`}><div className="flex min-w-0 flex-1 items-center gap-3 pl-2"><Icon name="branch"/><input aria-label="GitHub repository URL" required type="url" value={repo} onChange={e => setRepo(e.target.value)} className="min-h-11 w-full min-w-0 bg-transparent text-sm outline-none" placeholder="Paste a GitHub repo URL…"/></div><button className={`${primary} flex items-center gap-3`}>Map it<Icon name="arrow"/></button></form>
      <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-sm text-[var(--atlas-muted)]"><span>Try a repository</span>{['tiangolo/full-stack-fastapi-template', 'pallets/flask', 'fastapi/sqlmodel'].map(r => <button key={r} className={`${button} min-h-11 rounded-full border border-white/10 light:border-slate-900/10`} onClick={() => setRepo(`https://github.com/${r}`)}>{r}</button>)}</div>
      <button className="mt-6 min-h-11 text-sm text-cyan-200 light:text-cyan-800 hover:underline" onClick={loadSampleWorkspace}>Try sample →</button>
      <div className={`${glass} relative mx-auto mt-10 h-80 overflow-hidden rounded-3xl`}><div className="absolute left-1/2 top-[-40px] -translate-x-1/2">{map(true)}</div><div className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-[var(--atlas-bg)] to-transparent"/></div>
      <div className="mt-5 grid gap-4 text-left md:grid-cols-4">{[['map', 'Code-level Map', 'The whole system, down to the file.'], ['chat', 'Chat on Diagram', 'Answers grounded in your code.'], ['activity', 'Impact Analysis', 'Know the ripple before the change.'], ['clock', 'Live Updates', 'A map that moves with your code.']].map(([icon, title, text]) => <div key={title} className={`${glass} rounded-2xl p-5 transition hover:border-violet-300/30`}><Icon name={icon as IconName} className="mb-4 h-6 w-6 text-violet-200 light:text-violet-800"/><h3 className="font-medium">{title}</h3><p className="mt-2 text-sm leading-6 text-[var(--atlas-muted)]">{text}</p></div>)}</div>
    </main>}
    {screen === 'indexing' && <main className="relative flex min-h-[80vh] items-center justify-center p-6">
      {errorState ? (
        <div className={`${contentGlass} w-full max-w-xl rounded-3xl p-10 text-center`}>
          <span className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border border-red-300/30 bg-red-400/10 text-red-300 light:text-red-800"><Icon name="close" className="h-6 w-6"/></span>
          <h1 className="text-2xl font-semibold">{errorState.title}</h1>
          <p className="mt-3 text-sm leading-6 text-[var(--atlas-muted)]">{errorState.message}</p>
          <form onSubmit={e => { e.preventDefault(); startMappingRepository(); }} className="mt-6 flex flex-wrap gap-2">
            <input aria-label="GitHub repository URL" type="url" required value={repo} onChange={e => setRepo(e.target.value)} placeholder="https://github.com/owner/repo" className="min-h-11 min-w-0 flex-1 rounded-xl border border-white/20 light:border-slate-900/10 bg-white/5 px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"/>
            <button type="submit" className={primary}>Retry</button>
          </form>
          <div className="mt-5 flex items-center justify-center gap-3">
            <button className={button} onClick={() => { setErrorState(null); setScreen('landing'); }}>Back</button>
            <button className={`${button} text-cyan-200 light:text-cyan-800`} onClick={loadSampleWorkspace}>Try sample</button>
          </div>
        </div>
      ) : (
        <div className={`${glass} w-full max-w-xl rounded-3xl p-10 text-center`}>
          <div className="relative mx-auto mb-6 flex h-28 w-28 items-center justify-center"><svg className="absolute inset-0 -rotate-90" viewBox="0 0 100 100"><circle cx="50" cy="50" r="45" fill="none" className="stroke-white/10 light:stroke-slate-900/10" strokeWidth="3"/><circle cx="50" cy="50" r="45" fill="none" stroke="#a5b4fc" strokeWidth="3" strokeDasharray={`${progress * 2.83} 283`}/></svg><span className="font-mono text-2xl">{progress}%</span></div>
          <h1 className="text-2xl font-semibold">Mapping {repoName}</h1>
          <p className="mt-3 text-sm text-[var(--atlas-muted)]">Analyzing repository structure and dependencies</p>
          <div className="my-7 space-y-3 text-left">{(['Cloning repository', 'Parsing code', 'Building dependency graph', 'Generating map'] as const).map((s, i) => {
            const done = currentStageIndex > i || indexingStage === 'done';
            return <div key={s} className="flex items-center gap-3 text-sm"><span className={`flex h-7 w-7 items-center justify-center rounded-full ${done ? 'bg-emerald-300/10 text-emerald-300 light:text-emerald-800' : 'bg-white/5 text-[var(--atlas-muted)]'}`}>{done ? <Icon name="check"/> : i + 1}</span>{s}</div>;
          })}</div>
          <div className="rounded-xl bg-black/20 p-4 text-left font-mono text-xs leading-7 text-[var(--atlas-muted)]">&gt; analyzing {repoName}<br/>&gt; found {indexedFilesCount} files · {indexedFunctionsCount} functions<br/>&gt; {indexingMessage || (progress < 75 ? 'resolving imports and dependencies…' : 'laying out your architecture…')}</div>
        </div>
      )}
    </main>}
    {screen === 'workspace' && !mapped && <main className="relative flex min-h-0 flex-1 items-center justify-center overflow-y-auto p-6"><div className={`${contentGlass} w-full max-w-xl rounded-3xl p-7 text-center`}><span className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-400/10 text-violet-200 light:text-violet-800"><Icon name="map" className="h-7 w-7"/></span><h1 className="text-2xl font-semibold tracking-tight">No repository mapped yet</h1><p className="mt-3 text-sm text-[var(--atlas-muted)]">Enter a public GitHub repository URL to build its architecture map.</p><form onSubmit={e => { e.preventDefault(); startMappingRepository(); }} className="mt-6 flex flex-wrap gap-2"><input aria-label="Repository URL" type="url" required value={repo} onChange={e => setRepo(e.target.value)} placeholder="https://github.com/owner/repo" className="min-h-11 min-w-0 flex-1 rounded-xl border border-white/20 light:border-slate-900/10 bg-white/5 px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"/><button className={primary}>Map it</button></form><div className="mt-4 flex flex-wrap justify-center gap-2">{['tiangolo/full-stack-fastapi-template', 'pallets/flask', 'fastapi/sqlmodel'].map(r => <button key={r} className={`${button} border border-white/15 light:border-slate-900/10 font-mono text-xs`} onClick={() => setRepo(`https://github.com/${r}`)}>{r}</button>)}<button className={`${button} border border-cyan-300/25 font-mono text-xs text-cyan-200 light:text-cyan-800`} onClick={loadSampleWorkspace}>Try sample</button></div></div></main>}
    {screen === 'workspace' && mapped && <div className="relative flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] light:border-slate-900/10 px-5 py-3 lg:px-7"><div><div className="flex items-center gap-2 text-sm text-[var(--atlas-muted)]"><Icon name="branch"/><span>Workspace</span><Icon name="chevron" className="h-3 w-3"/><span className="text-[var(--atlas-text)]">{repoName.split('/')[1] || repoName}</span></div></div><div className="flex items-center gap-4"><span className="hidden items-center gap-2 text-xs text-[var(--atlas-muted)] md:flex"><span className="h-1.5 w-1.5 rounded-full bg-emerald-300 shadow-[0_0_8px_#34d39980]"/>Synced just now</span><button className={`${button} flex items-center gap-2 border border-white/10 light:border-slate-900/10`} onClick={() => setTimeline(v => !v)} aria-pressed={timeline}><Icon name="clock"/>History</button><button className={`${primary} flex items-center gap-2`} onClick={() => { setChatOpen(true); document.getElementById('chat-input')?.focus(); }}><Icon name="spark"/>Ask Atlas</button></div></div>
      <div className="flex min-h-0 flex-1">
        {sidebar && <aside className="hidden w-[224px] shrink-0 overflow-y-auto border-r border-white/[0.08] light:border-slate-900/10 bg-white/[0.015] p-4 lg:block">
          <div className={`${glass} rounded-xl p-3`}><div className="flex items-center gap-2 truncate text-sm font-medium"><Icon name="branch"/><span className="truncate">{repoName.replace('/', ' / ')}</span></div><div className="mt-2 flex items-center justify-between"><select aria-label="Repository branch" value={branch} onChange={e => { setBranch(e.target.value); notify(`Switched to ${e.target.value}`); }} className="min-h-11 rounded-lg bg-white/5 light:bg-white/55 px-2 font-mono text-xs text-[var(--atlas-muted)]">{Array.from(new Set([branch, 'main', 'master', 'develop'])).map(b => <option key={b}>{b}</option>)}</select><span className="text-xs text-emerald-300 light:text-emerald-800">● Indexed</span></div></div>
          <p className="mb-2 mt-7 px-2 text-xs tracking-widest text-[var(--atlas-muted)]">PERSPECTIVES</p><div role="tablist" aria-label="Map view" className="space-y-1">{(['System', 'Data Flow', 'Sequence', 'Database'] as const).map((v, i) => <button role="tab" aria-selected={view === v} key={v} onClick={() => { setView(v); setDetail(false); setEdgeDetail(null); }} className={`${button} flex w-full items-center gap-3 ${view === v ? 'border border-violet-300/20 bg-violet-400/10 text-violet-200 light:text-violet-800' : 'text-[var(--atlas-muted)]'}`}><Icon name={(['layers', 'activity', 'branch', 'database'] as IconName[])[i]}/>{v}<span className="ml-auto text-xs">{i + 1}</span></button>)}</div>
          <div className="mb-3 mt-8 flex items-center justify-between px-2"><span className="text-xs tracking-widest text-[var(--atlas-muted)]">REPOSITORY</span><span className="text-xs text-[var(--atlas-muted)]">{totalFiles} files</span></div><div className="flex items-center gap-2 rounded-lg border border-white/10 light:border-slate-900/10 px-2"><Icon name="search"/><input aria-label="Search files" placeholder="Find a file…" value={search} onChange={e => setSearch(e.target.value)} className="min-h-11 w-full min-w-0 bg-transparent text-sm outline-none"/></div>
          <div className="mt-3 space-y-0.5">{fileTree
            .filter(f => (search ? f.path.toLowerCase().includes(search.toLowerCase()) : f.depth <= 2))
            .slice(0, 60)
            .map(f => <button
              key={f.path}
              className={`${button} flex w-full items-center gap-2 text-left text-sm text-[var(--atlas-muted)] ${f.depth === 1 ? 'pl-6' : f.depth >= 2 ? 'pl-9' : ''}`}
              onClick={() => {
                const matchedNode = nodes.find(n => n.path.replace(/^\/+/, '') === f.path || f.path.startsWith(n.path.replace(/^\/+/, '') + '/'));
                if (f.isDir) {
                  if (matchedNode) {
                    setSelected(matchedNode.id);
                    setDetail(true);
                  } else {
                    setSearch(f.name);
                  }
                } else {
                  if (matchedNode) setSelected(matchedNode.id);
                  openFilePreview(f.path);
                }
              }}
            ><Icon name="chevron" className="h-3 w-3"/><Icon name={f.isDir ? 'folder' : 'code'} className="h-4 w-4 text-indigo-200 light:text-indigo-800"/><span className="truncate font-mono text-xs">{f.name}</span></button>)}</div>
        </aside>}
        <main className="relative flex min-h-0 min-w-0 flex-1 flex-col">

          <div className="flex h-[60px] shrink-0 items-center justify-between gap-2 border-b border-white/[0.06] light:border-slate-900/10 px-4"><div className="flex items-center gap-3"><button className={`${button} hidden lg:block`} aria-label="Toggle sidebar" onClick={() => setSidebar(v => !v)}><Icon name="layers"/></button><div className="flex rounded-xl border border-white/10 light:border-slate-900/10 bg-black/10 p-1" role="tablist" aria-label="Workspace mode">{['Explore', 'Impact', 'Changes'].map(m => <button key={m} role="tab" aria-selected={mode === m} onClick={() => { setMode(m); if (m === 'Impact') { setSelected(s => s || nodes[0]?.id || null); setDetail(false); } if (m === 'Changes') { if (pending) setModal('Review change'); else proposeChange(); } }} className={`min-h-11 rounded-lg px-3 text-xs transition focus-visible:ring-2 focus-visible:ring-cyan-300 ${mode === m ? 'bg-white/10 text-white light:text-slate-950 shadow-sm' : 'text-[var(--atlas-muted)] hover:bg-white/5 light:hover:bg-slate-900/10'}`}>{m}</button>)}</div></div><div className="flex items-center gap-2 text-xs text-[var(--atlas-muted)]"><select aria-label="Map perspective" value={view} onChange={e => { setView(e.target.value); setDetail(false); setEdgeDetail(null); }} className={`${glass} min-h-11 max-w-28 rounded-xl px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 ${sidebar ? 'lg:hidden' : ''}`}>
            {['System', 'Data Flow', 'Sequence', 'Database'].map(v => <option key={v} className="bg-[var(--atlas-bg)]">{v}</option>)}
          </select><span className="hidden xl:inline">{nodes.length} components</span><button className={button} aria-label="Toggle chat" onClick={() => setChatOpen(v => !v)}><Icon name="chat"/></button></div></div>
          <div className="absolute left-6 top-[94px] z-10"><p className="text-sm font-medium">{view === 'System' ? 'System architecture' : `${view} view`}</p><p className="mt-1 text-xs text-[var(--atlas-muted)]">{repoName} <span className="mx-1">·</span> {branch}</p></div>
          <div ref={canvasRef} className="min-h-0 flex-1 overflow-hidden touch-none cursor-grab active:cursor-grabbing" onPointerDown={e => { if (view === 'Sequence' || view === 'Database') return; drag.current = { x: e.clientX - pan.x, y: e.clientY - pan.y }; e.currentTarget.setPointerCapture(e.pointerId); }} onPointerMove={e => { if (drag.current) setPan({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y }); }} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}>{view === 'Sequence' ? <SequenceDiagram nodes={nodes} edges={edges}/> : view === 'Database' ? <DatabaseDiagram dbTables={dbTables}/> : map()}</div>
          {impact && <div className={`${glass} absolute left-5 top-36 z-10 max-h-[60%] overflow-y-auto max-w-[300px] rounded-2xl p-4`}><div className="flex items-center gap-2 text-sm font-medium text-amber-200 light:text-amber-800"><Icon name="activity"/>Impact analysis</div><p className="mt-3 text-sm leading-6">Changing {active?.name || nodes[0]?.name} affects <b>{affected.reduce((sum, n) => sum + topFiles(n.id).length, 0)} key files</b> across <b>{affected.length} components</b>.</p><p className="mt-2 text-xs text-[var(--atlas-muted)]">Red: direct · Amber: second level · Green: safe</p><div className="mt-3 space-y-2 font-mono text-xs text-[var(--atlas-muted)]">{affected.map(n => <p key={n.id} style={{ color: riskColor(n.id) }}>● {n.path}/{topFiles(n.id)[0]}</p>)}</div><button className={`${button} mt-2 text-violet-200 light:text-violet-800`} onClick={() => setMode('Explore')}>Exit impact view</button></div>}
          <div className="absolute bottom-6 left-5 flex items-center gap-3"><div className={`${glass} flex items-center rounded-xl p-1`}><button className={button} aria-label="Zoom out" onClick={() => setZoom(z => Math.max(.4, z - .1))}><Icon name="minus"/></button><span className="w-12 text-center font-mono text-xs text-[var(--atlas-muted)]">{Math.round(zoom * 100)}%</span><button className={button} aria-label="Zoom in" onClick={() => setZoom(z => Math.min(1.5, z + .1))}><Icon name="plus"/></button><span className="h-5 border-l border-white/10 light:border-slate-900/10"/><button className={button} aria-label="Fit view" onClick={() => { const el = canvasRef.current; if (el) setZoom(Math.min(.9, (el.clientWidth - 24) / 790, (el.clientHeight - 90) / 750)); setPan({ x: 0, y: 0 }); }}><Icon name="fit"/></button></div><div className="hidden gap-3 text-xs text-[var(--atlas-muted)] xl:flex"><span><span className="text-indigo-200 light:text-indigo-800">●</span> Application</span><span><span className="text-cyan-200 light:text-cyan-800">●</span> Infrastructure</span></div></div>
          {['System', 'Data Flow'].includes(view) && <div className={`${glass} absolute bottom-6 right-5 hidden h-24 w-32 rounded-xl p-3 md:block`} aria-label="Architecture minimap"><svg viewBox="0 0 100 65" className="h-full w-full">
            {connections.map(([a, b], i) => positioned[a] && positioned[b] && <path key={i} d={`M${positioned[a].x / 8 + 12} ${positioned[a].y / 12 + 4}L${positioned[b].x / 8 + 12} ${positioned[b].y / 12 + 4}`} stroke="#a5b4fc55" fill="none"/>)}
            {positioned.map(n => <rect key={n.id} x={n.x / 8} y={n.y / 12} width="24" height="9" rx="2" fill={n.color} fillOpacity=".6"/>)}
          </svg></div>}
          {pending && <div className={`${contentGlass} absolute bottom-24 left-1/2 z-20 flex max-w-[95%] -translate-x-1/2 flex-wrap items-center justify-center gap-2 rounded-2xl px-3 py-2 text-sm`}><span className="flex items-center gap-2 whitespace-nowrap"><span className="h-2 w-2 rounded-full bg-cyan-300"/>Pending change · 2 files</span><button className={`${button} text-cyan-200 light:text-cyan-800`} onClick={() => setModal('Review change')}>Review</button><button className={button} onClick={discardChange}>Discard</button></div>}
          {loginTrail && !impact && view === 'System' && <button className={`${glass} absolute left-5 top-36 z-10 min-h-11 max-w-[90%] rounded-xl px-3 text-left text-xs text-cyan-200 light:text-cyan-800`} onClick={() => setLoginTrail(false)} aria-label="Clear highlighted login flow">Login flow · Frontend → API → Auth → Redis / PostgreSQL <span className="ml-2 text-[var(--atlas-body)]">×</span></button>}
          {detail && active && <div className={`${contentGlass} absolute inset-x-3 top-[70px] bottom-24 z-20 mx-auto max-w-md overflow-y-auto rounded-2xl p-5 shadow-2xl md:inset-x-auto md:right-4 md:w-[330px]`}><div className="flex items-center justify-between"><span className="text-xs tracking-widest text-violet-200 light:text-violet-800">COMPONENT DETAILS</span><button className={button} aria-label="Close details" onClick={() => setDetail(false)}><Icon name="close"/></button></div><h2 className="text-xl font-medium">{active.name}</h2><p className="mt-2 font-mono text-xs text-[var(--atlas-muted)]">{active.path}</p><p className="mt-4 text-sm leading-6 text-[var(--atlas-muted)]">{active.description || `Handles ${active.name.toLowerCase()} operations and service communication for ${repoName.split('/')[1] || repoName}.`}</p><p className="mb-2 mt-5 text-sm font-medium">Key files & functions</p>{(active.keyFiles?.length ? active.keyFiles : topFiles(active.id).map((f, i) => ({ name: f, path: `${active.path.replace(/^\/+/, '')}/${f}`, functions: [8, 12, 3][i] || 4 }))).map(kf => <button key={kf.path} className={`${button} flex w-full items-center gap-2 text-left font-mono text-xs text-[var(--atlas-muted)]`} onClick={() => openFilePreview(kf.path)}><Icon name="code"/><span className="truncate">{kf.name}</span><span className="ml-auto shrink-0">{kf.functions} fn</span></button>)}<p className="mt-4 text-sm text-[var(--atlas-muted)]">Dependencies: {connections.filter(([a, b]) => nodes[a]?.id === active.id || nodes[b]?.id === active.id).length} connected components</p><div className="mt-4 flex flex-wrap gap-1"><button className={`${button} bg-violet-400/15 text-violet-200 light:text-violet-800`} onClick={() => { ask(`Explain ${active.name}`); setDetail(false); }}>Explain</button><button className={button} onClick={() => { setMode('Impact'); setDetail(false); }}>Show impact</button><button className={button} onClick={() => { setInput(`Tell me about ${active.name}`); setDetail(false); setChatOpen(true); }}>Ask about this</button></div></div>}
        </main>
        {chatOpen && <aside className="flex w-[310px] shrink-0 flex-col min-h-0 border-l border-white/[0.09] light:border-slate-900/10 bg-white/[0.025] max-md:absolute max-md:inset-y-0 max-md:right-0 max-md:z-30 max-md:w-[min(370px,100%)] max-md:backdrop-blur-2xl xl:w-[330px]">
          <div className="flex h-[60px] shrink-0 items-center gap-3 border-b border-white/[0.07] light:border-slate-900/10 px-5"><span className="flex h-8 w-8 items-center justify-center rounded-xl border border-violet-300/25 bg-violet-400/10 text-violet-200 light:text-violet-800"><Icon name="spark"/></span><h2 className="font-medium">Ask Atlas</h2><span className="rounded-full border border-white/10 light:border-slate-900/10 px-2 py-1 text-xs text-[var(--atlas-muted)]">Code-aware</span><button className={`${button} ml-auto`} aria-label="Close chat" onClick={() => setChatOpen(false)}><Icon name="close"/></button></div>
          <div className="flex min-h-0 flex-1 flex-col"><div className="min-h-0 flex-1 overflow-y-auto p-5">
            <div className="mb-5 flex items-center gap-2 text-xs text-[var(--atlas-muted)]"><span className="h-1.5 w-1.5 rounded-full bg-emerald-300"/><span className="truncate">Connected to {repoName}</span> <span className="ml-auto">{branch}</span></div>
            <div className={`${glass} rounded-2xl p-4`}><span className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-300/15 to-violet-400/15 text-violet-200 light:text-violet-800"><Icon name="spark" className="h-6 w-6"/></span><h3 className="text-lg font-medium tracking-tight">Ask your codebase.</h3><p className="mt-3 text-sm leading-6 text-[var(--atlas-muted)]">I’ve mapped <span className="text-[var(--atlas-text)]">{repoName.split('/')[1] || repoName}</span> — {nodes.length} components, {totalFiles} files, and all the connections in between.</p><p className="mt-3 text-sm leading-6 text-[var(--atlas-muted)]">Answers grounded in your code.</p></div>
            <p className="mb-3 mt-6 text-xs tracking-widest text-[var(--atlas-muted)]">A GOOD PLACE TO START</p><div className="space-y-2">{['Explain the authentication flow', `What depends on ${nodes[nodes.length - 1]?.name || 'the database'}?`, 'Add rate limiting to the API'].map((p, i) => <button key={p} className={`${button} flex w-full items-center gap-3 border border-white/10 light:border-slate-900/10 bg-white/[0.02] py-3 text-left text-sm text-[var(--atlas-body)] hover:border-violet-300/30`} onClick={() => ask(p)}><Icon name={(['branch', 'layers', 'code'] as IconName[])[i]} className="h-4 w-4 text-violet-200 light:text-violet-800"/><span className="flex-1">{p}</span><Icon name="arrow" className="h-3 w-3 text-[var(--atlas-muted)]"/></button>)}</div>
            {messages.map((m, i) => <div key={i} className={`mt-5 rounded-2xl p-3 text-sm leading-6 ${m.role === 'user' ? 'border border-violet-300/15 bg-violet-400/10' : 'bg-white/[0.025]'}`}><p className="mb-2 text-xs font-medium text-violet-200 light:text-violet-800">{m.role === 'user' ? 'YOU' : '✧ ATLAS'}</p>{m.text}{m.role === 'atlas' && <button onClick={() => citeNode(m.nodeId)} className="mt-3 block min-h-11 max-w-full break-all rounded-lg bg-violet-400/10 px-2 text-left font-mono text-xs text-violet-200 light:text-violet-800">{m.citation}</button>}</div>)}
            {thinking && <div className="mt-4 motion-safe:animate-pulse text-sm text-violet-200 light:text-violet-800">Tracing the connections…</div>}
          </div><div className="shrink-0 border-t border-white/[0.06] light:border-slate-900/10 p-4"><form onSubmit={e => { e.preventDefault(); ask(input); }} className={`${glass} rounded-2xl p-3`}><textarea id="chat-input" aria-label="Ask a question about the codebase" value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(input); } }} placeholder="Ask about your codebase…" rows={2} className="w-full resize-none bg-transparent text-sm leading-6 outline-none placeholder:text-[var(--atlas-muted)]"/><div className="flex items-center justify-between"><span className="flex items-center gap-1.5 text-xs text-[var(--atlas-muted)]"><Icon name="code" className="h-3 w-3"/>Repository context</span><button className="flex min-h-11 min-w-11 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-200 to-violet-400 text-slate-950 transition active:scale-95" aria-label="Send message"><Icon name="arrow"/></button></div></form><p className="mt-3 text-center text-xs text-[var(--atlas-muted)]">AI responses grounded in repository AST. Always review changes.</p></div></div>
        </aside>}
      </div>
    {timeline && <section className={`${contentGlass} relative z-10 max-h-[30vh] shrink-0 overflow-y-auto border-x-0 px-5 py-3`}><div className="mb-2 flex items-center justify-between"><h2 className="flex items-center gap-2 font-medium"><Icon name="clock"/>Architecture over time</h2><button className={button} aria-label="Close history" onClick={() => { setTimeline(false); setCommit(0); }}><Icon name="close"/></button></div><div className="grid grid-cols-4 min-w-[720px] gap-3">{['Optimize product caching', 'Add order queue worker', 'Integrate Stripe payments', 'Extract auth service'].map((c, i) => <button aria-pressed={commit === i} key={c} className={`${button} border p-3 text-left ${commit === i ? 'border-violet-300/50 bg-violet-300/10' : 'border-white/10 light:border-slate-900/10'}`} onClick={() => { setCommit(i); setDetail(false); }}><p className="mb-2 font-mono text-xs text-violet-200 light:text-violet-800">{['a82f1c9', 'b71e2d4', 'c23a8f1', 'e19d3b2'][i]} · {i === 0 ? 'Latest' : `${i + 1} days ago`}</p><p className="text-sm">{c}</p><p className="mt-2 text-xs text-[var(--atlas-muted)]">{i === 0 ? 'Current map · no diff' : Object.values(historyDiffs[i]).map((status, j) => <span key={j} className={status === 'added' ? 'mr-2 text-emerald-300 light:text-emerald-800' : status === 'removed' ? 'mr-2 text-red-300 light:text-red-800' : 'mr-2 text-amber-200 light:text-amber-800'}>{status}</span>)}</p></button>)}</div></section>}
      <footer className="flex min-h-9 shrink-0 flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] light:border-slate-900/10 px-5 py-2 text-xs text-[var(--atlas-muted)]"><span className="flex items-center gap-2"><span className="h-1.5 w-1.5 rounded-full bg-emerald-300"/>All systems mapped<span className="mx-2 text-slate-500">/</span>{techStack.join(' · ')}</span><span className="hidden md:block">Drag to pan <span className="mx-2">·</span> Click to explore <span className="mx-2">·</span> ⌘ K to find anything</span></footer>
    </div>}
    {command && <CommandPalette onClose={() => setCommand(false)} items={[
      ...(mapped ? nodes : []).map(n => ({ title: n.name, sub: n.path, group: 'Components', run: () => { setScreen('workspace'); setView('System'); setSelected(n.id); setDetail(true); } })),
      ...(mapped ? nodes : []).flatMap(n => topFiles(n.id).map(file => ({ title: file, sub: n.path, group: 'Files', run: () => { setScreen('workspace'); setSelected(n.id); openFilePreview(`${n.path}/${file}`); } }))),
      ...['New workspace', 'Switch view', 'Run impact', 'Open settings', 'Go to landing'].map(title => ({ title, sub: 'Action', group: 'Actions', run: () => {
        if (title === 'New workspace') { setMapped(false); setRepo(''); setActiveRepoId(null); setActiveRepoName(''); setTimeline(false); setPending(false); setMessages([]); setDetail(false); setLoginTrail(false); setScreen('workspace'); }
        else if (title === 'Switch view') { setScreen('workspace'); setView(view === 'System' ? 'Data Flow' : 'System'); }
        else if (title === 'Run impact') { setScreen('workspace'); setMode('Impact'); setSelected(s => s || nodes[0]?.id || null); setDetail(false); }
        else if (title === 'Go to landing') setScreen('landing');
        else setModal('Settings');
      } })),
    ]}/>}
    {modal && <Modal title={modal} onClose={() => { setModal(null); setFileContentModal(null); }}>
      {modal === 'Review change' ? <><div className="mb-5 flex flex-wrap items-center gap-2"><span className="rounded-full border border-cyan-300/20 bg-cyan-300/10 px-3 py-1 text-xs text-cyan-200 light:text-cyan-800">PROPOSED CHANGE</span><span className="text-xs text-[var(--atlas-muted)]">2 files · API Gateway · Low risk</span></div><h3 className="text-xl font-medium">Add rate limiting to API Gateway</h3><div className="my-5 space-y-3">{['Configure a Redis-backed request counter', 'Apply a 100 requests / minute policy', 'Return 429 with Retry-After when exceeded'].map((s, i) => <p key={s} className="flex gap-3 text-sm text-[var(--atlas-muted)]"><span className="text-violet-200 light:text-violet-800">0{i + 1}</span>{s}</p>)}</div><div className="overflow-x-auto rounded-xl border border-white/10 light:border-slate-900/10"><div className="border-b border-white/10 light:border-slate-900/10 bg-white/5 px-4 py-3 font-mono text-xs">services/api/middleware.ts</div><div className="grid min-w-[560px] grid-cols-2 font-mono text-xs leading-7"><div className="border-r border-white/10 light:border-slate-900/10 p-4"><p className="text-[var(--atlas-muted)]">// before</p><p>export const middleware =</p><p className="bg-red-400/10 text-red-200 light:text-red-800">- withAuth(handler);</p></div><div className="p-4"><p className="text-[var(--atlas-muted)]">// after</p><p>export const middleware =</p><p className="bg-emerald-300/10 text-emerald-200 light:text-emerald-800">+ withRateLimit(withAuth(handler),</p><p className="bg-emerald-300/10 text-emerald-200 light:text-emerald-800">+ {'{ limit: 100, window: "1m" }'});</p></div></div></div><div className="my-5 flex flex-wrap items-center gap-3 text-xs text-[var(--atlas-muted)]"><span className="rounded-lg border border-cyan-300/30 px-3 py-2 text-cyan-200 light:text-cyan-800">API Gateway</span>→<span className="rounded-lg border border-red-300/30 px-3 py-2 text-red-200 light:text-red-800">Redis Cache</span><span className="ml-auto">Staged diff</span></div><div className="flex flex-wrap justify-end gap-2"><button className={button} onClick={() => { discardChange(); }}>Reject</button><button className={`${button} border border-white/10 light:border-slate-900/10`} onClick={() => setModal('Edit change request')}>Edit</button><button className={primary} onClick={() => { setPending(false); setModal(null); notify('Change approved and branch diff prepared'); setMode('Explore'); }}>Approve & Create PR</button></div></> :
      modal === 'Edit change request' ? <form onSubmit={e => { e.preventDefault(); setModal('Review change'); }}><textarea aria-label="Change instructions" defaultValue="Add rate limiting to API Gateway: 100 requests per minute, backed by Redis." className="min-h-32 w-full rounded-xl border border-white/15 light:border-slate-900/10 bg-white/5 p-4 text-sm outline-none focus:border-violet-300"/><button className={`${primary} mt-4`}>Update plan</button></form> :
      modal === 'Share workspace' ? <><p className="mb-4 text-sm leading-6 text-[var(--atlas-muted)]">Share this workspace link with your team to collaborate on the architecture map.</p><button className={primary} onClick={() => { navigator.clipboard?.writeText(window.location.href).then(() => notify('Workspace link copied')).catch(() => notify('Copy the URL from your browser to share')); }}>Copy workspace link</button></> :
      modal === 'Settings' ? <div className="space-y-4 text-sm"><p className="text-[var(--atlas-muted)]">Workspace preferences · this session only</p><label className="flex items-center justify-between">Show contextual assistant<input type="checkbox" checked={chatOpen} onChange={e => setChatOpen(e.target.checked)} className="h-5 w-5 accent-violet-400"/></label><label className="flex items-center justify-between">Show repository sidebar<input type="checkbox" checked={sidebar} onChange={e => setSidebar(e.target.checked)} className="h-5 w-5 accent-violet-400"/></label></div> :
      modal.startsWith('/') ? <><p className="mb-4 text-sm text-[var(--atlas-muted)]">{fileContentModal?.language || 'Source'} · {fileContentModal?.path || modal}</p><pre className="max-h-[50vh] overflow-auto rounded-xl bg-black/25 p-5 font-mono text-xs leading-6 text-violet-200 light:text-violet-800">{fileContentModal?.loading ? 'Loading file content…' : (fileContentModal?.content || '')}</pre></> :
      <div className="space-y-5 text-sm leading-7 text-[var(--atlas-muted)]">{modal === 'Documentation' ? <><p>RepoAtlas turns repositories into explorable architecture maps.</p><p>1. Choose a perspective from the sidebar.<br/>2. Click a component for files and dependencies.<br/>3. Ask Atlas a question or stage a change.<br/>4. Use Impact mode to explore the ripple effects.</p><button className={primary} onClick={() => { setModal(null); setScreen('workspace'); }}>Explore workspace</button></> : modal === 'Pricing' ? <><p className="text-3xl font-semibold text-white light:text-slate-950">Free for public repositories.</p><p>Map public GitHub repositories with Tree-sitter AST analysis, auto-layout dependency graphs, and impact analysis.</p><button className={primary} onClick={() => { setModal(null); setScreen('workspace'); }}>Open workspace</button></> : <><p>Connect a GitHub token in your environment configuration to index private repositories.</p><button className={primary} onClick={() => { setModal(null); setScreen('workspace'); }}>Continue to workspace</button></>}</div>}
    </Modal>}
    {toast && <div role="status" className={`${contentGlass} fixed bottom-6 left-1/2 z-[70] flex w-max max-w-[92vw] -translate-x-1/2 items-center gap-3 rounded-2xl px-5 py-4 text-sm shadow-2xl`}><Icon name="check" className="h-5 w-5 text-emerald-300 light:text-emerald-800"/><span>{toast}</span></div>}
  </div>;
}
