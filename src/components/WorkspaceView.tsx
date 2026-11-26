import React, { useRef } from 'react';
import { ChatCitation } from '../api/client';
import { ChatPanel } from './ChatPanel';
import { DetailDrawer } from './DetailDrawer';
import { DatabaseDiagram, SequenceDiagram } from './Diagrams';
import { HistoryPanel } from './HistoryPanel';
import { Icon } from './Icon';
import { ImpactPanel } from './ImpactPanel';
import { MiniMap } from './MiniMap';
import { WorkspaceSidebar } from './WorkspaceSidebar';
import { ZoomControls } from './ZoomControls';
import { useWorkspaceState } from '../hooks/useWorkspaceState';
import { button, contentGlass, glass, primary } from '../styles/tokens';

interface WorkspaceViewProps {
  s: ReturnType<typeof useWorkspaceState>;
  canvasRef: React.RefObject<HTMLDivElement | null>;
  connections: [number, number][];
  active: ReturnType<typeof useWorkspaceState>['nodes'][0] | undefined;
  totalFiles: number;
  impact: boolean;
  affected: ReturnType<typeof useWorkspaceState>['nodes'];
  riskColor: (id: string) => string;
  positioned: ReturnType<typeof useWorkspaceState>['nodes'];
  onSelectCitation: (citation: ChatCitation) => void;
  renderMap: (preview?: boolean) => React.ReactNode;
}

export function WorkspaceView({
  s,
  canvasRef,
  connections,
  active,
  totalFiles,
  impact,
  affected,
  riskColor,
  positioned,
  onSelectCitation,
  renderMap,
}: WorkspaceViewProps) {
  const drag = useRef<{ x: number; y: number } | null>(null);

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] light:border-slate-900/10 px-5 py-3 lg:px-7">
        <div>
          <div className="flex items-center gap-2 text-sm text-[var(--atlas-muted)]">
            <Icon name="branch" />
            <span>Workspace</span>
            <Icon name="chevron" className="h-3 w-3" />
            <span className="text-[var(--atlas-text)]">{s.repoName.split('/')[1] || s.repoName}</span>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <span className="hidden items-center gap-2 text-xs text-[var(--atlas-muted)] md:flex">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-300 shadow-[0_0_8px_#34d39980]" />
            Synced just now
          </span>
          <button className={`${button} flex items-center gap-2 border border-white/10 light:border-slate-900/10`} onClick={() => (s.activeRepoId ? s.notify('Architecture history is coming soon.') : s.setTimeline(v => !v))} aria-pressed={s.timeline}>
            <Icon name="clock" />
            History
          </button>
          <button
            className={`${primary} flex items-center gap-2`}
            onClick={() => {
              s.setChatOpen(true);
              document.getElementById('chat-input')?.focus();
            }}
          >
            <Icon name="spark" />
            Ask Atlas
          </button>
        </div>
      </div>
      <div className="flex min-h-0 flex-1">
        {s.sidebar && (
          <WorkspaceSidebar
            repoName={s.repoName}
            branch={s.branch}
            setBranch={s.setBranch}
            notify={s.notify}
            view={s.view}
            setView={s.setView}
            setDetail={s.setDetail}
            setEdgeDetail={s.setEdgeDetail}
            totalFiles={totalFiles}
            search={s.search}
            setSearch={s.setSearch}
            fileTree={s.fileTree}
            nodes={s.nodes}
            setSelected={s.setSelected}
            openFilePreview={s.openFilePreview}
          />
        )}
        <main className="relative flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="flex h-[60px] shrink-0 items-center justify-between gap-2 border-b border-white/[0.06] light:border-slate-900/10 px-4">
            <div className="flex items-center gap-3">
              <button className={`${button} hidden lg:block`} aria-label="Toggle sidebar" onClick={() => s.setSidebar(v => !v)}>
                <Icon name="layers" />
              </button>
              <div className="flex rounded-xl border border-white/10 light:border-slate-900/10 bg-black/10 p-1" role="tablist" aria-label="Workspace mode">
                {['Explore', 'Impact', 'Changes'].map(m => (
                  <button
                    key={m}
                    role="tab"
                    aria-selected={s.mode === m}
                    onClick={() => {
                      s.setMode(m);
                      if (m === 'Impact') {
                        s.setSelected(sel => {
                          if (sel) return sel;
                          // Pick a node that has incoming dependencies (callers) so impact analysis shows upstream ripple
                          const targetWithCallers = s.nodes.find(n => s.edges.some(e => e.targetId === n.id));
                          return targetWithCallers?.id || s.nodes[0]?.id || null;
                        });
                        s.setDetail(false);
                      }
                      if (m === 'Changes') {
                        if (s.pending) s.setModal('Review change');
                        else s.proposeChange();
                      }
                    }}
                    className={`min-h-11 rounded-lg px-3 text-xs transition focus-visible:ring-2 focus-visible:ring-cyan-300 ${s.mode === m ? 'bg-white/10 text-white light:text-slate-950 shadow-sm' : 'text-[var(--atlas-muted)] hover:bg-white/5 light:hover:bg-slate-900/10'}`}
                  >
                    {m}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex items-center gap-2 text-xs text-[var(--atlas-muted)]">
              <select
                aria-label="Map perspective"
                value={s.view}
                onChange={e => {
                  s.setView(e.target.value);
                  s.setDetail(false);
                  s.setEdgeDetail(null);
                }}
                className={`${glass} min-h-11 max-w-28 rounded-xl px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 ${s.sidebar ? 'lg:hidden' : ''}`}
              >
                {['System', 'Data Flow', 'Sequence', 'Database'].map(v => (
                  <option key={v} className="bg-[var(--atlas-bg)]">
                    {v}
                  </option>
                ))}
              </select>
              <span className="hidden xl:inline">{s.nodes.length} components</span>
              <button className={button} aria-label="Toggle chat" onClick={() => s.setChatOpen(v => !v)}>
                <Icon name="chat" />
              </button>
            </div>
          </div>
          <div className="absolute left-6 top-[94px] z-10">
            <p className="text-sm font-medium">{s.view === 'System' ? 'System architecture' : `${s.view} view`}</p>
            <p className="mt-1 text-xs text-[var(--atlas-muted)]">
              {s.repoName} <span className="mx-1">·</span> {s.branch}
            </p>
          </div>
          <div
            ref={canvasRef}
            className="min-h-0 flex-1 cursor-grab overflow-hidden touch-none active:cursor-grabbing"
            onPointerDown={e => {
              if (s.view === 'Sequence' || s.view === 'Database') return;
              drag.current = { x: e.clientX - s.pan.x, y: e.clientY - s.pan.y };
              e.currentTarget.setPointerCapture(e.pointerId);
            }}
            onPointerMove={e => {
              if (drag.current) s.setPan({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y });
            }}
            onPointerUp={() => {
              drag.current = null;
            }}
            onPointerCancel={() => {
              drag.current = null;
            }}
          >
            {s.view === 'Sequence' ? <SequenceDiagram nodes={s.nodes} edges={s.edges} /> : s.view === 'Database' ? <DatabaseDiagram dbTables={s.dbTables} /> : renderMap()}
          </div>
          {impact && <ImpactPanel active={active} nodes={s.nodes} affected={affected} topFiles={s.topFiles} riskColor={riskColor} setMode={s.setMode} />}
          <ZoomControls
            zoom={s.zoom}
            setZoom={s.setZoom}
            onFitView={() => {
              const el = canvasRef.current;
              if (el) s.setZoom(Math.min(0.9, (el.clientWidth - 24) / 790, (el.clientHeight - 90) / 750));
              s.setPan({ x: 0, y: 0 });
            }}
          />
          {['System', 'Data Flow'].includes(s.view) && <MiniMap positioned={positioned} connections={connections} />}
          {s.pending && (
            <div className={`${contentGlass} absolute bottom-24 left-1/2 z-20 flex max-w-[95%] -translate-x-1/2 flex-wrap items-center justify-center gap-2 rounded-2xl px-3 py-2 text-sm`}>
              <span className="flex items-center gap-2 whitespace-nowrap">
                <span className="h-2 w-2 rounded-full bg-cyan-300" />
                Pending change · 2 files
              </span>
              <button className={`${button} text-cyan-200 light:text-cyan-800`} onClick={() => s.setModal('Review change')}>
                Review
              </button>
              <button className={button} onClick={s.discardChange}>
                Discard
              </button>
            </div>
          )}
          {s.loginTrail && !impact && s.view === 'System' && (
            <button className={`${glass} absolute left-5 top-36 z-10 min-h-11 max-w-[90%] rounded-xl px-3 text-left text-xs text-cyan-200 light:text-cyan-800`} onClick={() => s.setLoginTrail(false)} aria-label="Clear highlighted flow">
              Flow · {(s.trailNodeIds && s.trailNodeIds.length > 0 ? s.trailNodeIds.map(id => s.nodes.find(n => n.id === id)?.name || id).join(' → ') : 'Frontend → API → Auth → Redis / PostgreSQL')} <span className="ml-2 text-[var(--atlas-body)]">×</span>
            </button>
          )}
          {s.detail && active && (
            <DetailDrawer
              active={active}
              repoName={s.repoName}
              nodes={s.nodes}
              connections={connections}
              topFiles={s.topFiles}
              openFilePreview={s.openFilePreview}
              setDetail={s.setDetail}
              ask={s.ask}
              setMode={s.setMode}
              setInput={s.setInput}
              setChatOpen={s.setChatOpen}
            />
          )}
        </main>
        {s.chatOpen && (
          <ChatPanel
            repoName={s.repoName}
            branch={s.branch}
            nodes={s.nodes}
            totalFiles={totalFiles}
            messages={s.messages}
            thinking={s.thinking}
            input={s.input}
            setInput={s.setInput}
            ask={s.ask}
            onSelectCitation={onSelectCitation}
            setChatOpen={s.setChatOpen}
          />
        )}
      </div>
      {s.timeline && !s.activeRepoId && <HistoryPanel commit={s.commit} setCommit={s.setCommit} setTimeline={s.setTimeline} setDetail={s.setDetail} />}
      <footer className="flex min-h-9 shrink-0 flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] light:border-slate-900/10 px-5 py-2 text-xs text-[var(--atlas-muted)]">
        <span className="flex items-center gap-2">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
          All systems mapped
          <span className="mx-2 text-slate-500">/</span>
          {s.techStack.join(' · ')}
        </span>
        <span className="hidden md:block">
          Drag to pan <span className="mx-2">·</span> Click to explore <span className="mx-2">·</span> ⌘ K to find anything
        </span>
      </footer>
    </div>
  );
}
