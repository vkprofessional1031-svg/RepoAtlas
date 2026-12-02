// Dev: same-origin requests go through the Vite proxy (see vite.config.ts).
// Production: the API is served from the same site (Vercel), unless VITE_API_URL points elsewhere.
const API_BASE_URL = import.meta.env.DEV ? '' : (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/+$/, '') || '';

export type IndexingStage = 'cloning' | 'parsing' | 'graphing' | 'embedding' | 'skipped' | 'done' | 'error';

export interface RepoStatusResponse {
  repo_id: string;
  name: string;
  branch: string;
  stage: IndexingStage;
  embedding_status?: 'pending' | 'running' | 'done' | 'skipped';
  progress: number;
  files: number;
  functions: number;
  message: string;
  error_code?: string | null;
}

export interface KeyFileItem {
  name: string;
  path: string;
  functions: number;
}

export interface RouteItem {
  method: string;
  path: string;
}

export interface DbTableItem {
  name: string;
  class_name?: string;
  fields: string[];
}

export interface ApiGraphNode {
  id: string;
  name: string;
  label: string;
  type: 'frontend' | 'api' | 'service' | 'database' | 'cache' | 'queue' | 'library';
  path: string | null;
  inferred?: boolean;
  grouped?: boolean;
  memberFiles?: string[];
  evidence?: string[];
  files: number;
  functions: number;
  language: string;
  icon: string;
  color: string;
  topFiles: string[];
  keyFiles: KeyFileItem[];
  routes: RouteItem[];
  dbModels: DbTableItem[];
  description: string;
}

export interface EdgeEvidenceItem {
  source_file: string;
  source_line: number;
  target_file: string;
  target_line: number | null;
  symbol: string;
  external?: boolean;
}

export interface ChatCitation {
  file: string;
  start_line: number;
  end_line: number;
  node_id: string | null;
}

export interface ApiGraphEdge {
  source: string;
  target: string;
  label: string;
  symbols: string[];
  sourceFile: string;
  targetFile: string;
  evidence?: EdgeEvidenceItem[];
}

export interface RepoGraphResponse {
  repo_id: string;
  name: string;
  url: string;
  branch: string;
  files: number;
  functions: number;
  embeddingStatus?: string;
  techStack: string[];
  nodes: ApiGraphNode[];
  edges: ApiGraphEdge[];
  database: DbTableItem[];
}

export interface FileTreeEntry {
  path: string;
  name: string;
  isDir: boolean;
  depth: number;
  size: number;
  functions: number;
  language: string;
}

export interface RepoFilesResponse {
  repo_id: string;
  path: string;
  files: FileTreeEntry[];
}

export interface RepoFileContentResponse {
  repo_id: string;
  path: string;
  language: string;
  size: number;
  functions: number;
  content: string;
  metadata: {
    exports?: string[];
    functions?: string[];
    classes?: string[];
    routes?: RouteItem[];
  };
}

export class ApiClientError extends Error {
  code: string;
  status: number;

  constructor(message: string, code = 'unknown_error', status = 500) {
    super(message);
    this.name = 'ApiClientError';
    this.code = code;
    this.status = status;
  }
}

async function apiFetch<T>(endpoint: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${endpoint}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(options?.headers || {}),
      },
    });
  } catch {
    throw new ApiClientError(
      'Unable to reach the RepoAtlas API server. Make sure the FastAPI server is running.',
      'network_error',
      0,
    );
  }

  if (!response.ok) {
    let code = 'request_failed';
    let message = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) {
        if (typeof errBody.detail === 'string') {
          message = errBody.detail;
        } else {
          code = errBody.detail.code || code;
          message = errBody.detail.message || message;
        }
      }
    } catch {
      // ignore json parse failure
    }
    throw new ApiClientError(message, code, response.status);
  }

  return response.json() as Promise<T>;
}

export interface OnboardingTourStop {
  step: number;
  node_id: string;
  title: string;
  explanation: string;
  files: string[];
}

export interface OnboardingData {
  overview: string;
  tour: OnboardingTourStop[];
  setup: { command: string; why: string; source_file: string }[];
  read_first: { path: string; reason: string }[];
  glossary: { term: string; meaning: string }[];
  generated_with_llm: boolean;
}

export const apiClient = {
  getOnboarding(repoId: string) {
    return apiFetch<OnboardingData>(`/repos/${encodeURIComponent(repoId)}/onboarding`);
  },

  createRepo(url: string) {
    return apiFetch<{ repo_id: string; name: string; url: string; start_indexing?: boolean }>('/repos', {
      method: 'POST',
      body: JSON.stringify({ url }),
    });
  },

  // Serverless hosting: indexing runs inside this long request while the app polls /status.
  startIndexing(repoId: string) {
    return apiFetch<{ repo_id: string; stage: string; embedding?: { status: string; remaining: number } }>(
      `/repos/${encodeURIComponent(repoId)}/index`,
      { method: 'POST' },
    );
  },

  // Serverless hosting: build search vectors in short rounds after the map is ready.
  continueEmbedding(repoId: string) {
    return apiFetch<{ status: string; remaining: number }>(`/repos/${encodeURIComponent(repoId)}/embed`, {
      method: 'POST',
    });
  },

  getRepoStatus(repoId: string) {
    return apiFetch<RepoStatusResponse>(`/repos/${encodeURIComponent(repoId)}/status`);
  },

  getRepoGraph(repoId: string) {
    return apiFetch<RepoGraphResponse>(`/repos/${encodeURIComponent(repoId)}/graph`);
  },

  getRepoFiles(repoId: string, path = '') {
    const query = path ? `?path=${encodeURIComponent(path)}` : '';
    return apiFetch<RepoFilesResponse>(`/repos/${encodeURIComponent(repoId)}/files${query}`);
  },

  getRepoFileContent(repoId: string, path: string) {
    return apiFetch<RepoFileContentResponse>(
      `/repos/${encodeURIComponent(repoId)}/file?path=${encodeURIComponent(path)}`,
    );
  },

  async streamRepoChat(
    repoId: string,
    message: string,
    history: { role: string; text: string }[],
    callbacks: {
      onToken: (token: string) => void;
      onFlow: (nodeIds: string[]) => void;
      onDone: (payload: { text: string; citations: ChatCitation[]; node_ids?: string[] }) => void;
      onError: (err: string) => void;
    },
  ) {
    try {
      const response = await fetch(`${API_BASE_URL}/repos/${encodeURIComponent(repoId)}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message, history }),
      });
      if (!response.ok || !response.body) {
        callbacks.onError(`Chat request failed (${response.status})`);
        return;
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let gotDone = false;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n\n');
        buffer = parts.pop() || '';
        for (const part of parts) {
          const line = part.trim();
          if (!line.startsWith('data: ')) continue;
          try {
            const evt = JSON.parse(line.slice(6));
            if (evt.type === 'token' && evt.text) {
              callbacks.onToken(evt.text);
            } else if (evt.type === 'flow' && Array.isArray(evt.node_ids)) {
              callbacks.onFlow(evt.node_ids);
            } else if (evt.type === 'done') {
              gotDone = true;
              callbacks.onDone(evt);
            }
          } catch {
            // ignore partial JSON
          }
        }
      }
      if (!gotDone) {
        callbacks.onError('The answer stopped before it finished. Check that the API and Ollama are running, then try again.');
      }
    } catch (err) {
      callbacks.onError(err instanceof Error ? err.message : 'Failed to stream response');
    }
  },
};
