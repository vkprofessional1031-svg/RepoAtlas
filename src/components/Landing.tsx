import { glass, primary } from '../styles/tokens';
import { Icon, IconName } from './Icon';

interface LandingProps {
  repo: string;
  setRepo: (r: string) => void;
  startMappingRepository: (url?: string) => void;
}

const EXAMPLES = ['tiangolo/full-stack-fastapi-template', 'shadcn-ui/taxonomy', 'encode/starlette'];

const STEPS: [IconName, string, string][] = [
  ['branch', 'Paste a repo', 'Any public GitHub link.'],
  ['map', 'See the map', 'Every part of the code and how they connect.'],
  ['spark', 'Ask anything', 'Plain-English answers that point to the exact lines.'],
];

export function Landing({ repo, setRepo, startMappingRepository }: LandingProps) {
  return (
    <main className="relative mx-auto flex max-w-3xl flex-col items-center px-6 pb-16 pt-24 text-center">
      <h1 className="text-5xl font-semibold leading-[1.08] tracking-[-.04em] md:text-6xl">
        Understand any codebase
        <br />
        <span className="bg-gradient-to-r from-cyan-200 via-indigo-200 to-violet-300 bg-clip-text text-transparent light:from-cyan-800 light:via-indigo-700 light:to-violet-800">
          in minutes.
        </span>
      </h1>
      <p className="mt-5 max-w-xl text-lg text-[var(--atlas-muted)]">Paste a GitHub repo. Get a map of how it works, and ask it questions.</p>

      <form
        onSubmit={e => {
          e.preventDefault();
          startMappingRepository();
        }}
        className={`${glass} mt-9 flex w-full max-w-xl gap-2 rounded-2xl p-2 pl-4`}
      >
        <input
          aria-label="GitHub repository URL"
          required
          type="url"
          value={repo}
          onChange={e => setRepo(e.target.value)}
          className="min-h-11 w-full min-w-0 bg-transparent text-sm outline-none placeholder:text-[var(--atlas-muted)]"
          placeholder="https://github.com/owner/repo"
        />
        <button className={`${primary} flex shrink-0 items-center gap-2 px-5`}>
          Map it
          <Icon name="arrow" />
        </button>
      </form>

      <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-sm text-[var(--atlas-muted)]">
        <span>Try:</span>
        {EXAMPLES.map(r => (
          <button key={r} className="rounded-full border border-white/10 px-3 py-1.5 text-xs transition hover:border-violet-300/40 light:border-slate-900/10" onClick={() => setRepo(`https://github.com/${r}`)}>
            {r.split('/')[1]}
          </button>
        ))}
      </div>

      <ol className="mt-20 grid w-full gap-4 text-left sm:grid-cols-3">
        {STEPS.map(([icon, title, text], i) => (
          <li key={title} className={`${glass} rounded-2xl p-5`}>
            <div className="flex items-center gap-2 text-xs text-[var(--atlas-muted)]">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-violet-400/15 font-semibold text-violet-200 light:text-violet-800">{i + 1}</span>
              <Icon name={icon} className="h-4 w-4" />
            </div>
            <h3 className="mt-3 font-medium">{title}</h3>
            <p className="mt-1 text-sm leading-6 text-[var(--atlas-muted)]">{text}</p>
          </li>
        ))}
      </ol>
    </main>
  );
}
