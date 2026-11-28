import React from 'react';
import { ChatCitation } from '../api/client';

// Matches **bold**, `code`, and [path/to/file.ext:12] or [path/to/file.ext:12-34] citations
const TOKEN_RE = /(\*\*[^*\n]+\*\*|`[^`\n]+`|\[(?:[^\s\[\]]|\[[^\]\s]*\])+?\.[A-Za-z0-9]+:\d+(?:-\d+)?\])/g;
const CITE_RE = /^\[(.+\.[A-Za-z0-9]+):(\d+)(?:-(\d+))?\]$/;

function renderInline(text: string, onCite: (c: ChatCitation) => void, keyBase: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  let last = 0;
  let i = 0;
  for (const m of text.matchAll(TOKEN_RE)) {
    const tok = m[0];
    const idx = m.index ?? 0;
    if (idx > last) out.push(text.slice(last, idx));
    const k = `${keyBase}-${i++}`;
    const cite = tok.match(CITE_RE);
    if (tok.startsWith('**')) {
      out.push(<strong key={k} className="font-semibold text-[var(--atlas-text)]">{tok.slice(2, -2)}</strong>);
    } else if (tok.startsWith('`')) {
      out.push(<code key={k} className="rounded bg-white/10 px-1 py-0.5 font-mono text-[0.85em] light:bg-slate-900/10">{tok.slice(1, -1)}</code>);
    } else if (cite) {
      const start = Number(cite[2]);
      const end = cite[3] ? Number(cite[3]) : start;
      out.push(
        <button
          key={k}
          onClick={() => onCite({ file: cite[1], start_line: start, end_line: end, node_id: null })}
          className="mx-0.5 rounded bg-violet-400/15 px-1 font-mono text-[0.8em] text-violet-200 hover:bg-violet-400/25 light:text-violet-800"
        >
          {cite[1].split('/').pop()}:{cite[2]}{cite[3] ? `-${cite[3]}` : ''}
        </button>,
      );
    } else {
      out.push(tok);
    }
    last = idx + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Lightweight markdown for chat answers: headings, lists, bold, inline code and clickable citations. */
export function ChatMarkdown({ text, onCite }: { text: string; onCite: (c: ChatCitation) => void }) {
  const lines = text.split('\n');
  return (
    <div className="space-y-1.5">
      {lines.map((raw, li) => {
        const line = raw.trimEnd();
        if (!line.trim()) return <div key={li} className="h-1" />;
        const heading = line.match(/^#{1,4}\s+(.*)$/);
        if (heading) {
          return <p key={li} className="mt-2 font-semibold text-[var(--atlas-text)]">{renderInline(heading[1], onCite, `h${li}`)}</p>;
        }
        const list = line.match(/^(\s*)(\d+\.|[-*•])\s+(.*)$/);
        if (list) {
          const indent = Math.min(3, Math.floor(list[1].length / 2));
          return (
            <div key={li} className="flex gap-2" style={{ paddingLeft: indent * 14 }}>
              <span className="shrink-0 text-[var(--atlas-muted)]">{/\d/.test(list[2]) ? list[2] : '•'}</span>
              <span>{renderInline(list[3], onCite, `l${li}`)}</span>
            </div>
          );
        }
        return <p key={li}>{renderInline(line, onCite, `p${li}`)}</p>;
      })}
    </div>
  );
}
