import { useState } from 'react';
import { Icon } from './Icon';
import { Modal } from './Modal';
import { button } from '../styles/tokens';

export function CommandPalette({ onClose, items }: { onClose: () => void; items: { title: string; sub: string; group: string; run: () => void }[] }) {
  const [query, setQuery] = useState('');
  const [index, setIndex] = useState(0);
  const list = items.filter(x => `${x.title} ${x.sub}`.toLowerCase().includes(query.toLowerCase()));
  const run = (i: number) => { list[i]?.run(); onClose(); };
  return <Modal title="Search RepoAtlas" compact onClose={onClose}>
    <div onKeyDown={e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        const next = list.length ? (index + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length : 0;
        setIndex(next);
        document.getElementById(`command-${next}`)?.scrollIntoView({ block: 'nearest' });
      }
      if (e.key === 'Enter' && list.length) { e.preventDefault(); run(index); }
    }}>
      <div className="flex items-center gap-3 rounded-xl border border-white/[0.14] light:border-slate-900/10 px-3"><Icon name="search"/><input role="combobox" aria-expanded="true" aria-controls="command-results" aria-activedescendant={list.length ? `command-${index}` : undefined} aria-label="Search components, files and actions" value={query} onChange={e => { setQuery(e.target.value); setIndex(0); }} placeholder="Components, files, actions…" className="min-h-11 w-full bg-transparent text-sm outline-none"/></div>
      <div id="command-results" role="listbox" className="mt-3 max-h-[35vh] overflow-y-auto">
        {['Components', 'Files', 'Actions'].map(group => <div key={group}>{list.some(x => x.group === group) && <p className="px-3 pb-1 pt-3 text-xs tracking-widest text-[var(--atlas-muted)]">{group.toUpperCase()}</p>}{list.filter(x => x.group === group).map(x => { const i = list.indexOf(x); return <button key={`${group}-${x.title}-${x.sub}`} id={`command-${i}`} role="option" aria-selected={i === index} className={`${button} flex w-full items-center justify-between gap-3 text-left ${i === index ? 'bg-violet-300/15 text-white light:text-slate-950' : 'text-[var(--atlas-body)]'}`} onMouseEnter={() => setIndex(i)} onClick={() => run(i)}><span className="truncate">{x.title}</span><span className="truncate font-mono text-xs text-[var(--atlas-muted)]">{x.sub}</span></button>; })}</div>)}
        {!list.length && <p className="p-5 text-sm text-[var(--atlas-muted)]">No results found.</p>}
      </div><div className="mt-3 flex gap-4 border-t border-white/10 light:border-slate-900/10 pt-3 text-xs text-[var(--atlas-muted)]"><span>↑ ↓ Navigate</span><span>↵ Open</span><span className="ml-auto">Esc Close</span></div>
    </div>
  </Modal>;
}
