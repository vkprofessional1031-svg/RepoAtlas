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
    <div className="absolute bottom-6 right-5 z-10">
      <div className={`${glass} flex flex-col items-center rounded-xl p-1`}>
        <button className={button} aria-label="Zoom out" onClick={() => setZoom(z => Math.max(0.4, z - 0.1))}>
          <Icon name="minus" />
        </button>
        <button className={button} aria-label="Zoom in" onClick={() => setZoom(z => Math.min(1.5, z + 0.1))}>
          <Icon name="plus" />
        </button>
        <span className="w-5 border-t border-white/10 light:border-slate-900/10" />
        <button className={button} aria-label="Fit view" onClick={onFitView}>
          <Icon name="fit" />
        </button>
      </div>
    </div>
  );
}
