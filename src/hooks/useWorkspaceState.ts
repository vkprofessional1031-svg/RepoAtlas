import { useEffect, useState } from 'react';
import { apiClient, ChatCitation, OnboardingData } from '../api/client';
import { FileModalState } from '../components/ReviewChangeModal';
import { Message } from '../data/sample';
import { nodeSubtext } from '../lib/layout';
import { useRepoIndexing } from './useRepoIndexing';

export function useWorkspaceState() {
  const [screen, setScreen] = useState('landing');
  const [light, setLight] = useState(false);
  const [pending, setPending] = useState(false);
  const [pulse, setPulse] = useState<{ id: string; key: number } | null>(null);
  const [fileContentModal, setFileContentModal] = useState<FileModalState | null>(null);
  const [view, setView] = useState('System');
  const [mode, setMode] = useState('Explore');
  const [sidebar, setSidebar] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [command, setCommand] = useState(false);
  const [modal, setModal] = useState<string | null>(null);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [thinking, setThinking] = useState(false);
  const [toast, setToast] = useState('');
  const [timeline, setTimeline] = useState(false);
  const [commit, setCommit] = useState(0);
  const [zoom, setZoom] = useState(0.62);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [hoverNode, setHoverNode] = useState<string | null>(null);
  const [hoverEdge, setHoverEdge] = useState<number | null>(null);
  const [loginTrail, setLoginTrail] = useState(false);
  const [loginStep, setLoginStep] = useState(0);
  const [trailNodeIds, setTrailNodeIds] = useState<string[]>([]);
  const [trailEdgeIndices, setTrailEdgeIndices] = useState<number[]>([]);
  // Onboarding Mode
  const [startHere, setStartHere] = useState(false);
  const [onboarding, setOnboarding] = useState<OnboardingData | null>(null);
  const [onboardingLoading, setOnboardingLoading] = useState(false);
  const [onboardingError, setOnboardingError] = useState('');
  const [tourStep, setTourStep] = useState<number | null>(null);

  const notify = (text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(''), 4500);
  };

  const indexing = useRepoIndexing(notify, setScreen);
  indexing.pollIndexingEffect(screen);

  const topFiles = (id: string) => {
    const found = indexing.nodes.find(n => n.id === id);
    if (found?.topFiles?.length) return found.topFiles;
    return id === 'db' ? ['schema.sql', 'migrations.sql'] : id === 'auth' ? ['login.ts', 'session.ts'] : ['index.ts', 'handlers.ts'];
  };

  async function loadOnboarding() {
    if (onboarding || onboardingLoading || !indexing.activeRepoId) return;
    setOnboardingLoading(true);
    setOnboardingError('');
    try {
      setOnboarding(await apiClient.getOnboarding(indexing.activeRepoId));
    } catch (err) {
      setOnboardingError(err instanceof Error ? err.message : 'Could not prepare the onboarding guide.');
    } finally {
      setOnboardingLoading(false);
    }
  }

  // Opening a different repository starts with a clean workspace.
  useEffect(() => {
    setOnboarding(null);
    setOnboardingError('');
    setTourStep(null);
    setStartHere(false);
    setPending(false);
    setMode('Explore');
    setMessages([]);
    setLoginTrail(false);
    setTrailNodeIds([]);
    setModal(null);
  }, [indexing.activeRepoId]);

  useEffect(() => {
    setLoginStep(0);
    if (!loginTrail) return;
    const totalSteps = Math.max(4, trailEdgeIndices.length || 4);
    let step = 0;
    const timer = window.setInterval(() => {
      step++;
      setLoginStep(step);
      if (step >= totalSteps) window.clearInterval(timer);
    }, 650);
    return () => window.clearInterval(timer);
  }, [loginTrail, trailEdgeIndices]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setCommand(v => !v);
      }
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, []);

  async function openFilePreview(filePath: string, startLine?: number, endLine?: number) {
    const cleanPath = filePath.replace(/^\/+/, '');
    setModal(filePath.startsWith('/') ? filePath : `/${filePath}`);
    if (!indexing.activeRepoId) {
      setFileContentModal({
        path: cleanPath,
        language: 'TypeScript',
        loading: false,
        startLine,
        endLine,
        content: `export async function handler(request: Request) {\n  const session = await validateSession(request);\n  if (!session) return unauthorized();\n\n  return { user: session.user, status: "ok" };\n}`,
      });
      return;
    }
    setFileContentModal({ path: cleanPath, content: '', language: '', loading: true, startLine, endLine });
    try {
      const res = await apiClient.getRepoFileContent(indexing.activeRepoId, cleanPath);
      setFileContentModal({ path: res.path, content: res.content || '// Empty file', language: res.language, loading: false, startLine, endLine });
    } catch (err) {
      setFileContentModal({
        path: cleanPath,
        content: err instanceof Error ? `// ${err.message}` : '// Could not load file content',
        language: 'Text',
        loading: false,
        startLine,
        endLine,
      });
    }
  }

  function triggerFlowTrail(nodeIds: string[]) {
    if (!nodeIds || nodeIds.length < 2) return;
    const matchedEdgeIdxs: number[] = [];
    for (let i = 0; i < nodeIds.length - 1; i++) {
      const a = nodeIds[i];
      const b = nodeIds[i + 1];
      const eIdx = indexing.edges.findIndex(e => (e.sourceId === a && e.targetId === b) || (e.sourceId === b && e.targetId === a));
      if (eIdx !== -1 && !matchedEdgeIdxs.includes(eIdx)) {
        matchedEdgeIdxs.push(eIdx);
      }
    }
    setTrailNodeIds(nodeIds);
    setTrailEdgeIndices(matchedEdgeIdxs);
    setLoginTrail(false);
    window.setTimeout(() => setLoginTrail(true), 30);
    setView('System');
    setMode('Explore');
    indexing.setDetail(false);
  }

  function proposeChange() {
    if (indexing.activeRepoId) {
      // Real repositories: AI code changes + pull requests are not built yet, so don't show the sample diff.
      setMode('Explore');
      notify('Code changes and pull requests are coming soon.');
      return;
    }
    setPending(true);
    setMode('Changes');
    setLoginTrail(false);
    setView('System');
    indexing.setDetail(false);
    setModal('Review change');
  }

  function discardChange() {
    setPending(false);
    setMode('Explore');
    setModal(null);
    notify('Change request discarded');
  }

  async function ask(text: string) {
    if (!text.trim() || thinking) return;
    const q = text.trim();
    setInput('');
    setChatOpen(true);
    const historySnapshot = messages.map(m => ({ role: m.role, text: m.text }));
    setMessages(v => [...v, { role: 'user', text: q }]);

    if (!indexing.activeRepoId) {
      // Sample workspace fallback when exploring sample without backend repo_id
      setThinking(true);
      window.setTimeout(() => {
        if (/login|flow/i.test(q)) {
          setTrailNodeIds(['web', 'api', 'auth', 'redis', 'db']);
          setTrailEdgeIndices([0, 1, 4, 5]);
          setLoginTrail(false);
          window.setTimeout(() => setLoginTrail(true), 30);
        }
        const subject = indexing.nodes.find(n => q.toLowerCase().includes(n.name.toLowerCase())) || indexing.nodes[0];
        const topF = topFiles(subject.id)[0] || 'index.ts';
        const fileStr = subject.inferred ? subject.evidence?.[0] || topF : `${(subject.path || '').slice(1)}/${topF}`;
        setMessages(v => [
          ...v,
          {
            role: 'atlas',
            text: `${subject.name} handles operations in ${nodeSubtext(subject)} across ${subject.files} files.`,
            citations: [{ file: fileStr, start_line: 1, end_line: 12, node_id: subject.id }],
          },
        ]);
        setThinking(false);
      }, 400);
      return;
    }

    setThinking(true);
    // Append an empty streaming atlas message slot
    setMessages(v => [...v, { role: 'atlas', text: '', citations: [] }]);

    await apiClient.streamRepoChat(indexing.activeRepoId, q, historySnapshot, {
      onToken: token => {
        setMessages(prev => {
          const copy = [...prev];
          const last = copy[copy.length - 1];
          if (last && last.role === 'atlas') {
            copy[copy.length - 1] = { ...last, text: last.text + token };
          }
          return copy;
        });
      },
      onFlow: nodeIds => {
        triggerFlowTrail(nodeIds);
      },
      onDone: payload => {
        setMessages(prev => {
          const copy = [...prev];
          const last = copy[copy.length - 1];
          if (last && last.role === 'atlas') {
            copy[copy.length - 1] = {
              role: 'atlas',
              text: payload.text || last.text,
              citations: payload.citations || [],
              nodeIds: payload.node_ids || [],
            };
          }
          return copy;
        });
        if (payload.node_ids && payload.node_ids.length >= 2) {
          triggerFlowTrail(payload.node_ids);
        }
        setThinking(false);
      },
      onError: errMsg => {
        setMessages(prev => {
          const copy = [...prev];
          const last = copy[copy.length - 1];
          if (last && last.role === 'atlas') {
            copy[copy.length - 1] = { ...last, text: last.text || errMsg };
          }
          return copy;
        });
        setThinking(false);
      },
    });
  }

  return {
    ...indexing,
    screen, setScreen,
    light, setLight,
    pending, setPending,
    startHere, setStartHere,
    onboarding, onboardingLoading, onboardingError, loadOnboarding,
    tourStep, setTourStep,
    pulse, setPulse,
    fileContentModal, setFileContentModal,
    view, setView,
    mode, setMode,
    sidebar, setSidebar,
    chatOpen, setChatOpen,
    search, setSearch,
    command, setCommand,
    modal, setModal,
    input, setInput,
    messages, setMessages,
    thinking,
    toast,
    timeline, setTimeline,
    commit, setCommit,
    zoom, setZoom,
    pan, setPan,
    hoverNode, setHoverNode,
    hoverEdge, setHoverEdge,
    loginTrail, setLoginTrail,
    loginStep,
    trailNodeIds,
    trailEdgeIndices,
    notify,
    topFiles,
    openFilePreview,
    proposeChange,
    discardChange,
    ask,
  };
}
