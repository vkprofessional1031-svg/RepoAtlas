import { button, contentGlass, primary } from '../styles/tokens';
import { Icon } from './Icon';

interface EmptyStateProps {
  repo: string;
  setRepo: (r: string) => void;
  startMappingRepository: (url?: string) => void;
  loadSampleWorkspace: () => void;
}

export function EmptyState({ repo, setRepo, startMappingRepository, loadSampleWorkspace }: EmptyStateProps) {
  return (
    <main className="relative flex min-h-0 flex-1 items-center justify-center overflow-y-auto p-6">
      <div className={`${contentGlass} w-full max-w-xl rounded-3xl p-7 text-center`}>
        <span className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-400/10 text-violet-200 light:text-violet-800">
          <Icon name="map" className="h-7 w-7" />
        </span>
        <h1 className="text-2xl font-semibold tracking-tight">No repository mapped yet</h1>
        <p className="mt-3 text-sm text-[var(--atlas-muted)]">Enter a public GitHub repository URL to build its architecture map.</p>
        <form
          onSubmit={e => {
            e.preventDefault();
            startMappingRepository();
          }}
          className="mt-6 flex flex-wrap gap-2"
        >
          <input
            aria-label="Repository URL"
            type="url"
            required
            value={repo}
            onChange={e => setRepo(e.target.value)}
            placeholder="https://github.com/owner/repo"
            className="min-h-11 min-w-0 flex-1 rounded-xl border border-white/20 light:border-slate-900/10 bg-white/5 px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
          />
          <button className={primary}>Map it</button>
        </form>
        <div className="mt-4 flex flex-wrap justify-center gap-2">
          {['tiangolo/full-stack-fastapi-template', 'shadcn-ui/taxonomy', 'encode/starlette', 't3-oss/create-t3-turbo'].map(r => (
            <button key={r} className={`${button} border border-white/15 light:border-slate-900/10 font-mono text-xs`} onClick={() => setRepo(`https://github.com/${r}`)}>
              {r}
            </button>
          ))}
          <button className={`${button} border border-cyan-300/25 font-mono text-xs text-cyan-200 light:text-cyan-800`} onClick={loadSampleWorkspace}>
            Try sample
          </button>
        </div>
      </div>
    </main>
  );
}
