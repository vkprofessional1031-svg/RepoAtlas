import React from 'react';
import { button, glass } from '../styles/tokens';
import { Icon } from './Icon';

interface ZoomControlsProps {
  zoom: number;
  setZoom: React.Dispatch<React.SetStateAction<number>>;
  onFitView: () => void;
}

export function ZoomControls({ zoom, setZoom, onFitView }: ZoomControlsProps) {
  return (
    <div className="absolute bottom-6 left-5 flex items-center gap-3">
      <div className={`${glass} flex items-center rounded-xl p-1`}>
        <button className={button} aria-label="Zoom out" onClick={() => setZoom(z => Math.max(0.4, z - 0.1))}>
          <Icon name="minus" />
        </button>
        <span className="w-12 text-center font-mono text-xs text-[var(--atlas-muted)]">{Math.round(zoom * 100)}%</span>
        <button className={button} aria-label="Zoom in" onClick={() => setZoom(z => Math.min(1.5, z + 0.1))}>
          <Icon name="plus" />
        </button>
        <span className="h-5 border-l border-white/10 light:border-slate-900/10" />
        <button className={button} aria-label="Fit view" onClick={onFitView}>
          <Icon name="fit" />
        </button>
      </div>
      <div className="hidden gap-3 text-xs text-[var(--atlas-muted)] xl:flex">
        <span>
          <span className="text-indigo-200 light:text-indigo-800">●</span> Application
        </span>
        <span>
          <span className="text-cyan-200 light:text-cyan-800">●</span> Infrastructure
        </span>
      </div>
    </div>
  );
}
