import { useEffect, useRef } from 'react';
import { ChatCitation } from '../api/client';
import { Message } from '../data/sample';
import { button, glass } from '../styles/tokens';
import { ChatMarkdown } from './ChatMarkdown';
import { Icon } from './Icon';

interface ChatPanelProps {
  messages: Message[];
  thinking: boolean;
  input: string;
  setInput: (val: string) => void;
  ask: (text: string) => void;
  onSelectCitation: (citation: ChatCitation) => void;
  setChatOpen: (open: boolean) => void;
}

/** Conversation panel. Opens when the user asks something from the Ask bar. */
export function ChatPanel({ messages, thinking, input, setInput, ask, onSelectCitation, setChatOpen }: ChatPanelProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const last = messages[messages.length - 1];

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, last?.text, thinking]);

  return (
    <aside className="flex min-h-0 w-[min(400px,100%)] shrink-0 flex-col border-l border-white/[0.09] light:border-slate-900/10 bg-white/[0.025] max-md:absolute max-md:inset-y-0 max-md:right-0 max-md:z-30 max-md:backdrop-blur-2xl">
      <div className="flex h-14 shrink-0 items-center gap-3 border-b border-white/[0.07] light:border-slate-900/10 px-4">
        <Icon name="spark" className="h-5 w-5 text-violet-300 light:text-violet-700" />
        <h2 className="font-medium">Ask Atlas</h2>
        <button className={`${button} ml-auto`} aria-label="Close chat" onClick={() => setChatOpen(false)}>
          <Icon name="close" />
        </button>
      </div>

      <div ref={scrollRef} className="min-h-0 flex-1 space-y-5 overflow-y-auto p-4">
        {messages.map((m, i) =>
          m.role === 'user' ? (
            <div key={i} className="ml-8 rounded-2xl rounded-br-md bg-violet-400/15 px-3.5 py-2.5 text-sm leading-6">
              {m.text}
            </div>
          ) : (
            <div key={i} className="text-sm leading-6 text-[var(--atlas-body)]">
              {m.text ? <ChatMarkdown text={m.text} onCite={onSelectCitation} /> : null}
              {m.citations && m.citations.length > 0 && (
                <details className="mt-3 rounded-xl border border-white/10 light:border-slate-900/10 px-3 py-2">
                  <summary className="cursor-pointer text-xs text-[var(--atlas-muted)]">Sources ({m.citations.length})</summary>
                  <div className="mt-2 flex flex-col gap-1">
                    {m.citations.map((c, ci) => (
                      <button
                        key={`${c.file}-${c.start_line}-${ci}`}
                        onClick={() => onSelectCitation(c)}
                        className="truncate rounded-lg px-2 py-1 text-left font-mono text-xs text-violet-200 transition hover:bg-violet-400/15 light:text-violet-800"
                      >
                        {c.file}:{c.start_line}
                        {c.end_line && c.end_line !== c.start_line ? `-${c.end_line}` : ''}
                      </button>
                    ))}
                  </div>
                </details>
              )}
            </div>
          ),
        )}
        {thinking && <div className="motion-safe:animate-pulse text-sm text-violet-300 light:text-violet-700">Reading the code…</div>}
      </div>

      <form
        onSubmit={e => {
          e.preventDefault();
          ask(input);
        }}
        className={`${glass} m-3 flex items-center gap-2 rounded-2xl p-2 pl-3`}
      >
        <input
          id="chat-input"
          aria-label="Ask a follow-up question"
          value={input}
          onChange={e => setInput(e.target.value)}
          placeholder="Ask a follow-up…"
          className="min-h-10 flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--atlas-muted)]"
        />
        <button aria-label="Send" disabled={!input.trim() || thinking} className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-200 to-violet-400 text-slate-950 transition active:scale-95 disabled:opacity-40">
          <Icon name="arrow" />
        </button>
      </form>
    </aside>
  );
}
