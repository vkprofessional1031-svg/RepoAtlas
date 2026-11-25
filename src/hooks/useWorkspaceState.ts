import { useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import { Message } from '../data/sample';
import { nodeSubtext } from '../lib/layout';
import { useRepoIndexing } from './useRepoIndexing';

export function useWorkspaceState() {
  const [screen, setScreen] = useState('landing');
  const [light, setLight] = useState(false);
  const [pending, setPending] = useState(false);
  const [pulse, setPulse] = useState<{ id: string; key: number } | null>(null);
  const [fileContentModal, setFileContentModal] = useState<{ path: string; content: string; language: string; loading: boolean } | null>(null);
  const [view, setView] = useState('System');
  const [mode, setMode] = useState('Explore');
  const [sidebar, setSidebar] = useState(true);
  const [chatOpen, setChatOpen] = useState(true);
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

  useEffect(() => {
    setLoginStep(0);
    if (!loginTrail) return;
    let step = 0;
    const timer = window.setInterval(() => {
      step++;
      setLoginStep(step);
      if (step === 4) window.clearInterval(timer);
    }, 650);
    return () => window.clearInterval(timer);
  }, [loginTrail]);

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

  async function openFilePreview(filePath: string) {
    const cleanPath = filePath.replace(/^\/+/, '');
    setModal(filePath.startsWith('/') ? filePath : `/${filePath}`);
    if (!indexing.activeRepoId) {
      setFileContentModal({
        path: cleanPath,
        language: 'TypeScript',
        loading: false,
        content: `export async function handler(request: Request) {\n  const session = await validateSession(request);\n  if (!session) return unauthorized();\n\n  return { user: session.user, status: "ok" };\n}`,
      });
      return;
    }
    setFileContentModal({ path: cleanPath, content: '', language: '', loading: true });
    try {
      const res = await apiClient.getRepoFileContent(indexing.activeRepoId, cleanPath);
      setFileContentModal({ path: res.path, content: res.content || '// Empty file', language: res.language, loading: false });
    } catch (err) {
      setFileContentModal({ path: cleanPath, content: err instanceof Error ? `// ${err.message}` : '// Could not load file content', language: 'Text', loading: false });
    }
  }

  function proposeChange() {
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

  function ask(text: string) {
    if (!text.trim()) return;
    setInput('');
    setChatOpen(true);
    setMessages(v => [...v, { role: 'user', text }]);
    if (/add|implement|rate limit/i.test(text)) {
      const apiNode = indexing.nodes.find(n => n.id.includes('api') || n.label.includes('API')) || indexing.nodes[0];
      setMessages(v => [
        ...v,
        {
          role: 'atlas',
          text: `Proposed a Redis-backed rate limiter for ${apiNode?.name || 'API Gateway'}. Review the two-file change before approving.`,
          citation: `${(apiNode?.path || '/api').slice(1)}/${topFiles(apiNode?.id || 'api')[0]}:12`,
          nodeId: apiNode?.id || 'api',
        },
      ]);
      proposeChange();
      return;
    }
    setThinking(true);
    window.setTimeout(() => {
      const redis = /redis|cache/i.test(text);
      if (/login/i.test(text)) {
        setLoginTrail(false);
        window.setTimeout(() => setLoginTrail(true), 30);
        setView('System');
        setMode('Explore');
        indexing.setDetail(false);
        setPan({ x: 0, y: 0 });
      }
      const subject =
        (redis ? indexing.nodes.find(n => n.id.includes('redis') || n.label.includes('CACHE')) : undefined) ||
        indexing.nodes.find(n => text.toLowerCase().includes(n.name.toLowerCase())) ||
        indexing.nodes.find(n => n.id.includes('auth') || n.id.includes('api')) ||
        indexing.nodes[0];
      const topF = topFiles(subject.id)[0] || 'index.ts';
      const citePath = subject.inferred
        ? subject.evidence?.[0] || topF
        : subject.grouped
          ? subject.memberFiles?.[0] || topF
          : `${(subject.path || '').slice(1)}/${topF}`;
      setMessages(v => [
        ...v,
        {
          role: 'atlas',
          text: subject.description || `${subject.name} handles requests in ${nodeSubtext(subject)} across ${subject.files} files.`,
          citation: `${citePath}:12`,
          nodeId: subject.id,
        },
      ]);
      setThinking(false);
    }, 600);
  }

  return {
    ...indexing,
    screen, setScreen,
    light, setLight,
    pending, setPending,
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
    notify,
    topFiles,
    openFilePreview,
    proposeChange,
    discardChange,
    ask,
  };
}
