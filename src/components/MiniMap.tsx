import { GraphNode } from '../data/sample';
import { glass } from '../styles/tokens';

interface MiniMapProps {
  positioned: GraphNode[];
  connections: [number, number][];
}

export function MiniMap({ positioned, connections }: MiniMapProps) {
  return (
    <div className={`${glass} absolute bottom-6 right-5 hidden h-24 w-32 rounded-xl p-3 md:block`} aria-label="Architecture minimap">
      <svg viewBox="0 0 100 65" className="h-full w-full">
        {connections.map(
          ([a, b], i) =>
            positioned[a] &&
            positioned[b] && (
              <path key={i} d={`M${positioned[a].x / 8 + 12} ${positioned[a].y / 12 + 4}L${positioned[b].x / 8 + 12} ${positioned[b].y / 12 + 4}`} stroke="#a5b4fc55" fill="none" />
            ),
        )}
        {positioned.map(n => (
          <rect key={n.id} x={n.x / 8} y={n.y / 12} width="24" height="9" rx="2" fill={n.color} fillOpacity=".6" />
        ))}
      </svg>
    </div>
  );
}
