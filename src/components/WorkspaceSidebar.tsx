import { FileTreeEntry } from '../api/client';
import { GraphNode } from '../data/sample';
import { button, glass } from '../styles/tokens';
import { Icon, IconName } from './Icon';

interface WorkspaceSidebarProps {
  repoName: string;
  branch: string;
  setBranch: (b: string) => void;
  notify: (msg: string) => void;
  view: string;
  setView: (v: string) => void;
  setDetail: (d: boolean) => void;
  setEdgeDetail: (e: number | null) => void;
  totalFiles: number;
  search: string;
  setSearch: (s: string) => void;
  fileTree: FileTreeEntry[];
  nodes: GraphNode[];
  setSelected: (id: string | null) => void;
  openFilePreview: (path: string) => void;
}

export function WorkspaceSidebar({
  repoName,
  branch,
  setBranch,
  notify,
  view,
  setView,
  setDetail,
  setEdgeDetail,
  totalFiles,
  search,
  setSearch,
  fileTree,
  nodes,
  setSelected,
  openFilePreview,
}: WorkspaceSidebarProps) {
  return <aside className="hidden w-[224px] shrink-0 overflow-y-auto border-r border-white/[0.08] light:border-slate-900/10 bg-white/[0.015] p-4 lg:block">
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
          const matchedNode = nodes.find(n => n.path && (n.path.replace(/^\/+/, '') === f.path || f.path.startsWith(n.path.replace(/^\/+/, '') + '/')));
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
  </aside>;
}
