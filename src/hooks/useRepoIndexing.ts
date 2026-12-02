import { useEffect, useState } from 'react';
import {
  apiClient,
  ApiClientError,
  DbTableItem,
  FileTreeEntry,
  IndexingStage,
} from '../api/client';
import { IconName } from '../components/Icon';
import {
  GraphEdge,
  GraphNode,
  SAMPLE_CONNECTIONS,
  SAMPLE_FILES,
  SAMPLE_NODES,
  SAMPLE_PAYLOADS,
} from '../data/sample';
import { computeElkLayout, repositoryName } from '../lib/layout';

function formatErrorTitle(code: string): string {
  if (code === 'invalid_url') return 'Invalid GitHub URL';
  if (code === 'private_repo') return 'Private or inaccessible repository';
  if (code === 'too_large') return 'Repository exceeds size limit';
  if (code === 'parse_failed') return 'Repository parsing failed';
  return 'Unable to map repository';
}

export function useRepoIndexing(notify: (msg: string) => void, setScreen: (s: string) => void) {
  const [mapped, setMapped] = useState(false);
  const [repo, setRepo] = useState('');
  const [activeRepoId, setActiveRepoId] = useState<string | null>(null);
  const [activeRepoName, setActiveRepoName] = useState('');
  const repoName = activeRepoName || repositoryName(repo);
  const [progress, setProgress] = useState(0);
  const [indexingStage, setIndexingStage] = useState<IndexingStage>('cloning');
  const [indexingMessage, setIndexingMessage] = useState('');
  const [indexedFilesCount, setIndexedFilesCount] = useState(0);
  const [indexedFunctionsCount, setIndexedFunctionsCount] = useState(0);
  const [errorState, setErrorState] = useState<{ title: string; message: string; code: string } | null>(null);
  const [branch, setBranch] = useState('main');
  const [nodes, setNodes] = useState<GraphNode[]>(SAMPLE_NODES);
  const [edges, setEdges] = useState<GraphEdge[]>(() =>
    SAMPLE_CONNECTIONS.map(([a, b], i) => ({
      fromIndex: a,
      toIndex: b,
      sourceId: SAMPLE_NODES[a].id,
      targetId: SAMPLE_NODES[b].id,
      label: SAMPLE_PAYLOADS[i],
      sourceFile: `${SAMPLE_NODES[a].path || '/infra'}/index.ts`,
      targetFile: `${SAMPLE_NODES[b].path || '/infra'}/handlers.ts`,
    })),
  );
  const [fileTree, setFileTree] = useState<FileTreeEntry[]>(SAMPLE_FILES);
  const [techStack, setTechStack] = useState<string[]>(['TypeScript', 'Next.js', 'PostgreSQL']);
  const [dbTables, setDbTables] = useState<DbTableItem[]>([]);
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState(false);
  const [edgeDetail, setEdgeDetail] = useState<number | null>(null);

  async function startMappingRepository(targetUrl?: string) {
    const urlToMap = (targetUrl ?? repo).trim();
    if (!urlToMap) return;
    setErrorState(null);
    setProgress(5);
    setIndexingStage('cloning');
    setIndexingMessage(`Validating ${repositoryName(urlToMap)}…`);
    setIndexedFilesCount(0);
    setIndexedFunctionsCount(0);
    setActiveRepoName(repositoryName(urlToMap));
    setScreen('indexing');

    try {
      const created = await apiClient.createRepo(urlToMap);
      if (created.start_indexing) {
        // Not awaited: progress comes from status polling. Errors are reported through the status too.
        // The map is ready first; then search vectors are built in short rounds (chat works meanwhile).
        void (async () => {
          try {
            const res = await apiClient.startIndexing(created.repo_id);
            let remaining = res.embedding?.remaining ?? 0;
            for (let round = 0; remaining !== 0 && round < 10; round++) {
              remaining = (await apiClient.continueEmbedding(created.repo_id)).remaining;
            }
          } catch {
            /* status polling shows indexing errors */
          }
        })();
      }
      setActiveRepoId(created.repo_id);
      setActiveRepoName(created.name);
    } catch (err) {
      const code = err instanceof ApiClientError ? err.code : 'invalid_url';
      const message = err instanceof Error ? err.message : 'Could not start repository indexing.';
      setErrorState({ title: formatErrorTitle(code), message, code });
    }
  }

  function loadSampleWorkspace() {
    setErrorState(null);
    setActiveRepoId(null);
    setRepo('https://github.com/acme/shopflow');
    setActiveRepoName('acme/shopflow');
    setBranch('main');
    setNodes(SAMPLE_NODES);
    setEdges(
      SAMPLE_CONNECTIONS.map(([a, b], i) => ({
        fromIndex: a,
        toIndex: b,
        sourceId: SAMPLE_NODES[a].id,
        targetId: SAMPLE_NODES[b].id,
        label: SAMPLE_PAYLOADS[i],
        sourceFile: `${SAMPLE_NODES[a].path || '/infra'}/index.ts`,
        targetFile: `${SAMPLE_NODES[b].path || '/infra'}/handlers.ts`,
      })),
    );
    setFileTree(SAMPLE_FILES);
    setTechStack(['TypeScript', 'Next.js', 'PostgreSQL']);
    setDbTables([]);
    setIndexedFilesCount(SAMPLE_NODES.reduce((s, n) => s + n.files, 0));
    setIndexedFunctionsCount(342);
    setPositions({});
    setSelected(null);
    setDetail(false);
    setEdgeDetail(null);
    setMapped(true);
    setScreen('workspace');
    notify('Sample architecture map loaded');
  }

  function pollIndexingEffect(screen: string) {
    useEffect(() => {
      if (screen !== 'indexing' || !activeRepoId || errorState) return;
      let cancelled = false;

      const poll = async () => {
        try {
          const status = await apiClient.getRepoStatus(activeRepoId);
          if (cancelled) return;
          setIndexingStage(status.stage);
          setProgress(status.progress);
          setIndexedFilesCount(status.files);
          setIndexedFunctionsCount(status.functions);
          setIndexingMessage(status.message);
          if (status.branch) setBranch(status.branch);

          if (status.stage === 'error') {
            const code = status.error_code || 'parse_failed';
            setErrorState({ title: formatErrorTitle(code), message: status.message || 'An error occurred while indexing this repository.', code });
            return;
          }

          if (status.stage === 'done') {
            const [graphRes, filesRes] = await Promise.all([apiClient.getRepoGraph(activeRepoId), apiClient.getRepoFiles(activeRepoId)]);
            if (cancelled) return;

            const rawNodes: Omit<GraphNode, 'x' | 'y'>[] = graphRes.nodes.map(n => ({
              id: n.id,
              name: n.name,
              label: n.label,
              path: n.path,
              inferred: Boolean(n.inferred),
              grouped: Boolean(n.grouped),
              memberFiles: n.memberFiles || [],
              evidence: n.evidence || [],
              files: n.files,
              functions: n.functions,
              language: n.language,
              icon: (n.icon as IconName) || 'box',
              color: n.color || '#a5b4fc',
              topFiles: n.topFiles?.length ? n.topFiles : ['index.ts'],
              keyFiles: n.keyFiles || [],
              description: n.description,
            }));

            const laidOutNodes = await computeElkLayout(
              rawNodes,
              graphRes.edges.map(e => ({ sourceId: e.source, targetId: e.target })),
            );
            if (cancelled) return;

            const nodeIndexById: Record<string, number> = {};
            laidOutNodes.forEach((n, idx) => {
              nodeIndexById[n.id] = idx;
            });

            const mappedEdges: GraphEdge[] = graphRes.edges
              .filter(e => nodeIndexById[e.source] !== undefined && nodeIndexById[e.target] !== undefined)
              .map(e => ({
                fromIndex: nodeIndexById[e.source],
                toIndex: nodeIndexById[e.target],
                sourceId: e.source,
                targetId: e.target,
                label: e.label || 'imports',
                sourceFile: e.sourceFile || `${laidOutNodes[nodeIndexById[e.source]].path || ''}/index`,
                targetFile: e.targetFile || `${laidOutNodes[nodeIndexById[e.target]].path || ''}/index`,
                evidence: e.evidence || [],
              }));

            setNodes(laidOutNodes);
            setEdges(mappedEdges);
            setFileTree(filesRes.files || []);
            setActiveRepoName(graphRes.name);
            setBranch(graphRes.branch || 'main');
            setTechStack(graphRes.techStack?.length ? graphRes.techStack : ['Python', 'TypeScript']);
            setDbTables(graphRes.database || []);
            setIndexedFilesCount(graphRes.files);
            setIndexedFunctionsCount(graphRes.functions);
            setPositions({});
            setSelected(null);
            setDetail(false);
            setEdgeDetail(null);
            setMapped(true);
            setScreen('workspace');
            notify('Your architecture map is ready');
          }
        } catch (err) {
          if (cancelled) return;
          const code = err instanceof ApiClientError ? err.code : 'parse_failed';
          const message = err instanceof Error ? err.message : 'Failed to fetch indexing status.';
          setErrorState({ title: formatErrorTitle(code), message, code });
        }
      };

      poll();
      const timer = window.setInterval(poll, 900);
      return () => {
        cancelled = true;
        window.clearInterval(timer);
      };
    }, [screen, activeRepoId, errorState]);
  }

  return {
    mapped, setMapped,
    repo, setRepo,
    activeRepoId, setActiveRepoId,
    activeRepoName, setActiveRepoName,
    repoName,
    progress,
    indexingStage,
    indexingMessage,
    indexedFilesCount,
    indexedFunctionsCount,
    errorState, setErrorState,
    branch, setBranch,
    nodes,
    edges,
    fileTree,
    techStack,
    dbTables,
    positions, setPositions,
    selected, setSelected,
    detail, setDetail,
    edgeDetail, setEdgeDetail,
    startMappingRepository,
    loadSampleWorkspace,
    pollIndexingEffect,
  };
}
