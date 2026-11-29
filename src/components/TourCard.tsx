import { useEffect } from 'react';
import { OnboardingTourStop } from '../api/client';
import { button, contentGlass, primary } from '../styles/tokens';
import { Icon } from './Icon';

interface TourCardProps {
  stops: OnboardingTourStop[];
  step: number;
  setStep: (s: number | null) => void;
  nodeName: (id: string) => string;
  focusNode: (id: string) => void;
  openFilePreview: (path: string) => void;
  onFinish: () => void;
}

/** One tour stop at a time: the map moves to the part being explained. */
export function TourCard({ stops, step, setStep, nodeName, focusNode, openFilePreview, onFinish }: TourCardProps) {
  const stop = stops[step];

  useEffect(() => {
    if (stop) focusNode(stop.node_id);
  }, [step]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') setStep(Math.min(stops.length - 1, step + 1));
      if (e.key === 'ArrowLeft') setStep(Math.max(0, step - 1));
      if (e.key === 'Escape') setStep(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [step, stops.length]);

  if (!stop) return null;
  const last = step === stops.length - 1;

  return (
    <div className={`${contentGlass} absolute bottom-6 left-1/2 z-30 w-[min(560px,94%)] -translate-x-1/2 rounded-2xl p-5 shadow-2xl`}>
      <div className="flex items-center gap-3">
        <span className="text-xs tracking-widest text-violet-300 light:text-violet-700">
          STOP {step + 1} OF {stops.length} · {nodeName(stop.node_id).toUpperCase()}
        </span>
        <button className={`${button} ml-auto min-h-8 px-2 text-xs text-[var(--atlas-muted)]`} onClick={() => setStep(null)}>
          Exit tour
        </button>
      </div>
      <div className="mt-2 h-1 overflow-hidden rounded-full bg-white/10 light:bg-slate-900/10">
        <div className="h-full rounded-full bg-gradient-to-r from-cyan-300 to-violet-400 transition-all duration-300" style={{ width: `${((step + 1) / stops.length) * 100}%` }} />
      </div>
      <h3 className="mt-4 text-xl font-semibold">{stop.title}</h3>
      <p className="mt-2 text-sm leading-6 text-[var(--atlas-body)]">{stop.explanation}</p>
      {stop.files.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {stop.files.map(f => (
            <button key={f} onClick={() => openFilePreview(f)} className="flex items-center gap-1.5 rounded-lg bg-violet-400/10 px-2.5 py-1 font-mono text-xs text-violet-200 transition hover:bg-violet-400/20 light:text-violet-800">
              <Icon name="code" className="h-3.5 w-3.5" />
              {f}
            </button>
          ))}
        </div>
      )}
      <div className="mt-5 flex items-center justify-between">
        <button className={`${button} border border-white/15 light:border-slate-900/10`} disabled={step === 0} onClick={() => setStep(step - 1)}>
          Back
        </button>
        <span className="text-xs text-[var(--atlas-muted)]">← → keys work too</span>
        <button className={`${primary} px-5`} onClick={() => (last ? onFinish() : setStep(step + 1))}>
          {last ? 'Finish' : 'Next'}
        </button>
      </div>
    </div>
  );
}
