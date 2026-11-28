import { ChatCitation } from '../api/client';
import { GraphNode, Message } from '../data/sample';
import { button, glass } from '../styles/tokens';
import { ChatMarkdown } from './ChatMarkdown';
import { Icon, IconName } from './Icon';

interface ChatPanelProps {
  repoName: string;
  branch: string;
  nodes: GraphNode[];
  totalFiles: number;
  messages: Message[];
  thinking: boolean;
  input: string;
  setInput: (val: string) => void;
  ask: (text: string) => void;
  onSelectCitation: (citation: ChatCitation) => void;
  setChatOpen: (open: boolean) => void;
}

function buildSuggestedPrompts(nodes: GraphNode[]): string[] {
  if (!nodes.length) {
    return ['Explain the request flow', 'What are the core components?', 'How are modules connected?'];
  }
  const hasAuth = nodes.some(n => /auth|security|session|login/i.test(`${n.name} ${n.label} ${n.id}`));
  const dbNode = nodes.find(n => n.id.includes('db') || n.label.includes('DATABASE') || n.label.includes('DATA'));
  const apiNode = nodes.find(n => n.label.includes('API') || n.id.includes('api'));
  const feNode = nodes.find(n => n.label.includes('FRONTEND'));

  const p1 = hasAuth
    ? 'Explain the login flow'
    : feNode && apiNode
      ? `How does ${feNode.name} talk to ${apiNode.name}?`
      : `Explain the flow through ${nodes[0].name}`;

  const p2 = dbNode
    ? `What depends on ${dbNode.name}?`
    : `What depends on ${nodes[nodes.length - 1].name}?`;

  const p3 = apiNode
    ? `How are routes handled in ${apiNode.name}?`
    : `How is ${nodes[Math.min(1, nodes.length - 1)].name} structured?`;

  return [p1, p2, p3];
}

export function ChatPanel({
  repoName,
  branch,
  nodes,
  totalFiles,
  messages,
  thinking,
  input,
  setInput,
  ask,
  onSelectCitation,
  setChatOpen,
}: ChatPanelProps) {
  const suggestions = buildSuggestedPrompts(nodes);

  return (
    <aside className="flex min-h-0 w-[310px] shrink-0 flex-col border-l border-white/[0.09] light:border-slate-900/10 bg-white/[0.025] max-md:absolute max-md:inset-y-0 max-md:right-0 max-md:z-30 max-md:w-[min(370px,100%)] max-md:backdrop-blur-2xl xl:w-[330px]">
      <div className="flex h-[60px] shrink-0 items-center gap-3 border-b border-white/[0.07] light:border-slate-900/10 px-5">
        <span className="flex h-8 w-8 items-center justify-center rounded-xl border border-violet-300/25 bg-violet-400/10 text-violet-200 light:text-violet-800">
          <Icon name="spark" />
        </span>
        <h2 className="font-medium">Ask Atlas</h2>
        <span className="rounded-full border border-white/10 light:border-slate-900/10 px-2 py-1 text-xs text-[var(--atlas-muted)]">Code-aware</span>
        <button className={`${button} ml-auto`} aria-label="Close chat" onClick={() => setChatOpen(false)}>
          <Icon name="close" />
        </button>
      </div>
      <div className="flex min-h-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto p-5">
          <div className="mb-5 flex items-center gap-2 text-xs text-[var(--atlas-muted)]">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
            <span className="truncate">Connected to {repoName}</span> <span className="ml-auto">{branch}</span>
          </div>
          <div className={`${glass} rounded-2xl p-4`}>
            <span className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-300/15 to-violet-400/15 text-violet-200 light:text-violet-800">
              <Icon name="spark" className="h-6 w-6" />
            </span>
            <h3 className="text-lg font-medium tracking-tight">Ask your codebase.</h3>
            <p className="mt-3 text-sm leading-6 text-[var(--atlas-muted)]">
              I’ve mapped <span className="text-[var(--atlas-text)]">{repoName.split('/')[1] || repoName}</span> — {nodes.length} components, {totalFiles} files, and all the connections in between.
            </p>
            <p className="mt-3 text-sm leading-6 text-[var(--atlas-muted)]">Answers grounded in your code.</p>
          </div>
          <p className="mb-3 mt-6 text-xs tracking-widest text-[var(--atlas-muted)]">A GOOD PLACE TO START</p>
          <div className="space-y-2">
            {suggestions.map((p, i) => (
              <button
                key={p}
                className={`${button} flex w-full items-center gap-3 border border-white/10 light:border-slate-900/10 bg-white/[0.02] py-3 text-left text-sm text-[var(--atlas-body)] hover:border-violet-300/30`}
                onClick={() => ask(p)}
              >
                <Icon name={(['branch', 'layers', 'code'] as IconName[])[i % 3]} className="h-4 w-4 text-violet-200 light:text-violet-800" />
                <span className="flex-1">{p}</span>
                <Icon name="arrow" className="h-3 w-3 text-[var(--atlas-muted)]" />
              </button>
            ))}
          </div>
          {messages.map((m, i) => (
            <div key={i} className={`mt-5 rounded-2xl p-3 text-sm leading-6 ${m.role === 'user' ? 'border border-violet-300/15 bg-violet-400/10' : 'bg-white/[0.025]'}`}>
              <p className="mb-2 text-xs font-medium text-violet-200 light:text-violet-800">{m.role === 'user' ? 'YOU' : '✧ ATLAS'}</p>
              {m.role === 'atlas' ? <ChatMarkdown text={m.text} onCite={onSelectCitation} /> : <div className="whitespace-pre-wrap">{m.text}</div>}
              {m.role === 'atlas' && m.citations && m.citations.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {m.citations.map((c, ci) => {
                    const label = c.end_line && c.end_line !== c.start_line ? `${c.file}:${c.start_line}-${c.end_line}` : `${c.file}:${c.start_line}`;
                    return (
                      <button
                        key={`${label}-${ci}`}
                        onClick={() => onSelectCitation(c)}
                        className="min-h-9 max-w-full break-all rounded-lg bg-violet-400/10 px-2.5 py-1 text-left font-mono text-xs text-violet-200 transition hover:bg-violet-400/20 light:text-violet-800"
                      >
                        {label}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          ))}
          {thinking && <div className="mt-4 motion-safe:animate-pulse text-sm text-violet-200 light:text-violet-800">Tracing the connections…</div>}
        </div>
        <div className="shrink-0 border-t border-white/[0.06] light:border-slate-900/10 p-4">
          <form
            onSubmit={e => {
              e.preventDefault();
              ask(input);
            }}
            className={`${glass} rounded-2xl p-3`}
          >
            <textarea
              id="chat-input"
              aria-label="Ask a question about the codebase"
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  ask(input);
                }
              }}
              placeholder="Ask about your codebase…"
              rows={2}
              className="w-full resize-none bg-transparent text-sm leading-6 outline-none placeholder:text-[var(--atlas-muted)]"
            />
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs text-[var(--atlas-muted)]">
                <Icon name="code" className="h-3 w-3" />
                Repository context
              </span>
              <button className="flex min-h-11 min-w-11 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-200 to-violet-400 text-slate-950 transition active:scale-95" aria-label="Send message">
                <Icon name="arrow" />
              </button>
            </div>
          </form>
          <p className="mt-3 text-center text-xs text-[var(--atlas-muted)]">Local model · qwen2.5-coder</p>
        </div>
      </div>
    </aside>
  );
}
