import { useEffect, useRef, useState } from 'react';
import {
  apiClient,
  ApiClientError,
  DbTableItem,
  FileTreeEntry,
  IndexingStage,
} from './api/client';
import { ChatPanel } from './components/ChatPanel';
import { CommandPalette } from './components/CommandPalette';
import { DatabaseDiagram, SequenceDiagram } from './components/Diagrams';
import { GraphCanvas } from './components/GraphCanvas';
import { Icon, IconName } from './components/Icon';
import { Modal } from './components/Modal';
import { WorkspaceSidebar } from './components/WorkspaceSidebar';
import {
  GraphEdge,
  GraphNode,
  historyDiffs,
  Message,
  SAMPLE_CONNECTIONS,
  SAMPLE_FILES,
  SAMPLE_NODES,
  SAMPLE_PAYLOADS,
} from './data/sample';
import { computeElkLayout, nodeSubtext, repositoryName } from './lib/layout';
import { button, contentGlass, glass, primary, themeVars } from './styles/tokens';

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
      sourceFile: `${SAMPLE_NODES[a].path || '/infra'}/index.ts`,
      targetFile: `${SAMPLE_NODES[b].path || '/infra'}/handlers.ts`,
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
  const totalFiles = indexedFilesCount || nodes.reduce((sum, n) => sum + (n.inferred ? 0 : n.files), 0);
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
        sourceFile: `${SAMPLE_NODES[a].path || '/infra'}/index.ts`,
        targetFile: `${SAMPLE_NODES[b].path || '/infra'}/handlers.ts`,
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
            inferred: Boolean(n.inferred),
            evidence: n.evidence || [],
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
              sourceFile: e.sourceFile || `${laidOutNodes[nodeIndexById[e.source]].path || ''}/index`,
              targetFile: e.targetFile || `${laidOutNodes[nodeIndexById[e.target]].path || ''}/index`,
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
      setMessages(v => [...v, { role: 'atlas', text: `Proposed a Redis-backed rate limiter for ${apiNode?.name || 'API Gateway'}. Review the two-file change before approving.`, citation: `${(apiNode?.path || '/api').slice(1)}/${topFiles(apiNode?.id || 'api')[0]}:12`, nodeId: apiNode?.id || 'api' }]);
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
      const citePath = subject.inferred ? (subject.evidence?.[0] || topF) : `${(subject.path || '').slice(1)}/${topF}`;
      setMessages(v => [...v, {
        role: 'atlas',
        text: subject.description || `${subject.name} handles requests in ${nodeSubtext(subject)} across ${subject.files} files. Select its citation to inspect the component and its connections.`,
        citation: `${citePath}:12`,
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
  const canvasWidth = canvasRef.current?.clientWidth || 800;
  const canvasHeight = canvasRef.current?.clientHeight || 600;

  const stageOrder: IndexingStage[] = ['cloning', 'parsing', 'graphing', 'embedding', 'skipped', 'done'];
  const currentStageIndex = stageOrder.indexOf(indexingStage);

  const renderMap = (preview = false) => (
    <GraphCanvas
      preview={preview}
      positioned={positioned}
      nodes={nodes}
      edges={edges}
      connections={connections}
      payloads={payloads}
      pan={pan}
      zoom={zoom}
      light={light}
      view={view}
      impact={impact}
      distances={distances}
      riskColor={riskColor}
      loginTrail={loginTrail}
      loginStep={loginStep}
      hoverNode={hoverNode}
      setHoverNode={setHoverNode}
      hoverEdge={hoverEdge}
      setHoverEdge={setHoverEdge}
      edgeDetail={edgeDetail}
      setEdgeDetail={setEdgeDetail}
      selected={selected}
      setSelected={setSelected}
      setDetail={setDetail}
      setPositions={setPositions}
      commit={commit}
      pending={pending}
      pulse={pulse}
      topFiles={topFiles}
      canvasWidth={canvasWidth}
      canvasHeight={canvasHeight}
    />
  );

  return <div data-theme={light ? 'light' : 'dark'} style={themeVars(light)} className={`relative overflow-x-hidden bg-[var(--atlas-bg)] font-sans text-[var(--atlas-text)] selection:bg-violet-500/40 ${screen === 'workspace' ? 'flex h-dvh flex-col overflow-hidden' : 'min-h-dvh'}`}>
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
      <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-sm text-[var(--atlas-muted)]"><span>Try a repository</span>{['tiangolo/full-stack-fastapi-template', 'shadcn-ui/taxonomy', 'encode/starlette', 't3-oss/create-t3-turbo'].map(r => <button key={r} className={`${button} min-h-11 rounded-full border border-white/10 light:border-slate-900/10`} onClick={() => setRepo(`https://github.com/${r}`)}>{r}</button>)}</div>
      <button className="mt-6 min-h-11 text-sm text-cyan-200 light:text-cyan-800 hover:underline" onClick={loadSampleWorkspace}>Try sample →</button>
      <div className={`${glass} relative mx-auto mt-10 h-80 overflow-hidden rounded-3xl`}><div className="absolute left-1/2 top-[-40px] -translate-x-1/2">{renderMap(true)}</div><div className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-[var(--atlas-bg)] to-transparent"/></div>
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
            const done = currentStageIndex > i || indexingStage === 'done' || (i === 3 && indexingStage === 'skipped');
            return <div key={s} className="flex items-center gap-3 text-sm"><span className={`flex h-7 w-7 items-center justify-center rounded-full ${done ? 'bg-emerald-300/10 text-emerald-300 light:text-emerald-800' : 'bg-white/5 text-[var(--atlas-muted)]'}`}>{done ? <Icon name="check"/> : i + 1}</span>{s}</div>;
          })}</div>
          <div className="rounded-xl bg-black/20 p-4 text-left font-mono text-xs leading-7 text-[var(--atlas-muted)]">&gt; analyzing {repoName}<br/>&gt; found {indexedFilesCount} files · {indexedFunctionsCount} functions<br/>&gt; {indexingMessage || (progress < 75 ? 'resolving imports and dependencies…' : 'laying out your architecture…')}</div>
        </div>
      )}
    </main>}
    {screen === 'workspace' && !mapped && <main className="relative flex min-h-0 flex-1 items-center justify-center overflow-y-auto p-6"><div className={`${contentGlass} w-full max-w-xl rounded-3xl p-7 text-center`}><span className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-400/10 text-violet-200 light:text-violet-800"><Icon name="map" className="h-7 w-7"/></span><h1 className="text-2xl font-semibold tracking-tight">No repository mapped yet</h1><p className="mt-3 text-sm text-[var(--atlas-muted)]">Enter a public GitHub repository URL to build its architecture map.</p><form onSubmit={e => { e.preventDefault(); startMappingRepository(); }} className="mt-6 flex flex-wrap gap-2"><input aria-label="Repository URL" type="url" required value={repo} onChange={e => setRepo(e.target.value)} placeholder="https://github.com/owner/repo" className="min-h-11 min-w-0 flex-1 rounded-xl border border-white/20 light:border-slate-900/10 bg-white/5 px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"/><button className={primary}>Map it</button></form><div className="mt-4 flex flex-wrap justify-center gap-2">{['tiangolo/full-stack-fastapi-template', 'shadcn-ui/taxonomy', 'encode/starlette', 't3-oss/create-t3-turbo'].map(r => <button key={r} className={`${button} border border-white/15 light:border-slate-900/10 font-mono text-xs`} onClick={() => setRepo(`https://github.com/${r}`)}>{r}</button>)}<button className={`${button} border border-cyan-300/25 font-mono text-xs text-cyan-200 light:text-cyan-800`} onClick={loadSampleWorkspace}>Try sample</button></div></div></main>}
    {screen === 'workspace' && mapped && <div className="relative flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] light:border-slate-900/10 px-5 py-3 lg:px-7"><div><div className="flex items-center gap-2 text-sm text-[var(--atlas-muted)]"><Icon name="branch"/><span>Workspace</span><Icon name="chevron" className="h-3 w-3"/><span className="text-[var(--atlas-text)]">{repoName.split('/')[1] || repoName}</span></div></div><div className="flex items-center gap-4"><span className="hidden items-center gap-2 text-xs text-[var(--atlas-muted)] md:flex"><span className="h-1.5 w-1.5 rounded-full bg-emerald-300 shadow-[0_0_8px_#34d39980]"/>Synced just now</span><button className={`${button} flex items-center gap-2 border border-white/10 light:border-slate-900/10`} onClick={() => setTimeline(v => !v)} aria-pressed={timeline}><Icon name="clock"/>History</button><button className={`${primary} flex items-center gap-2`} onClick={() => { setChatOpen(true); document.getElementById('chat-input')?.focus(); }}><Icon name="spark"/>Ask Atlas</button></div></div>
      <div className="flex min-h-0 flex-1">
        {sidebar && <WorkspaceSidebar
          repoName={repoName}
          branch={branch}
          setBranch={setBranch}
          notify={notify}
          view={view}
          setView={setView}
          setDetail={setDetail}
          setEdgeDetail={setEdgeDetail}
          totalFiles={totalFiles}
          search={search}
          setSearch={setSearch}
          fileTree={fileTree}
          nodes={nodes}
          setSelected={setSelected}
          openFilePreview={openFilePreview}
        />}
        <main className="relative flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="flex h-[60px] shrink-0 items-center justify-between gap-2 border-b border-white/[0.06] light:border-slate-900/10 px-4"><div className="flex items-center gap-3"><button className={`${button} hidden lg:block`} aria-label="Toggle sidebar" onClick={() => setSidebar(v => !v)}><Icon name="layers"/></button><div className="flex rounded-xl border border-white/10 light:border-slate-900/10 bg-black/10 p-1" role="tablist" aria-label="Workspace mode">{['Explore', 'Impact', 'Changes'].map(m => <button key={m} role="tab" aria-selected={mode === m} onClick={() => { setMode(m); if (m === 'Impact') { setSelected(s => s || nodes[0]?.id || null); setDetail(false); } if (m === 'Changes') { if (pending) setModal('Review change'); else proposeChange(); } }} className={`min-h-11 rounded-lg px-3 text-xs transition focus-visible:ring-2 focus-visible:ring-cyan-300 ${mode === m ? 'bg-white/10 text-white light:text-slate-950 shadow-sm' : 'text-[var(--atlas-muted)] hover:bg-white/5 light:hover:bg-slate-900/10'}`}>{m}</button>)}</div></div><div className="flex items-center gap-2 text-xs text-[var(--atlas-muted)]"><select aria-label="Map perspective" value={view} onChange={e => { setView(e.target.value); setDetail(false); setEdgeDetail(null); }} className={`${glass} min-h-11 max-w-28 rounded-xl px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 ${sidebar ? 'lg:hidden' : ''}`}>
            {['System', 'Data Flow', 'Sequence', 'Database'].map(v => <option key={v} className="bg-[var(--atlas-bg)]">{v}</option>)}
          </select><span className="hidden xl:inline">{nodes.length} components</span><button className={button} aria-label="Toggle chat" onClick={() => setChatOpen(v => !v)}><Icon name="chat"/></button></div></div>
          <div className="absolute left-6 top-[94px] z-10"><p className="text-sm font-medium">{view === 'System' ? 'System architecture' : `${view} view`}</p><p className="mt-1 text-xs text-[var(--atlas-muted)]">{repoName} <span className="mx-1">·</span> {branch}</p></div>
          <div ref={canvasRef} className="min-h-0 flex-1 overflow-hidden touch-none cursor-grab active:cursor-grabbing" onPointerDown={e => { if (view === 'Sequence' || view === 'Database') return; drag.current = { x: e.clientX - pan.x, y: e.clientY - pan.y }; e.currentTarget.setPointerCapture(e.pointerId); }} onPointerMove={e => { if (drag.current) setPan({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y }); }} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}>{view === 'Sequence' ? <SequenceDiagram nodes={nodes} edges={edges}/> : view === 'Database' ? <DatabaseDiagram dbTables={dbTables}/> : renderMap()}</div>
          {impact && <div className={`${glass} absolute left-5 top-36 z-10 max-h-[60%] overflow-y-auto max-w-[300px] rounded-2xl p-4`}><div className="flex items-center gap-2 text-sm font-medium text-amber-200 light:text-amber-800"><Icon name="activity"/>Impact analysis</div><p className="mt-3 text-sm leading-6">Changing {active?.name || nodes[0]?.name} affects <b>{affected.reduce((sum, n) => sum + topFiles(n.id).length, 0)} key files</b> across <b>{affected.length} components</b>.</p><p className="mt-2 text-xs text-[var(--atlas-muted)]">Red: direct · Amber: second level · Green: safe</p><div className="mt-3 space-y-2 font-mono text-xs text-[var(--atlas-muted)]">{affected.map(n => <p key={n.id} style={{ color: riskColor(n.id) }}>● {n.path || 'inferred'}/{topFiles(n.id)[0]}</p>)}</div><button className={`${button} mt-2 text-violet-200 light:text-violet-800`} onClick={() => setMode('Explore')}>Exit impact view</button></div>}
          <div className="absolute bottom-6 left-5 flex items-center gap-3"><div className={`${glass} flex items-center rounded-xl p-1`}><button className={button} aria-label="Zoom out" onClick={() => setZoom(z => Math.max(.4, z - .1))}><Icon name="minus"/></button><span className="w-12 text-center font-mono text-xs text-[var(--atlas-muted)]">{Math.round(zoom * 100)}%</span><button className={button} aria-label="Zoom in" onClick={() => setZoom(z => Math.min(1.5, z + .1))}><Icon name="plus"/></button><span className="h-5 border-l border-white/10 light:border-slate-900/10"/><button className={button} aria-label="Fit view" onClick={() => { const el = canvasRef.current; if (el) setZoom(Math.min(.9, (el.clientWidth - 24) / 790, (el.clientHeight - 90) / 750)); setPan({ x: 0, y: 0 }); }}><Icon name="fit"/></button></div><div className="hidden gap-3 text-xs text-[var(--atlas-muted)] xl:flex"><span><span className="text-indigo-200 light:text-indigo-800">●</span> Application</span><span><span className="text-cyan-200 light:text-cyan-800">●</span> Infrastructure</span></div></div>
          {['System', 'Data Flow'].includes(view) && <div className={`${glass} absolute bottom-6 right-5 hidden h-24 w-32 rounded-xl p-3 md:block`} aria-label="Architecture minimap"><svg viewBox="0 0 100 65" className="h-full w-full">
            {connections.map(([a, b], i) => positioned[a] && positioned[b] && <path key={i} d={`M${positioned[a].x / 8 + 12} ${positioned[a].y / 12 + 4}L${positioned[b].x / 8 + 12} ${positioned[b].y / 12 + 4}`} stroke="#a5b4fc55" fill="none"/>)}
            {positioned.map(n => <rect key={n.id} x={n.x / 8} y={n.y / 12} width="24" height="9" rx="2" fill={n.color} fillOpacity=".6"/>)}
          </svg></div>}
          {pending && <div className={`${contentGlass} absolute bottom-24 left-1/2 z-20 flex max-w-[95%] -translate-x-1/2 flex-wrap items-center justify-center gap-2 rounded-2xl px-3 py-2 text-sm`}><span className="flex items-center gap-2 whitespace-nowrap"><span className="h-2 w-2 rounded-full bg-cyan-300"/>Pending change · 2 files</span><button className={`${button} text-cyan-200 light:text-cyan-800`} onClick={() => setModal('Review change')}>Review</button><button className={button} onClick={discardChange}>Discard</button></div>}
          {loginTrail && !impact && view === 'System' && <button className={`${glass} absolute left-5 top-36 z-10 min-h-11 max-w-[90%] rounded-xl px-3 text-left text-xs text-cyan-200 light:text-cyan-800`} onClick={() => setLoginTrail(false)} aria-label="Clear highlighted login flow">Login flow · Frontend → API → Auth → Redis / PostgreSQL <span className="ml-2 text-[var(--atlas-body)]">×</span></button>}
          {detail && active && <div className={`${contentGlass} absolute inset-x-3 top-[70px] bottom-24 z-20 mx-auto max-w-md overflow-y-auto rounded-2xl p-5 shadow-2xl md:inset-x-auto md:right-4 md:w-[330px]`}>
            <div className="flex items-center justify-between"><span className="text-xs tracking-widest text-violet-200 light:text-violet-800">COMPONENT DETAILS</span><button className={button} aria-label="Close details" onClick={() => setDetail(false)}><Icon name="close"/></button></div>
            <h2 className="text-xl font-medium">{active.name}</h2>
            <p className="mt-2 font-mono text-xs text-[var(--atlas-muted)]">{nodeSubtext(active)}</p>
            <p className="mt-4 text-sm leading-6 text-[var(--atlas-muted)]">{active.description || `Handles ${active.name.toLowerCase()} operations and service communication for ${repoName.split('/')[1] || repoName}.`}</p>
            {active.inferred ? (
              <>
                <p className="mb-2 mt-5 text-sm font-medium">Evidence files ({active.evidence?.length || 0})</p>
                {(active.evidence || []).map(evPath => (
                  <button key={evPath} className={`${button} flex w-full items-center gap-2 text-left font-mono text-xs text-[var(--atlas-muted)]`} onClick={() => openFilePreview(evPath)}>
                    <Icon name="code"/><span className="truncate">{evPath}</span>
                  </button>
                ))}
              </>
            ) : (
              <>
                <p className="mb-2 mt-5 text-sm font-medium">Key files & functions</p>
                {(active.keyFiles?.length ? active.keyFiles : topFiles(active.id).map((f, i) => ({ name: f, path: `${(active.path || '').replace(/^\/+/, '')}/${f}`, functions: [8, 12, 3][i] || 4 }))).map(kf => (
                  <button key={kf.path} className={`${button} flex w-full items-center gap-2 text-left font-mono text-xs text-[var(--atlas-muted)]`} onClick={() => openFilePreview(kf.path)}>
                    <Icon name="code"/><span className="truncate">{kf.name}</span><span className="ml-auto shrink-0">{kf.functions} fn</span>
                  </button>
                ))}
              </>
            )}
            <p className="mt-4 text-sm text-[var(--atlas-muted)]">Dependencies: {connections.filter(([a, b]) => nodes[a]?.id === active.id || nodes[b]?.id === active.id).length} connected components</p>
            <div className="mt-4 flex flex-wrap gap-1"><button className={`${button} bg-violet-400/15 text-violet-200 light:text-violet-800`} onClick={() => { ask(`Explain ${active.name}`); setDetail(false); }}>Explain</button><button className={button} onClick={() => { setMode('Impact'); setDetail(false); }}>Show impact</button><button className={button} onClick={() => { setInput(`Tell me about ${active.name}`); setDetail(false); setChatOpen(true); }}>Ask about this</button></div>
          </div>}
        </main>
        {chatOpen && <ChatPanel
          repoName={repoName}
          branch={branch}
          nodes={nodes}
          totalFiles={totalFiles}
          messages={messages}
          thinking={thinking}
          input={input}
          setInput={setInput}
          ask={ask}
          citeNode={citeNode}
          setChatOpen={setChatOpen}
        />}
      </div>
      {timeline && <section className={`${contentGlass} relative z-10 max-h-[30vh] shrink-0 overflow-y-auto border-x-0 px-5 py-3`}><div className="mb-2 flex items-center justify-between"><h2 className="flex items-center gap-2 font-medium"><Icon name="clock"/>Architecture over time</h2><button className={button} aria-label="Close history" onClick={() => { setTimeline(false); setCommit(0); }}><Icon name="close"/></button></div><div className="grid grid-cols-4 min-w-[720px] gap-3">{['Optimize product caching', 'Add order queue worker', 'Integrate Stripe payments', 'Extract auth service'].map((c, i) => <button aria-pressed={commit === i} key={c} className={`${button} border p-3 text-left ${commit === i ? 'border-violet-300/50 bg-violet-300/10' : 'border-white/10 light:border-slate-900/10'}`} onClick={() => { setCommit(i); setDetail(false); }}><p className="mb-2 font-mono text-xs text-violet-200 light:text-violet-800">{['a82f1c9', 'b71e2d4', 'c23a8f1', 'e19d3b2'][i]} · {i === 0 ? 'Latest' : `${i + 1} days ago`}</p><p className="text-sm">{c}</p><p className="mt-2 text-xs text-[var(--atlas-muted)]">{i === 0 ? 'Current map · no diff' : Object.values(historyDiffs[i]).map((status, j) => <span key={j} className={status === 'added' ? 'mr-2 text-emerald-300 light:text-emerald-800' : status === 'removed' ? 'mr-2 text-red-300 light:text-red-800' : 'mr-2 text-amber-200 light:text-amber-800'}>{status}</span>)}</p></button>)}</div></section>}
      <footer className="flex min-h-9 shrink-0 flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] light:border-slate-900/10 px-5 py-2 text-xs text-[var(--atlas-muted)]"><span className="flex items-center gap-2"><span className="h-1.5 w-1.5 rounded-full bg-emerald-300"/>All systems mapped<span className="mx-2 text-slate-500">/</span>{techStack.join(' · ')}</span><span className="hidden md:block">Drag to pan <span className="mx-2">·</span> Click to explore <span className="mx-2">·</span> ⌘ K to find anything</span></footer>
    </div>}
    {command && <CommandPalette onClose={() => setCommand(false)} items={[
      ...(mapped ? nodes : []).map(n => ({ title: n.name, sub: nodeSubtext(n), group: 'Components', run: () => { setScreen('workspace'); setView('System'); setSelected(n.id); setDetail(true); } })),
      ...(mapped ? nodes : []).flatMap(n => (n.inferred ? (n.evidence || []) : topFiles(n.id).map(file => `${n.path}/${file}`)).map(filePath => ({ title: filePath.split('/').pop() || filePath, sub: nodeSubtext(n), group: 'Files', run: () => { setScreen('workspace'); setSelected(n.id); openFilePreview(filePath); } }))),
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
