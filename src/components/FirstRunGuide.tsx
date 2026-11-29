import { useEffect, useState } from 'react';
import { button, contentGlass, primary } from '../styles/tokens';

const STEPS = [
  { title: 'This is a map of the code', text: 'Each box is one part of the project. Arrows show which part uses which.' },
  { title: 'Hover or click a box', text: 'Hover to light up its connections. Click to get a plain-English summary and its key files.' },
  { title: 'New to this project?', text: 'Press "Start here" (top right) for a guided tour and a first-day checklist. Or ask anything at the bottom.' },
];
const KEY = 'repoatlas.guide.done';

/** Three-step first-run guide. Shown once per browser. */
export function FirstRunGuide() {
  const [step, setStep] = useState<number | null>(null);

  useEffect(() => {
    let done = false;
    try {
      done = window.localStorage.getItem(KEY) === '1';
    } catch {
      done = false;
    }
    if (!done) setStep(0);
  }, []);

  function finish() {
    try {
      window.localStorage.setItem(KEY, '1');
    } catch {
      /* storage unavailable: guide simply shows again next time */
    }
    setStep(null);
  }

  if (step === null) return null;
  const s = STEPS[step];
  return (
    <div role="dialog" aria-label="Quick guide" className={`${contentGlass} absolute left-5 top-5 z-30 w-[min(340px,90%)] rounded-2xl p-5`}>
      <p className="text-xs tracking-widest text-violet-300 light:text-violet-700">
        QUICK GUIDE · {step + 1}/{STEPS.length}
      </p>
      <h3 className="mt-2 text-lg font-semibold">{s.title}</h3>
      <p className="mt-1 text-sm leading-6 text-[var(--atlas-muted)]">{s.text}</p>
      <div className="mt-4 flex items-center justify-between">
        <div className="flex gap-1.5">
          {STEPS.map((_, i) => (
            <span key={i} className={`h-1.5 rounded-full transition-all ${i === step ? 'w-6 bg-violet-300' : 'w-1.5 bg-white/20 light:bg-slate-900/20'}`} />
          ))}
        </div>
        <div className="flex gap-2">
          <button className={`${button} text-[var(--atlas-muted)]`} onClick={finish}>
            Skip
          </button>
          <button className={`${primary} px-4`} onClick={() => (step < STEPS.length - 1 ? setStep(step + 1) : finish())}>
            {step < STEPS.length - 1 ? 'Next' : 'Got it'}
          </button>
        </div>
      </div>
    </div>
  );
}
