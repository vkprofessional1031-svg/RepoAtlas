import React from 'react';
import { button, glass, primary } from '../styles/tokens';
import { Icon, IconName } from './Icon';

interface LandingProps {
  repo: string;
  setRepo: (r: string) => void;
  startMappingRepository: (url?: string) => void;
  loadSampleWorkspace: () => void;
  previewMap: React.ReactNode;
}

export function Landing({ repo, setRepo, startMappingRepository, loadSampleWorkspace, previewMap }: LandingProps) {
  return (
    <main className="relative mx-auto max-w-6xl px-6 pb-14 pt-20 text-center">
      <h1 className="mx-auto mt-7 max-w-4xl text-5xl font-semibold leading-[1.1] tracking-[-.05em] md:text-7xl">
        See your codebase
        <br />
        <span className="bg-gradient-to-r from-cyan-200 via-indigo-200 to-violet-300 light:from-cyan-800 light:via-indigo-700 light:to-violet-800 bg-clip-text text-transparent">
          from above.
        </span>
      </h1>
      <p className="mt-6 text-lg text-[var(--atlas-muted)]">
        Map, understand, and change any codebase.
        <br />
        Turn a GitHub repository into a living architecture map you can talk to.
      </p>
      <form
        onSubmit={e => {
          e.preventDefault();
          startMappingRepository();
        }}
        className={`${glass} mx-auto mt-9 flex max-w-2xl flex-wrap gap-3 rounded-2xl p-3`}
      >
        <div className="flex min-w-0 flex-1 items-center gap-3 pl-2">
          <Icon name="branch" />
          <input
            aria-label="GitHub repository URL"
            required
            type="url"
            value={repo}
            onChange={e => setRepo(e.target.value)}
            className="min-h-11 w-full min-w-0 bg-transparent text-sm outline-none"
            placeholder="Paste a GitHub repo URL…"
          />
        </div>
        <button className={`${primary} flex items-center gap-3`}>
          Map it
          <Icon name="arrow" />
        </button>
      </form>
      <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-sm text-[var(--atlas-muted)]">
        <span>Try a repository</span>
        {['tiangolo/full-stack-fastapi-template', 'shadcn-ui/taxonomy', 'encode/starlette', 't3-oss/create-t3-turbo'].map(r => (
          <button key={r} className={`${button} min-h-11 rounded-full border border-white/10 light:border-slate-900/10`} onClick={() => setRepo(`https://github.com/${r}`)}>
            {r}
          </button>
        ))}
      </div>
      <button className="mt-6 min-h-11 text-sm text-cyan-200 light:text-cyan-800 hover:underline" onClick={loadSampleWorkspace}>
        Try sample →
      </button>
      <div className={`${glass} relative mx-auto mt-10 h-80 overflow-hidden rounded-3xl`}>
        <div className="absolute left-1/2 top-[-40px] -translate-x-1/2">{previewMap}</div>
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-[var(--atlas-bg)] to-transparent" />
      </div>
      <div className="mt-5 grid gap-4 text-left md:grid-cols-4">
        {[
          ['map', 'Code-level Map', 'The whole system, down to the file.'],
          ['chat', 'Chat on Diagram', 'Answers grounded in your code.'],
          ['activity', 'Impact Analysis', 'Know the ripple before the change.'],
          ['clock', 'Live Updates', 'A map that moves with your code.'],
        ].map(([icon, title, text]) => (
          <div key={title} className={`${glass} rounded-2xl p-5 transition hover:border-violet-300/30`}>
            <Icon name={icon as IconName} className="mb-4 h-6 w-6 text-violet-200 light:text-violet-800" />
            <h3 className="font-medium">{title}</h3>
            <p className="mt-2 text-sm leading-6 text-[var(--atlas-muted)]">{text}</p>
          </div>
        ))}
      </div>
    </main>
  );
}
