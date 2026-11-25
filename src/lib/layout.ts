import ELK from 'elkjs/lib/elk.bundled.js';
import type { GraphNode } from '../data/sample';

const elk = new ELK();

export async function computeElkLayout(
  rawNodes: Omit<GraphNode, 'x' | 'y'>[],
  rawEdges: { sourceId: string; targetId: string }[],
): Promise<GraphNode[]> {
  if (!rawNodes.length) return [];
  const nodeIds = new Set(rawNodes.map(n => n.id));
  const validEdges = rawEdges.filter(e => nodeIds.has(e.sourceId) && nodeIds.has(e.targetId) && e.sourceId !== e.targetId);

  const graph = {
    id: 'root',
    layoutOptions: {
      'elk.algorithm': 'layered',
      'elk.direction': 'DOWN',
      'elk.spacing.nodeNode': '40',
      'elk.layered.spacing.nodeNodeBetweenLayers': '65',
      'elk.layered.nodePlacement.strategy': 'BRANDES_KOEPF',
      'elk.alignment': 'CENTER',
    },
    children: rawNodes.map(n => ({
      id: n.id,
      width: 230,
      height: 148,
    })),
    edges: validEdges.map((e, i) => ({
      id: `e_${i}`,
      sources: [e.sourceId],
      targets: [e.targetId],
    })),
  };

  try {
    const laidOut = await elk.layout(graph);
    const children = laidOut.children || [];
    const xs = children.map(c => c.x ?? 0);
    const minX = xs.length ? Math.min(...xs) : 0;
    const maxX = xs.length ? Math.max(...xs.map(x => x + 230)) : 790;
    const totalW = maxX - minX;
    const offsetX = Math.max(10, Math.round((790 - totalW) / 2) - minX);

    const coordMap: Record<string, { x: number; y: number }> = {};
    children.forEach(c => {
      coordMap[c.id] = {
        x: Math.round((c.x ?? 0) + offsetX),
        y: Math.round((c.y ?? 0) + 28),
      };
    });

    return rawNodes.map((n, idx) => ({
      ...n,
      x: coordMap[n.id]?.x ?? (idx % 3) * 260 + 20,
      y: coordMap[n.id]?.y ?? Math.floor(idx / 3) * 190 + 38,
    }));
  } catch {
    return rawNodes.map((n, idx) => ({
      ...n,
      x: (idx % 3) * 260 + 20,
      y: Math.floor(idx / 3) * 190 + 38,
    }));
  }
}

export function edgePoints(from: { x: number; y: number }, to: { x: number; y: number }) {
  const sameRow = Math.abs(from.y - to.y) < 80;
  const x1 = from.x + (sameRow ? 230 : 115), y1 = from.y + (sameRow ? 70 : 150);
  const x2 = to.x + (sameRow ? 0 : 115), y2 = to.y + (sameRow ? 70 : 0);
  return { x1, y1, x2, y2, sameRow, mx: (x1 + x2) / 2, my: (y1 + y2) / 2 };
}

export function repositoryName(value: string) {
  try {
    return new URL(value.trim()).pathname.split('/').filter(Boolean).slice(0, 2).join('/').replace(/\.git$/, '') || 'repository';
  } catch {
    return value.trim().replace(/^\/+|\/+$/g, '').replace(/\.git$/, '') || 'repository';
  }
}

export function nodeSubtext(node: {
  path: string | null;
  inferred?: boolean;
  grouped?: boolean;
  memberFiles?: string[];
  evidence?: string[];
  files: number;
}): string {
  if (node.inferred) {
    const count = node.evidence?.length || node.files || 1;
    return `Inferred from ${count} file${count === 1 ? '' : 's'}`;
  }
  if (node.grouped || node.path === null) {
    const count = node.memberFiles?.length || node.files || 1;
    return `Grouped from ${count} file${count === 1 ? '' : 's'}`;
  }
  return node.path;
}
