import React, { useRef } from 'react';
import { ChatCitation } from '../api/client';
import { suggestedQuestions } from '../lib/layout';
import { useWorkspaceState } from '../hooks/useWorkspaceState';
import { button, contentGlass, glass } from '../styles/tokens';
import { AskBar } from './AskBar';
import { ChatPanel } from './ChatPanel';
import { DetailDrawer } from './DetailDrawer';
import { DatabaseDiagram } from './Diagrams';
import { FirstRunGuide } from './FirstRunGuide';
import { ImpactPanel } from './ImpactPanel';
import { WorkspaceSidebar } from './WorkspaceSidebar';
import { StartHerePanel } from './StartHerePanel';
import { TourCard } from './TourCard';
import { ZoomControls } from './ZoomControls';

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
  focusNode: (id: string) => void;
}

export function WorkspaceView({ s, canvasRef, active, totalFiles, impact, affected, riskColor, onSelectCitation, renderMap, focusNode }: WorkspaceViewProps) {
  const drag = useRef<{ x: number; y: number } | null>(null);
  const hasDb = (s.dbTables?.length || 0) > 0;
  const showingDb = hasDb && s.view === 'Database';
  const touring = s.tourStep !== null && !!s.onboarding && s.onboarding.tour.length > 0;

  function startTour() {
    s.setStartHere(false);
    s.setChatOpen(false);
    s.setDetail(false);
    s.setMode('Explore');
    s.setView('System');
    s.setTourStep(0);
  }

  return (
    <div className="relative flex min-h-0 flex-1">
      {s.startHere && (
        <StartHerePanel
          repoName={s.repoName}
          data={s.onboarding}
          loading={s.onboardingLoading}
          error={s.onboardingError}
          load={s.loadOnboarding}
          close={() => s.setStartHere(false)}
          startTour={startTour}
          openFilePreview={s.openFilePreview}
        />
      )}
      {s.sidebar && !s.startHere && (
        <WorkspaceSidebar
          totalFiles={totalFiles}
          search={s.search}
          setSearch={s.setSearch}
          fileTree={s.fileTree}
          nodes={s.nodes}
          setSelected={s.setSelected}
          setDetail={s.setDetail}
          openFilePreview={s.openFilePreview}
        />
      )}

      <main className="relative min-h-0 min-w-0 flex-1">
        <div
          ref={canvasRef}
          className="absolute inset-0 cursor-grab overflow-hidden touch-none active:cursor-grabbing"
          onPointerDown={e => {
            if (showingDb) return;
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
          {showingDb ? <DatabaseDiagram dbTables={s.dbTables} /> : renderMap()}
        </div>

        {hasDb && (
          <div className={`${glass} absolute left-5 top-5 z-10 flex rounded-xl p-1`} role="tablist" aria-label="View">
            {(['System', 'Database'] as const).map(v => (
              <button
                key={v}
                role="tab"
                aria-selected={s.view === v}
                onClick={() => {
                  s.setView(v);
                  s.setDetail(false);
                  s.setEdgeDetail(null);
                }}
                className={`min-h-9 rounded-lg px-3 text-xs transition ${s.view === v ? 'bg-white/10 text-[var(--atlas-text)] light:bg-slate-900/10' : 'text-[var(--atlas-muted)] hover:bg-white/5'}`}
              >
                {v === 'System' ? 'Map' : 'Database'}
              </button>
            ))}
          </div>
        )}

        <FirstRunGuide />

        {s.loginTrail && !impact && !showingDb && (
          <button
            className={`${glass} absolute left-5 ${hasDb ? 'top-20' : 'top-5'} z-10 min-h-10 max-w-[70%] rounded-xl px-3 text-left text-xs text-cyan-200 light:text-cyan-800`}
            onClick={() => s.setLoginTrail(false)}
            aria-label="Clear highlighted flow"
          >
            Flow · {s.trailNodeIds.map(id => s.nodes.find(n => n.id === id)?.name || id).join(' → ')} <span className="ml-2 text-[var(--atlas-body)]">×</span>
          </button>
        )}

        {impact && <ImpactPanel active={active} nodes={s.nodes} affected={affected} topFiles={s.topFiles} riskColor={riskColor} setMode={s.setMode} />}

        {s.detail && active && !touring && (
          <DetailDrawer
            active={active}
            repoName={s.repoName}
            nodes={s.nodes}
            edges={s.edges}
            topFiles={s.topFiles}
            openFilePreview={s.openFilePreview}
            setDetail={s.setDetail}
            setSelected={s.setSelected}
            ask={s.ask}
            setMode={s.setMode}
          />
        )}

        {!showingDb && (
          <ZoomControls
            zoom={s.zoom}
            setZoom={s.setZoom}
            onFitView={() => {
              const el = canvasRef.current;
              if (el) s.setZoom(Math.min(0.9, (el.clientWidth - 24) / 790, (el.clientHeight - 190) / 750));
              s.setPan({ x: 0, y: 0 });
            }}
          />
        )}

        {touring && s.onboarding && (
          <TourCard
            stops={s.onboarding.tour}
            step={s.tourStep as number}
            setStep={s.setTourStep}
            nodeName={id => s.nodes.find(n => n.id === id)?.name || id}
            focusNode={focusNode}
            openFilePreview={s.openFilePreview}
            onFinish={() => {
              s.setTourStep(null);
              s.setStartHere(true);
              s.notify('Tour complete! Your first-day checklist is on the left.');
            }}
          />
        )}

        {!touring && !s.chatOpen && !s.detail && !impact && <AskBar suggestions={suggestedQuestions(s.nodes)} ask={s.ask} thinking={s.thinking} />}

        {s.pending && (
          <div className={`${contentGlass} absolute bottom-28 left-1/2 z-20 flex -translate-x-1/2 items-center gap-2 rounded-2xl px-3 py-2 text-sm`}>
            Pending change
            <button className={`${button} text-cyan-200 light:text-cyan-800`} onClick={() => s.setModal('Review change')}>
              Review
            </button>
            <button className={button} onClick={s.discardChange}>
              Discard
            </button>
          </div>
        )}
      </main>

      {s.chatOpen && (
        <ChatPanel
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
  );
}
