import { GraphNode } from '../data/sample';
import { button, glass } from '../styles/tokens';
import { Icon } from './Icon';

interface ImpactPanelProps {
  active: GraphNode | undefined;
  nodes: GraphNode[];
  affected: GraphNode[];
  topFiles: (id: string) => string[];
  riskColor: (id: string) => string;
  setMode: (m: string) => void;
}

export function ImpactPanel({ active, nodes, affected, topFiles, riskColor, setMode }: ImpactPanelProps) {
  return (
    <div className={`${glass} absolute left-5 top-36 z-10 max-h-[60%] max-w-[300px] overflow-y-auto rounded-2xl p-4`}>
      <div className="flex items-center gap-2 text-sm font-medium text-amber-200 light:text-amber-800">
        <Icon name="activity" />
        Impact analysis
      </div>
      <p className="mt-3 text-sm leading-6">
        Changing {active?.name || nodes[0]?.name} affects <b>{affected.reduce((sum, n) => sum + topFiles(n.id).length, 0)} key files</b> across{' '}
        <b>{affected.length} components</b>.
      </p>
      <p className="mt-2 text-xs text-[var(--atlas-muted)]">Red: direct · Amber: second level · Green: safe</p>
      <div className="mt-3 space-y-2 font-mono text-xs text-[var(--atlas-muted)]">
        {affected.map(n => (
          <p key={n.id} style={{ color: riskColor(n.id) }}>
            ● {n.path ? `${n.path}/${topFiles(n.id)[0]}` : n.memberFiles?.[0] || n.evidence?.[0] || topFiles(n.id)[0]}
          </p>
        ))}
      </div>
      <button className={`${button} mt-2 text-violet-200 light:text-violet-800`} onClick={() => setMode('Explore')}>
        Exit impact view
      </button>
    </div>
  );
}
