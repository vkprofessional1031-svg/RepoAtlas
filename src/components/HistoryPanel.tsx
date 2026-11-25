import { historyDiffs } from '../data/sample';
import { button, contentGlass } from '../styles/tokens';
import { Icon } from './Icon';

interface HistoryPanelProps {
  commit: number;
  setCommit: (c: number) => void;
  setTimeline: (t: boolean) => void;
  setDetail: (d: boolean) => void;
}

export function HistoryPanel({ commit, setCommit, setTimeline, setDetail }: HistoryPanelProps) {
  return (
    <section className={`${contentGlass} relative z-10 max-h-[30vh] shrink-0 overflow-y-auto border-x-0 px-5 py-3`}>
      <div className="mb-2 flex items-center justify-between">
        <h2 className="flex items-center gap-2 font-medium">
          <Icon name="clock" />
          Architecture over time
        </h2>
        <button
          className={button}
          aria-label="Close history"
          onClick={() => {
            setTimeline(false);
            setCommit(0);
          }}
        >
          <Icon name="close" />
        </button>
      </div>
      <div className="grid min-w-[720px] grid-cols-4 gap-3">
        {['Optimize product caching', 'Add order queue worker', 'Integrate Stripe payments', 'Extract auth service'].map((c, i) => (
          <button
            aria-pressed={commit === i}
            key={c}
            className={`${button} border p-3 text-left ${commit === i ? 'border-violet-300/50 bg-violet-300/10' : 'border-white/10 light:border-slate-900/10'}`}
            onClick={() => {
              setCommit(i);
              setDetail(false);
            }}
          >
            <p className="mb-2 font-mono text-xs text-violet-200 light:text-violet-800">
              {['a82f1c9', 'b71e2d4', 'c23a8f1', 'e19d3b2'][i]} · {i === 0 ? 'Latest' : `${i + 1} days ago`}
            </p>
            <p className="text-sm">{c}</p>
            <p className="mt-2 text-xs text-[var(--atlas-muted)]">
              {i === 0
                ? 'Current map · no diff'
                : Object.values(historyDiffs[i]).map((status, j) => (
                    <span
                      key={j}
                      className={
                        status === 'added'
                          ? 'mr-2 text-emerald-300 light:text-emerald-800'
                          : status === 'removed'
                            ? 'mr-2 text-red-300 light:text-red-800'
                            : 'mr-2 text-amber-200 light:text-amber-800'
                      }
                    >
                      {status}
                    </span>
                  ))}
            </p>
          </button>
        ))}
      </div>
    </section>
  );
}
