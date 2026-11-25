import { button, primary } from '../styles/tokens';
import { Modal } from './Modal';

interface WorkspaceModalsProps {
  modal: string;
  setModal: (m: string | null) => void;
  fileContentModal: { path: string; content: string; language: string; loading: boolean } | null;
  setFileContentModal: (v: { path: string; content: string; language: string; loading: boolean } | null) => void;
  discardChange: () => void;
  setPending: (p: boolean) => void;
  setMode: (m: string) => void;
  notify: (msg: string) => void;
  chatOpen: boolean;
  setChatOpen: (open: boolean) => void;
  sidebar: boolean;
  setSidebar: (open: boolean) => void;
  setScreen: (s: string) => void;
}

export function ReviewChangeModal({
  modal,
  setModal,
  fileContentModal,
  setFileContentModal,
  discardChange,
  setPending,
  setMode,
  notify,
  chatOpen,
  setChatOpen,
  sidebar,
  setSidebar,
  setScreen,
}: WorkspaceModalsProps) {
  return (
    <Modal
      title={modal}
      onClose={() => {
        setModal(null);
        setFileContentModal(null);
      }}
    >
      {modal === 'Review change' ? (
        <>
          <div className="mb-5 flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-cyan-300/20 bg-cyan-300/10 px-3 py-1 text-xs text-cyan-200 light:text-cyan-800">PROPOSED CHANGE</span>
            <span className="text-xs text-[var(--atlas-muted)]">2 files · API Gateway · Low risk</span>
          </div>
          <h3 className="text-xl font-medium">Add rate limiting to API Gateway</h3>
          <div className="my-5 space-y-3">
            {['Configure a Redis-backed request counter', 'Apply a 100 requests / minute policy', 'Return 429 with Retry-After when exceeded'].map((s, i) => (
              <p key={s} className="flex gap-3 text-sm text-[var(--atlas-muted)]">
                <span className="text-violet-200 light:text-violet-800">0{i + 1}</span>
                {s}
              </p>
            ))}
          </div>
          <div className="overflow-x-auto rounded-xl border border-white/10 light:border-slate-900/10">
            <div className="border-b border-white/10 light:border-slate-900/10 bg-white/5 px-4 py-3 font-mono text-xs">services/api/middleware.ts</div>
            <div className="grid min-w-[560px] grid-cols-2 font-mono text-xs leading-7">
              <div className="border-r border-white/10 light:border-slate-900/10 p-4">
                <p className="text-[var(--atlas-muted)]">// before</p>
                <p>export const middleware =</p>
                <p className="bg-red-400/10 text-red-200 light:text-red-800">- withAuth(handler);</p>
              </div>
              <div className="p-4">
                <p className="text-[var(--atlas-muted)]">// after</p>
                <p>export const middleware =</p>
                <p className="bg-emerald-300/10 text-emerald-200 light:text-emerald-800">+ withRateLimit(withAuth(handler),</p>
                <p className="bg-emerald-300/10 text-emerald-200 light:text-emerald-800">+ {'{ limit: 100, window: "1m" }'});</p>
              </div>
            </div>
          </div>
          <div className="my-5 flex flex-wrap items-center gap-3 text-xs text-[var(--atlas-muted)]">
            <span className="rounded-lg border border-cyan-300/30 px-3 py-2 text-cyan-200 light:text-cyan-800">API Gateway</span>→
            <span className="rounded-lg border border-red-300/30 px-3 py-2 text-red-200 light:text-red-800">Redis Cache</span>
            <span className="ml-auto">Staged diff</span>
          </div>
          <div className="flex flex-wrap justify-end gap-2">
            <button className={button} onClick={discardChange}>
              Reject
            </button>
            <button className={`${button} border border-white/10 light:border-slate-900/10`} onClick={() => setModal('Edit change request')}>
              Edit
            </button>
            <button
              className={primary}
              onClick={() => {
                setPending(false);
                setModal(null);
                notify('Change approved and branch diff prepared');
                setMode('Explore');
              }}
            >
              Approve & Create PR
            </button>
          </div>
        </>
      ) : modal === 'Edit change request' ? (
        <form
          onSubmit={e => {
            e.preventDefault();
            setModal('Review change');
          }}
        >
          <textarea
            aria-label="Change instructions"
            defaultValue="Add rate limiting to API Gateway: 100 requests per minute, backed by Redis."
            className="min-h-32 w-full rounded-xl border border-white/15 light:border-slate-900/10 bg-white/5 p-4 text-sm outline-none focus:border-violet-300"
          />
          <button className={`${primary} mt-4`}>Update plan</button>
        </form>
      ) : modal === 'Share workspace' ? (
        <>
          <p className="mb-4 text-sm leading-6 text-[var(--atlas-muted)]">Share this workspace link with your team to collaborate on the architecture map.</p>
          <button
            className={primary}
            onClick={() => {
              navigator.clipboard
                ?.writeText(window.location.href)
                .then(() => notify('Workspace link copied'))
                .catch(() => notify('Copy the URL from your browser to share'));
            }}
          >
            Copy workspace link
          </button>
        </>
      ) : modal === 'Settings' ? (
        <div className="space-y-4 text-sm">
          <p className="text-[var(--atlas-muted)]">Workspace preferences · this session only</p>
          <label className="flex items-center justify-between">
            Show contextual assistant
            <input type="checkbox" checked={chatOpen} onChange={e => setChatOpen(e.target.checked)} className="h-5 w-5 accent-violet-400" />
          </label>
          <label className="flex items-center justify-between">
            Show repository sidebar
            <input type="checkbox" checked={sidebar} onChange={e => setSidebar(e.target.checked)} className="h-5 w-5 accent-violet-400" />
          </label>
        </div>
      ) : modal.startsWith('/') ? (
        <>
          <p className="mb-4 text-sm text-[var(--atlas-muted)]">
            {fileContentModal?.language || 'Source'} · {fileContentModal?.path || modal}
          </p>
          <pre className="max-h-[50vh] overflow-auto rounded-xl bg-black/25 p-5 font-mono text-xs leading-6 text-violet-200 light:text-violet-800">
            {fileContentModal?.loading ? 'Loading file content…' : fileContentModal?.content || ''}
          </pre>
        </>
      ) : (
        <div className="space-y-5 text-sm leading-7 text-[var(--atlas-muted)]">
          {modal === 'Documentation' ? (
            <>
              <p>RepoAtlas turns repositories into explorable architecture maps.</p>
              <p>
                1. Choose a perspective from the sidebar.
                <br />
                2. Click a component for files and dependencies.
                <br />
                3. Ask Atlas a question or stage a change.
                <br />
                4. Use Impact mode to explore the ripple effects.
              </p>
              <button
                className={primary}
                onClick={() => {
                  setModal(null);
                  setScreen('workspace');
                }}
              >
                Explore workspace
              </button>
            </>
          ) : modal === 'Pricing' ? (
            <>
              <p className="text-3xl font-semibold text-white light:text-slate-950">Free for public repositories.</p>
              <p>Map public GitHub repositories with Tree-sitter AST analysis, auto-layout dependency graphs, and impact analysis.</p>
              <button
                className={primary}
                onClick={() => {
                  setModal(null);
                  setScreen('workspace');
                }}
              >
                Open workspace
              </button>
            </>
          ) : (
            <>
              <p>Connect a GitHub token in your environment configuration to index private repositories.</p>
              <button
                className={primary}
                onClick={() => {
                  setModal(null);
                  setScreen('workspace');
                }}
              >
                Continue to workspace
              </button>
            </>
          )}
        </div>
      )}
    </Modal>
  );
}
