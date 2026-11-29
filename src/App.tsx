import { useEffect, useRef } from 'react';
import { ChatCitation } from './api/client';
import { CommandPalette } from './components/CommandPalette';
import { EmptyState } from './components/EmptyState';
import { GraphCanvas } from './components/GraphCanvas';
import { Icon } from './components/Icon';
import { Indexing } from './components/Indexing';
import { Landing } from './components/Landing';
import { ReviewChangeModal } from './components/ReviewChangeModal';
import { WorkspaceView } from './components/WorkspaceView';
import { useWorkspaceState } from './hooks/useWorkspaceState';
import { nodeSubtext } from './lib/layout';
import { button, contentGlass, primary, themeVars } from './styles/tokens';

export default function App() {
  const s = useWorkspaceState();
  const canvasRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      s.setZoom(Math.min(0.9, (entry.contentRect.width - 24) / 790, (entry.contentRect.height - 190) / 750));
      s.setPan({ x: 0, y: 0 });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [s.screen, s.sidebar, s.chatOpen, s.mapped]);

  const connections = s.edges.map(e => [e.fromIndex, e.toIndex] as [number, number]);
  const payloads = s.edges.map(e => e.label);
  const active = s.nodes.find(n => n.id === s.selected);
  const totalFiles = s.indexedFilesCount || s.nodes.reduce((sum, n) => sum + (n.inferred ? 0 : n.files), 0);

  const impact = s.mode === 'Impact';
  const distances: Record<string, number> = {};
  if (s.selected) {
    distances[s.selected] = 0;
    for (let depth = 0; depth < s.nodes.length; depth++) {
      connections.forEach(([a, b]) => {
        if (s.nodes[b] && s.nodes[a] && distances[s.nodes[b].id] === depth && distances[s.nodes[a].id] === undefined) {
          distances[s.nodes[a].id] = depth + 1;
        }
      });
    }
  }
  const affected = s.nodes.filter(n => (distances[n.id] ?? 0) > 0);
  const riskColor = (id: string) =>
    distances[id] === 0
      ? s.light ? '#6d28d9' : '#c4b5fd'
      : distances[id] === 1
        ? s.light ? '#b91c1c' : '#f87171'
        : distances[id] === 2
          ? s.light ? '#92400e' : '#fbbf24'
          : s.light ? '#047857' : '#34d399';

  const positioned = s.nodes.map(n => ({ ...n, ...(s.positions[n.id] || {}) }));
  const canvasWidth = canvasRef.current?.clientWidth || 800;
  const canvasHeight = canvasRef.current?.clientHeight || 600;

  function handleSelectCitation(c: ChatCitation) {
    // Only pan/pulse when the citation maps to a real node; otherwise just open the file.
    const target = c.node_id ? s.nodes.find(item => item.id === c.node_id) : undefined;
    if (target) {
      s.setSelected(target.id);
      s.setView('System');
      s.setDetail(false);
      s.setMode('Explore');
      s.setEdgeDetail(null);
      const el = canvasRef.current;
      const n = { ...target, ...(s.positions[target.id] || {}) };
      if (el) s.setPan({ x: -(n.x + 115 - 395) * s.zoom, y: el.clientHeight / 2 - 64 - (n.y + 52) * s.zoom });
      s.setPulse({ id: target.id, key: Date.now() });
    }
    if (c.file) {
      s.openFilePreview(c.file, c.start_line, c.end_line);
    }
  }

  // Center the map on a component and highlight it (used by the guided tour).
  function focusNode(id: string) {
    const target = s.nodes.find(item => item.id === id);
    if (!target) return;
    const el = canvasRef.current;
    const n = { ...target, ...(s.positions[target.id] || {}) };
    if (el) s.setPan({ x: -(n.x + 115 - 395) * s.zoom, y: el.clientHeight / 2 - 120 - (n.y + 52) * s.zoom });
    s.setSelected(target.id);
    s.setPulse({ id: target.id, key: Date.now() });
  }

  function resetWorkspace() {
    s.setMapped(false);
    s.setRepo('');
    s.setActiveRepoId(null);
    s.setActiveRepoName('');
    s.setErrorState(null);
    s.setTimeline(false);
    s.setPending(false);
    s.setMessages([]);
    s.setModal(null);
    s.setDetail(false);
    s.setLoginTrail(false);
    s.setScreen('workspace');
  }

  const renderMap = (preview = false) => (
    <GraphCanvas
      preview={preview}
      positioned={positioned}
      nodes={s.nodes}
      edges={s.edges}
      connections={connections}
      payloads={payloads}
      pan={s.pan}
      zoom={s.zoom}
      light={s.light}
      view={s.view}
      impact={impact}
      distances={distances}
      riskColor={riskColor}
      loginTrail={s.loginTrail}
      loginStep={s.loginStep}
      trailNodeIds={s.trailNodeIds}
      trailEdgeIndices={s.trailEdgeIndices}
      hoverNode={s.hoverNode}
      setHoverNode={s.setHoverNode}
      hoverEdge={s.hoverEdge}
      setHoverEdge={s.setHoverEdge}
      edgeDetail={s.edgeDetail}
      setEdgeDetail={s.setEdgeDetail}
      selected={s.selected}
      setSelected={s.setSelected}
      setDetail={s.setDetail}
      setPositions={s.setPositions}
      commit={s.commit}
      pending={s.pending}
      pulse={s.pulse}
      topFiles={s.topFiles}
      canvasWidth={canvasWidth}
      canvasHeight={canvasHeight}
      tourNode={s.tourStep !== null && s.onboarding ? s.onboarding.tour[s.tourStep]?.node_id ?? null : null}
    />
  );

  return (
    <div
      data-theme={s.light ? 'light' : 'dark'}
      style={themeVars(s.light)}
      className={`relative overflow-x-hidden bg-[var(--atlas-bg)] font-sans text-[var(--atlas-text)] selection:bg-violet-500/40 ${s.screen === 'workspace' ? 'flex h-dvh flex-col overflow-hidden' : 'min-h-dvh'}`}
    >
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute -left-40 -top-72 h-[650px] w-[800px] rounded-full bg-indigo-600/15 light:bg-indigo-300/30 blur-[140px] motion-safe:animate-[drift_24s_ease-in-out_infinite]" />
        <div className="absolute -right-60 top-20 h-[800px] w-[700px] rounded-full bg-violet-600/15 light:bg-indigo-200/35 blur-[150px] motion-safe:animate-[drift_31s_ease-in-out_infinite_reverse]" />
        <div className="absolute bottom-[-500px] left-1/3 h-[800px] w-[700px] rounded-full bg-cyan-500/15 light:bg-cyan-200/35 blur-[150px] motion-safe:animate-[drift_39s_ease-in-out_infinite]" />
      </div>
      <svg aria-hidden="true" className="pointer-events-none fixed inset-0 h-full w-full opacity-[0.035]" xmlns="http://www.w3.org/2000/svg">
        <filter id="noise">
          <feTurbulence type="fractalNoise" baseFrequency=".8" numOctaves="3" stitchTiles="stitch" />
        </filter>
        <rect width="100%" height="100%" filter="url(#noise)" />
      </svg>
      <header className="relative z-20 flex h-14 shrink-0 items-center justify-between gap-3 border-b border-white/[0.07] light:border-slate-900/10 px-4 lg:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <button onClick={() => s.setScreen('landing')} className="flex min-h-10 items-center gap-2 text-lg font-semibold tracking-tight focus-visible:ring-2 focus-visible:ring-cyan-300">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-200 to-violet-400 text-slate-950">
              <Icon name="map" className="h-5 w-5" />
            </span>
            RepoAtlas
          </button>
          {s.screen === 'workspace' && s.mapped && (
            <>
              <span className="text-[var(--atlas-muted)]">/</span>
              <span className="truncate font-medium">{s.repoName.split('/')[1] || s.repoName}</span>
              <span className="hidden truncate text-xs text-[var(--atlas-muted)] sm:inline">
                {s.nodes.length} parts · {totalFiles} files
              </span>
            </>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          {s.screen === 'workspace' && s.mapped && (
            <>
              {s.activeRepoId && (
                <button
                  className={`${primary} mr-1 flex items-center gap-2 px-3.5`}
                  aria-pressed={s.startHere}
                  onClick={() => {
                    s.setTourStep(null);
                    s.setStartHere(v => !v);
                  }}
                >
                  <Icon name="map" />
                  Start here
                </button>
              )}
              <button className={button} aria-label="Show files" aria-pressed={s.sidebar} title="Files" onClick={() => s.setSidebar(v => !v)}>
                <Icon name="folder" />
              </button>
              <button className={`${button} flex items-center gap-2 text-[var(--atlas-muted)]`} aria-label="Search" title="Search (⌘K)" onClick={() => s.setCommand(true)}>
                <Icon name="search" />
                <kbd className="hidden rounded border border-white/15 light:border-slate-900/10 px-1.5 font-sans text-xs md:inline">⌘K</kbd>
              </button>
            </>
          )}
          <button aria-label={s.light ? 'Switch to dark theme' : 'Switch to light theme'} title="Theme" onClick={() => s.setLight(v => !v)} className={button}>
            <Icon name={s.light ? 'moon' : 'sun'} />
          </button>
          {s.screen === 'workspace' ? (
            <button className={`${button} border border-white/15 light:border-slate-900/10`} onClick={resetWorkspace}>
              New repo
            </button>
          ) : (
            <a className={`${button} flex items-center`} href="https://github.com/vkprofessional1031-svg/RepoAtlas" target="_blank" rel="noopener noreferrer">
              GitHub
            </a>
          )}
        </div>
      </header>

      {s.screen === 'landing' && <Landing repo={s.repo} setRepo={s.setRepo} startMappingRepository={s.startMappingRepository} />}
      {s.screen === 'indexing' && (
        <Indexing
          repo={s.repo}
          setRepo={s.setRepo}
          repoName={s.repoName}
          progress={s.progress}
          indexingStage={s.indexingStage}
          indexingMessage={s.indexingMessage}
          indexedFilesCount={s.indexedFilesCount}
          indexedFunctionsCount={s.indexedFunctionsCount}
          errorState={s.errorState}
          setErrorState={s.setErrorState}
          startMappingRepository={s.startMappingRepository}
          loadSampleWorkspace={s.loadSampleWorkspace}
          setScreen={s.setScreen}
        />
      )}
      {s.screen === 'workspace' && !s.mapped && <EmptyState repo={s.repo} setRepo={s.setRepo} startMappingRepository={s.startMappingRepository} loadSampleWorkspace={s.loadSampleWorkspace} />}
      {s.screen === 'workspace' && s.mapped && (
        <WorkspaceView
          s={s}
          canvasRef={canvasRef}
          connections={connections}
          active={active}
          totalFiles={totalFiles}
          impact={impact}
          affected={affected}
          riskColor={riskColor}
          positioned={positioned}
          onSelectCitation={handleSelectCitation}
          renderMap={renderMap}
          focusNode={focusNode}
        />
      )}

      {s.command && (
        <CommandPalette
          onClose={() => s.setCommand(false)}
          items={[
            ...(s.mapped ? s.nodes : []).map(n => ({
              title: n.name,
              sub: nodeSubtext(n),
              group: 'Components',
              run: () => { s.setScreen('workspace'); s.setView('System'); s.setSelected(n.id); s.setDetail(true); },
            })),
            ...(s.mapped ? s.nodes : []).flatMap(n =>
              (n.inferred ? n.evidence || [] : n.grouped ? n.memberFiles || [] : s.topFiles(n.id).map(file => `${n.path}/${file}`)).map(filePath => ({
                title: filePath.split('/').pop() || filePath,
                sub: nodeSubtext(n),
                group: 'Files',
                run: () => { s.setScreen('workspace'); s.setSelected(n.id); s.openFilePreview(filePath); },
              })),
            ),
            ...['New workspace', 'Switch view', 'Run impact', 'Open settings', 'Go to landing'].map(title => ({
              title,
              sub: 'Action',
              group: 'Actions',
              run: () => {
                if (title === 'New workspace') resetWorkspace();
                else if (title === 'Switch view') { s.setScreen('workspace'); s.setView(s.view === 'System' ? 'Data Flow' : 'System'); }
                else if (title === 'Run impact') { s.setScreen('workspace'); s.setMode('Impact'); s.setSelected(sel => sel || s.nodes[0]?.id || null); s.setDetail(false); }
                else if (title === 'Go to landing') s.setScreen('landing');
                else s.setModal('Settings');
              },
            })),
          ]}
        />
      )}

      {s.modal && (
        <ReviewChangeModal
          modal={s.modal}
          setModal={s.setModal}
          fileContentModal={s.fileContentModal}
          setFileContentModal={s.setFileContentModal}
          discardChange={s.discardChange}
          setPending={s.setPending}
          setMode={s.setMode}
          notify={s.notify}
          chatOpen={s.chatOpen}
          setChatOpen={s.setChatOpen}
          sidebar={s.sidebar}
          setSidebar={s.setSidebar}
          setScreen={s.setScreen}
        />
      )}

      {s.toast && (
        <div role="status" className={`${contentGlass} fixed top-16 left-1/2 z-[70] flex w-max max-w-[92vw] -translate-x-1/2 items-center gap-3 rounded-2xl px-5 py-4 text-sm shadow-2xl`}>
          <Icon name="check" className="h-5 w-5 text-emerald-300 light:text-emerald-800" />
          <span>{s.toast}</span>
        </div>
      )}
    </div>
  );
}
