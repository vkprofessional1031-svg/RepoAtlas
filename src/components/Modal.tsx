import React, { useEffect, useRef } from 'react';
import { Icon } from './Icon';
import { button, contentGlass } from '../styles/tokens';

export function Modal({ title, onClose, children, compact = false }: { title: string; onClose: () => void; children: React.ReactNode; compact?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const before = document.activeElement as HTMLElement;
    (ref.current?.querySelector('input') as HTMLElement | null)?.focus();
    if (!ref.current?.contains(document.activeElement)) ref.current?.focus();
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'Tab') {
        const items = ref.current?.querySelectorAll<HTMLElement>('button,input,textarea,[tabindex="0"]');
        if (!items?.length) return;
        const first = items[0], last = items[items.length - 1];
        if (e.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener('keydown', handler);
    return () => { document.removeEventListener('keydown', handler); before?.focus(); };
  }, []);
  return <div className={`fixed inset-0 z-50 flex justify-center bg-black/50 p-4 backdrop-blur-sm ${compact ? 'items-start pt-[20vh]' : 'items-center'}`} onMouseDown={onClose}>
    <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className={`${contentGlass} max-h-[75vh] w-full ${compact ? 'max-w-xl p-4' : 'max-w-3xl p-7'} overflow-y-auto rounded-3xl outline-none`} onMouseDown={e => e.stopPropagation()}>
      <div className="mb-6 flex items-center justify-between"><h2 className="text-xl font-semibold">{title}</h2><button className={button} aria-label="Close dialog" onClick={onClose}><Icon name="close"/></button></div>{children}
    </div>
  </div>;
}
