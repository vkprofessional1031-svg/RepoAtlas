import { ReactNode, useEffect, useState } from 'react';
import { OnboardingData } from '../api/client';
import { button, glass, primary } from '../styles/tokens';
import { Icon } from './Icon';

interface StartHerePanelProps {
  repoName: string;
  data: OnboardingData | null;
  loading: boolean;
  error: string;
  load: () => void;
  close: () => void;
  startTour: () => void;
  openFilePreview: (path: string) => void;
}

const DONE_KEY = (repo: string) => `repoatlas.firstday.${repo}`;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-6">
      <h3 className="mb-2 text-xs tracking-widest text-[var(--atlas-muted)]">{title}</h3>
      {children}
    </section>
  );
}

/** "Start here": what this project is, a guided tour, and a first-day checklist. */
export function StartHerePanel({ repoName, data, loading, error, load, close, startTour, openFilePreview }: StartHerePanelProps) {
  const [done, setDone] = useState<Record<string, boolean>>({});
  const [copied, setCopied] = useState<string | null>(null);

  useEffect(() => {
    load();
    try {
      setDone(JSON.parse(window.localStorage.getItem(DONE_KEY(repoName)) || '{}'));
    } catch {
      setDone({});
    }
  }, [repoName]);

  function toggle(key: string) {
    const next = { ...done, [key]: !done[key] };
    setDone(next);
    try {
      window.localStorage.setItem(DONE_KEY(repoName), JSON.stringify(next));
    } catch {
      /* progress just isn't remembered */
    }
  }

  const checklist = data ? [...data.setup.map((s, i) => `setup-${i}`), ...data.read_first.map(r => `read-${r.path}`)] : [];
  const completed = checklist.filter(k => done[k]).length;

  return (
    <aside className="w-[min(380px,100%)] shrink-0 overflow-y-auto border-r border-white/[0.08] light:border-slate-900/10 bg-white/[0.02] p-5 max-md:absolute max-md:inset-y-0 max-md:left-0 max-md:z-30 max-md:backdrop-blur-2xl">
      <div className="flex items-center gap-2">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-200 to-violet-400 text-slate-950">
          <Icon name="map" className="h-4 w-4" />
        </span>
        <h2 className="text-lg font-semibold">Start here</h2>
        <button className={`${button} ml-auto`} aria-label="Close" onClick={close}>
          <Icon name="close" />
        </button>
      </div>

      {loading && (
        <div className="mt-8 space-y-3">
          <p className="motion-safe:animate-pulse text-sm text-violet-300 light:text-violet-700">Preparing your onboarding guide…</p>
          <p className="text-xs text-[var(--atlas-muted)]">The first time takes about a minute while the AI reads the project. After that it opens instantly.</p>
        </div>
      )}
      {error && !loading && (
        <div className="mt-6 rounded-xl border border-red-300/30 p-3 text-sm">
          {error}
          <button className={`${button} mt-2 block text-violet-300`} onClick={load}>
            Try again
          </button>
        </div>
      )}

      {data && (
        <>
          <p className="mt-4 text-sm leading-6 text-[var(--atlas-body)]">{data.overview}</p>

          <button onClick={startTour} className={`${glass} mt-5 flex w-full items-center gap-3 rounded-2xl p-4 text-left transition hover:-translate-y-0.5 hover:border-violet-300/40`}>
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-400/15 text-violet-200 light:text-violet-800">
              <Icon name="arrow" className="h-5 w-5" />
            </span>
            <span className="flex-1">
              <span className="block font-medium">Take the guided tour</span>
              <span className="block text-xs text-[var(--atlas-muted)]">
                {data.tour.length} stops · about {Math.max(1, Math.round(data.tour.length * 0.4))} min
              </span>
            </span>
            <span className={`${primary} flex items-center px-3 text-xs`}>Start</span>
          </button>

          {checklist.length > 0 && (
            <div className="mt-6">
              <div className="flex items-center justify-between text-xs text-[var(--atlas-muted)]">
                <span>YOUR FIRST DAY</span>
                <span>
                  {completed}/{checklist.length} done
                </span>
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10 light:bg-slate-900/10">
                <div className="h-full rounded-full bg-gradient-to-r from-cyan-300 to-violet-400 transition-all" style={{ width: `${(completed / checklist.length) * 100}%` }} />
              </div>
            </div>
          )}

          {data.setup.length > 0 && (
            <Section title={`1 · RUN IT LOCALLY (from ${data.setup[0].source_file})`}>
              <ol className="space-y-1.5">
                {data.setup.map((s, i) => {
                  const key = `setup-${i}`;
                  return (
                    <li key={key} className="flex items-start gap-2">
                      <input type="checkbox" checked={!!done[key]} onChange={() => toggle(key)} aria-label={`Mark step ${i + 1} done`} className="mt-2 h-4 w-4 accent-violet-400" />
                      <div className="min-w-0 flex-1">
                        {s.command ? (
                          <button
                            title="Copy command"
                            onClick={() => {
                              navigator.clipboard?.writeText(s.command).catch(() => undefined);
                              setCopied(key);
                              window.setTimeout(() => setCopied(null), 1200);
                            }}
                            className="flex w-full items-center gap-2 rounded-lg bg-black/25 px-2.5 py-1.5 text-left font-mono text-xs light:bg-slate-900/5"
                          >
                            <span className="flex-1 break-all">{s.command}</span>
                            <span className="shrink-0 text-[10px] text-[var(--atlas-muted)]">{copied === key ? 'Copied' : 'Copy'}</span>
                          </button>
                        ) : null}
                        {s.why && <p className={`text-xs text-[var(--atlas-muted)] ${s.command ? 'mt-1' : 'pt-1.5'}`}>{s.why}</p>}
                      </div>
                    </li>
                  );
                })}
              </ol>
            </Section>
          )}

          {data.read_first.length > 0 && (
            <Section title="2 · READ THESE FIRST">
              <ul className="space-y-1">
                {data.read_first.map(r => {
                  const key = `read-${r.path}`;
                  return (
                    <li key={key} className="flex items-start gap-2">
                      <input type="checkbox" checked={!!done[key]} onChange={() => toggle(key)} aria-label={`Mark ${r.path} read`} className="mt-2.5 h-4 w-4 accent-violet-400" />
                      <button
                        className="flex-1 rounded-lg px-2 py-1.5 text-left transition hover:bg-white/5 light:hover:bg-slate-900/5"
                        onClick={() => {
                          openFilePreview(r.path);
                          if (!done[key]) toggle(key);
                        }}
                      >
                        <span className="block font-mono text-xs text-violet-200 light:text-violet-800">{r.path}</span>
                        <span className="block text-xs text-[var(--atlas-muted)]">{r.reason}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </Section>
          )}

          {data.glossary.length > 0 && (
            <Section title="3 · WORDS YOU'LL HEAR">
              <dl className="space-y-2">
                {data.glossary.map(g => (
                  <div key={g.term} className="rounded-lg border border-white/10 px-3 py-2 light:border-slate-900/10">
                    <dt className="text-sm font-medium">{g.term}</dt>
                    <dd className="text-xs leading-5 text-[var(--atlas-muted)]">{g.meaning}</dd>
                  </div>
                ))}
              </dl>
            </Section>
          )}
        </>
      )}
    </aside>
  );
}
