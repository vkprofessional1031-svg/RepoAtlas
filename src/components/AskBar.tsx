import { useState } from 'react';
import { glass } from '../styles/tokens';
import { Icon } from './Icon';

interface AskBarProps {
  suggestions: string[];
  ask: (text: string) => void;
  thinking: boolean;
}

/** Floating "ask anything" bar with starter questions — the main way beginners interact. */
export function AskBar({ suggestions, ask, thinking }: AskBarProps) {
  const [text, setText] = useState('');
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-6 z-20 flex flex-col items-center gap-3 px-4">
      <div className="pointer-events-auto flex max-w-2xl flex-wrap justify-center gap-2">
        {suggestions.map(q => (
          <button
            key={q}
            onClick={() => ask(q)}
            className={`${glass} rounded-full px-3.5 py-2 text-xs text-[var(--atlas-body)] transition hover:-translate-y-0.5 hover:border-violet-300/40`}
          >
            {q}
          </button>
        ))}
      </div>
      <form
        onSubmit={e => {
          e.preventDefault();
          if (!text.trim() || thinking) return;
          ask(text);
          setText('');
        }}
        className={`${glass} pointer-events-auto flex w-full max-w-2xl items-center gap-2 rounded-2xl p-2 pl-4 shadow-2xl`}
      >
        <Icon name="spark" className="h-5 w-5 text-violet-300 light:text-violet-700" />
        <input
          id="ask-bar-input"
          value={text}
          onChange={e => setText(e.target.value)}
          placeholder="Ask anything about this code…"
          aria-label="Ask a question about this repository"
          className="min-h-11 flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--atlas-muted)]"
        />
        <button
          aria-label="Ask"
          disabled={!text.trim() || thinking}
          className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-200 to-violet-400 text-slate-950 transition active:scale-95 disabled:opacity-40"
        >
          <Icon name="arrow" />
        </button>
      </form>
    </div>
  );
}
