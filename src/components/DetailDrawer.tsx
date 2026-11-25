import { GraphNode } from '../data/sample';
import { nodeSubtext } from '../lib/layout';
import { button, contentGlass } from '../styles/tokens';
import { Icon } from './Icon';

interface DetailDrawerProps {
  active: GraphNode;
  repoName: string;
  nodes: GraphNode[];
  connections: [number, number][];
  topFiles: (id: string) => string[];
  openFilePreview: (path: string) => void;
  setDetail: (v: boolean) => void;
  ask: (text: string) => void;
  setMode: (m: string) => void;
  setInput: (val: string) => void;
  setChatOpen: (open: boolean) => void;
}

export function DetailDrawer({
  active,
  repoName,
  nodes,
  connections,
  topFiles,
  openFilePreview,
  setDetail,
  ask,
  setMode,
  setInput,
  setChatOpen,
}: DetailDrawerProps) {
  const connectedCount = connections.filter(([a, b]) => nodes[a]?.id === active.id || nodes[b]?.id === active.id).length;

  return (
    <div className={`${contentGlass} absolute inset-x-3 top-[70px] bottom-24 z-20 mx-auto max-w-md overflow-y-auto rounded-2xl p-5 shadow-2xl md:inset-x-auto md:right-4 md:w-[330px]`}>
      <div className="flex items-center justify-between">
        <span className="text-xs tracking-widest text-violet-200 light:text-violet-800">COMPONENT DETAILS</span>
        <button className={button} aria-label="Close details" onClick={() => setDetail(false)}>
          <Icon name="close" />
        </button>
      </div>
      <h2 className="text-xl font-medium">{active.name}</h2>
      <p className="mt-2 font-mono text-xs text-[var(--atlas-muted)]">{nodeSubtext(active)}</p>
      <p className="mt-4 text-sm leading-6 text-[var(--atlas-muted)]">
        {active.description || `Handles ${active.name.toLowerCase()} operations and service communication for ${repoName.split('/')[1] || repoName}.`}
      </p>
      {active.inferred ? (
        <>
          <p className="mb-2 mt-5 text-sm font-medium">Evidence files ({active.evidence?.length || 0})</p>
          {(active.evidence || []).map(evPath => (
            <button key={evPath} className={`${button} flex w-full items-center gap-2 text-left font-mono text-xs text-[var(--atlas-muted)]`} onClick={() => openFilePreview(evPath)}>
              <Icon name="code" />
              <span className="truncate">{evPath}</span>
            </button>
          ))}
        </>
      ) : active.grouped ? (
        <>
          <p className="mb-2 mt-5 text-sm font-medium">Grouped member files ({active.memberFiles?.length || active.files})</p>
          {(active.keyFiles?.length
            ? active.keyFiles
            : (active.memberFiles || []).map(p => ({ name: p.split('/').pop() || p, path: p, functions: 0 }))
          ).map(kf => (
            <button key={kf.path} className={`${button} flex w-full items-center gap-2 text-left font-mono text-xs text-[var(--atlas-muted)]`} onClick={() => openFilePreview(kf.path)}>
              <Icon name="code" />
              <span className="truncate">{kf.path}</span>
              {kf.functions > 0 && <span className="ml-auto shrink-0">{kf.functions} fn</span>}
            </button>
          ))}
        </>
      ) : (
        <>
          <p className="mb-2 mt-5 text-sm font-medium">Key files & functions</p>
          {(active.keyFiles?.length
            ? active.keyFiles
            : topFiles(active.id).map((f, i) => ({
                name: f,
                path: `${(active.path || '').replace(/^\/+/, '')}/${f}`,
                functions: [8, 12, 3][i] || 4,
              }))
          ).map(kf => (
            <button key={kf.path} className={`${button} flex w-full items-center gap-2 text-left font-mono text-xs text-[var(--atlas-muted)]`} onClick={() => openFilePreview(kf.path)}>
              <Icon name="code" />
              <span className="truncate">{kf.name}</span>
              <span className="ml-auto shrink-0">{kf.functions} fn</span>
            </button>
          ))}
        </>
      )}
      <p className="mt-4 text-sm text-[var(--atlas-muted)]">Dependencies: {connectedCount} connected components</p>
      <div className="mt-4 flex flex-wrap gap-1">
        <button
          className={`${button} bg-violet-400/15 text-violet-200 light:text-violet-800`}
          onClick={() => {
            ask(`Explain ${active.name}`);
            setDetail(false);
          }}
        >
          Explain
        </button>
        <button
          className={button}
          onClick={() => {
            setMode('Impact');
            setDetail(false);
          }}
        >
          Show impact
        </button>
        <button
          className={button}
          onClick={() => {
            setInput(`Tell me about ${active.name}`);
            setDetail(false);
            setChatOpen(true);
          }}
        >
          Ask about this
        </button>
      </div>
    </div>
  );
}
