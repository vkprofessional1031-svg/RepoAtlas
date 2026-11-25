import { ChatCitation, EdgeEvidenceItem, FileTreeEntry, KeyFileItem } from '../api/client';
import type { IconName } from '../components/Icon';

export interface GraphNode {
  id: string;
  name: string;
  label: string;
  path: string | null;
  inferred?: boolean;
  grouped?: boolean;
  memberFiles?: string[];
  evidence?: string[];
  files: number;
  functions?: number;
  language?: string;
  icon: IconName;
  x: number;
  y: number;
  color: string;
  topFiles?: string[];
  keyFiles?: KeyFileItem[];
  description?: string;
}

export interface GraphEdge {
  fromIndex: number;
  toIndex: number;
  sourceId: string;
  targetId: string;
  label: string;
  sourceFile: string;
  targetFile: string;
  evidence?: EdgeEvidenceItem[];
}

export type Message =
  | { role: 'user'; text: string }
  | {
      role: 'atlas';
      text: string;
      citations: ChatCitation[];
      nodeIds?: string[];
    };

export const SAMPLE_NODES: GraphNode[] = [
  { id: 'web', name: 'Next.js Frontend', label: 'FRONTEND', path: '/apps/web', files: 48, functions: 86, language: 'TypeScript', icon: 'globe', x: 280, y: 38, color: '#a5b4fc', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'api', name: 'API Gateway', label: 'GATEWAY', path: '/services/api', files: 24, functions: 52, language: 'TypeScript', icon: 'server', x: 280, y: 207, color: '#67e8f9', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'auth', name: 'Auth Service', label: 'SERVICE', path: '/services/auth', files: 18, functions: 41, language: 'TypeScript', icon: 'shield', x: 20, y: 390, color: '#c4b5fd', topFiles: ['login.ts', 'session.ts'] },
  { id: 'product', name: 'Product Service', label: 'SERVICE', path: '/services/products', files: 32, functions: 64, language: 'TypeScript', icon: 'box', x: 280, y: 390, color: '#a5b4fc', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'payments', name: 'Payments Service', label: 'SERVICE · STRIPE', path: '/services/payments', files: 16, functions: 38, language: 'TypeScript', icon: 'credit', x: 540, y: 390, color: '#f9a8d4', topFiles: ['index.ts', 'handlers.ts'] },
  { id: 'redis', name: 'Redis Cache', label: 'CACHE', path: null, inferred: true, evidence: ['docker-compose.yml', 'services/auth/session.ts'], files: 2, functions: 0, language: 'Redis', icon: 'layers', x: 20, y: 589, color: '#fda4af', topFiles: ['docker-compose.yml', 'session.ts'] },
  { id: 'db', name: 'PostgreSQL', label: 'DATABASE', path: null, inferred: true, evidence: ['docker-compose.yml', 'infra/postgres/schema.sql', 'infra/postgres/migrations.sql'], files: 3, functions: 4, language: 'SQL', icon: 'database', x: 280, y: 589, color: '#7dd3fc', topFiles: ['schema.sql', 'migrations.sql'] },
  { id: 'worker', name: 'Order Worker', label: 'QUEUE WORKER', path: '/workers/orders', files: 14, functions: 25, language: 'TypeScript', icon: 'activity', x: 540, y: 589, color: '#fcd34d', topFiles: ['index.ts', 'handlers.ts'] },
];

export const SAMPLE_CONNECTIONS: [number, number][] = [[0, 1], [1, 2], [1, 3], [1, 4], [2, 5], [2, 6], [3, 6], [4, 7], [7, 6]];
export const SAMPLE_PAYLOADS = ['HTTPS request', 'Session token', 'Product query', 'Payment intent', 'Session lookup', 'User lookup', 'Product rows', 'Order event', 'Order insert'];

export const SAMPLE_FILES: FileTreeEntry[] = [
  { path: 'apps', name: 'apps', isDir: true, depth: 0, size: 0, functions: 0, language: 'Folder' },
  { path: 'apps/web', name: 'web', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'services', name: 'services', isDir: true, depth: 0, size: 0, functions: 0, language: 'Folder' },
  { path: 'services/api', name: 'api', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'services/auth', name: 'auth', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'services/products', name: 'products', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'services/payments', name: 'payments', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'workers', name: 'workers', isDir: true, depth: 0, size: 0, functions: 0, language: 'Folder' },
  { path: 'workers/orders', name: 'orders', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'infra', name: 'infra', isDir: true, depth: 0, size: 0, functions: 0, language: 'Folder' },
  { path: 'infra/postgres', name: 'postgres', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
  { path: 'infra/redis', name: 'redis', isDir: true, depth: 1, size: 0, functions: 0, language: 'Folder' },
];

export const loginEdges = [0, 1, 4, 5];

export const historyDiffs: Record<number, Record<string, 'added' | 'changed' | 'removed'>> = {
  0: {},
  1: { worker: 'added', payments: 'changed', db: 'changed' },
  2: { payments: 'added', api: 'changed', worker: 'removed' },
  3: { auth: 'added', api: 'changed', redis: 'removed' },
};
