import { IndexingStage } from '../api/client';
import { button, contentGlass, glass, primary } from '../styles/tokens';
import { Icon } from './Icon';

interface IndexingProps {
  repo: string;
  setRepo: (r: string) => void;
  repoName: string;
  progress: number;
  indexingStage: IndexingStage;
  indexingMessage: string;
  indexedFilesCount: number;
  indexedFunctionsCount: number;
  errorState: { title: string; message: string; code: string } | null;
  setErrorState: (err: { title: string; message: string; code: string } | null) => void;
  startMappingRepository: (url?: string) => void;
  loadSampleWorkspace: () => void;
  setScreen: (s: string) => void;
}

export function Indexing({
  repo,
  setRepo,
  repoName,
  progress,
  indexingStage,
  indexingMessage,
  indexedFilesCount,
  indexedFunctionsCount,
  errorState,
  setErrorState,
  startMappingRepository,
  loadSampleWorkspace,
  setScreen,
}: IndexingProps) {
  const stageOrder: IndexingStage[] = ['cloning', 'parsing', 'graphing', 'embedding', 'skipped', 'done'];
  const currentStageIndex = stageOrder.indexOf(indexingStage);

  return (
    <main className="relative flex min-h-[80vh] items-center justify-center p-6">
      {errorState ? (
        <div className={`${contentGlass} w-full max-w-xl rounded-3xl p-10 text-center`}>
          <span className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border border-red-300/30 bg-red-400/10 text-red-300 light:text-red-800">
            <Icon name="close" className="h-6 w-6" />
          </span>
          <h1 className="text-2xl font-semibold">{errorState.title}</h1>
          <p className="mt-3 text-sm leading-6 text-[var(--atlas-muted)]">{errorState.message}</p>
          <form
            onSubmit={e => {
              e.preventDefault();
              startMappingRepository();
            }}
            className="mt-6 flex flex-wrap gap-2"
          >
            <input
              aria-label="GitHub repository URL"
              type="url"
              required
              value={repo}
              onChange={e => setRepo(e.target.value)}
              placeholder="https://github.com/owner/repo"
              className="min-h-11 min-w-0 flex-1 rounded-xl border border-white/20 light:border-slate-900/10 bg-white/5 px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
            />
            <button type="submit" className={primary}>
              Retry
            </button>
          </form>
          <div className="mt-5 flex items-center justify-center gap-3">
            <button
              className={button}
              onClick={() => {
                setErrorState(null);
                setScreen('landing');
              }}
            >
              Back
            </button>
            <button className={`${button} text-cyan-200 light:text-cyan-800`} onClick={loadSampleWorkspace}>
              Try sample
            </button>
          </div>
        </div>
      ) : (
        <div className={`${glass} w-full max-w-xl rounded-3xl p-10 text-center`}>
          <div className="relative mx-auto mb-6 flex h-28 w-28 items-center justify-center">
            <svg className="absolute inset-0 -rotate-90" viewBox="0 0 100 100">
              <circle cx="50" cy="50" r="45" fill="none" className="stroke-white/10 light:stroke-slate-900/10" strokeWidth="3" />
              <circle cx="50" cy="50" r="45" fill="none" stroke="#a5b4fc" strokeWidth="3" strokeDasharray={`${progress * 2.83} 283`} />
            </svg>
            <span className="font-mono text-2xl">{progress}%</span>
          </div>
          <h1 className="text-2xl font-semibold">Mapping {repoName}</h1>
          <p className="mt-3 text-sm text-[var(--atlas-muted)]">Analyzing repository structure and dependencies</p>
          <div className="my-7 space-y-3 text-left">
            {(['Cloning repository', 'Parsing code', 'Building dependency graph', 'Generating map'] as const).map((s, i) => {
              const done = currentStageIndex > i || indexingStage === 'done' || (i === 3 && indexingStage === 'skipped');
              return (
                <div key={s} className="flex items-center gap-3 text-sm">
                  <span className={`flex h-7 w-7 items-center justify-center rounded-full ${done ? 'bg-emerald-300/10 text-emerald-300 light:text-emerald-800' : 'bg-white/5 text-[var(--atlas-muted)]'}`}>
                    {done ? <Icon name="check" /> : i + 1}
                  </span>
                  {s}
                </div>
              );
            })}
          </div>
          <div className="rounded-xl bg-black/20 p-4 text-left font-mono text-xs leading-7 text-[var(--atlas-muted)]">
            &gt; analyzing {repoName}
            <br />
            &gt; found {indexedFilesCount} files · {indexedFunctionsCount} functions
            <br />
            &gt; {indexingMessage || (progress < 75 ? 'resolving imports and dependencies…' : 'laying out your architecture…')}
          </div>
        </div>
      )}
    </main>
  );
}
