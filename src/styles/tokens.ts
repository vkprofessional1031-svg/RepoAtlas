import React from 'react';

export const glass = 'border border-white/[0.14] light:border-slate-900/10 bg-white/[0.06] backdrop-blur-2xl light:bg-white/55 light:backdrop-blur-[32px] shadow-[0_8px_32px_#00000015,inset_0_1px_0_#ffffff18]';
export const contentGlass = 'border border-white/[0.14] light:border-slate-900/10 bg-white/[0.10] backdrop-blur-3xl light:bg-white/55 light:backdrop-blur-[32px] shadow-[0_8px_32px_#00000035,inset_0_1px_0_#ffffff20]';
export const button = 'min-h-11 rounded-xl px-3 text-sm transition duration-250 hover:bg-white/10 light:hover:bg-slate-900/10 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300';
export const primary = `${button} bg-gradient-to-r from-cyan-300 to-violet-400 font-semibold text-slate-950 hover:shadow-[0_0_25px_#8b5cf650]`;

export function themeVars(light: boolean): React.CSSProperties {
  return {
    '--atlas-bg': light ? '#eef1f8' : '#070a13',
    '--atlas-text': light ? '#182236' : '#f1f5f9',
    '--atlas-body': light ? '#334155' : '#e2e8f0',
    '--atlas-muted': light ? '#475569' : '#cbd5e1',
  } as React.CSSProperties;
}
