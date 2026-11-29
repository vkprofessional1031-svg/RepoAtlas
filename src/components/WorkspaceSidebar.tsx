import { FileTreeEntry } from '../api/client';
import { GraphNode } from '../data/sample';
import { button } from '../styles/tokens';
import { Icon } from './Icon';

interface WorkspaceSidebarProps {
  totalFiles: number;
  search: string;
  setSearch: (s: string) => void;
  fileTree: FileTreeEntry[];
  nodes: GraphNode[];
  setSelected: (id: string | null) => void;
  setDetail: (d: boolean) => void;
  openFilePreview: (path: string) => void;
}

/** Optional file browser (hidden by default to keep the workspace calm). */
export function WorkspaceSidebar({ totalFiles, search, setSearch, fileTree, nodes, setSelected, setDetail, openFilePreview }: WorkspaceSidebarProps) {
  return (
    <aside className="w-[240px] shrink-0 overflow-y-auto border-r border-white/[0.08] light:border-slate-900/10 bg-white/[0.015] p-4">
      <div className="mb-3 flex items-center justify-between px-1">
        <span className="text-xs tracking-widest text-[var(--atlas-muted)]">FILES</span>
        <span className="text-xs text-[var(--atlas-muted)]">{totalFiles}</span>
      </div>
      <div className="flex items-center gap-2 rounded-lg border border-white/10 light:border-slate-900/10 px-2">
        <Icon name="search" />
        <input aria-label="Search files" placeholder="Find a file…" value={search} onChange={e => setSearch(e.target.value)} className="min-h-10 w-full min-w-0 bg-transparent text-sm outline-none" />
      </div>
      <div className="mt-3 space-y-0.5">
        {fileTree
          .filter(f => (search ? f.path.toLowerCase().includes(search.toLowerCase()) : f.depth <= 2))
          .slice(0, 80)
          .map(f => (
            <button
              key={f.path}
              className={`${button} flex min-h-9 w-full items-center gap-2 text-left text-sm text-[var(--atlas-muted)] ${f.depth === 1 ? 'pl-6' : f.depth >= 2 ? 'pl-9' : ''}`}
              onClick={() => {
                const owner = nodes.find(n => n.path && (n.path.replace(/^\/+/, '') === f.path || f.path.startsWith(n.path.replace(/^\/+/, '') + '/')));
                if (f.isDir) {
                  if (owner) {
                    setSelected(owner.id);
                    setDetail(true);
                  } else setSearch(f.name);
                } else {
                  if (owner) setSelected(owner.id);
                  openFilePreview(f.path);
                }
              }}
            >
              <Icon name={f.isDir ? 'folder' : 'code'} className="h-4 w-4 text-indigo-200 light:text-indigo-800" />
              <span className="truncate font-mono text-xs">{f.name}</span>
            </button>
          ))}
      </div>
    </aside>
  );
}
