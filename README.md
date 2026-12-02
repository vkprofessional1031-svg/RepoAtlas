# RepoAtlas

Turn any GitHub repository into an interactive, code-grounded architecture map.

## Stack

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, `elkjs` (layered top-to-bottom auto-layout)
- **Backend (`/backend`)**: Python 3.11, FastAPI, SQLAlchemy 2, PostgreSQL 16 + `pgvector`, Redis + RQ worker, Tree-sitter AST parser (`tree-sitter-python`, `tree-sitter-typescript`, `tree-sitter-javascript`)

## Quick Start

### 1. Environment Configuration

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Optional environment variables in `.env`:
- `EMBEDDING_PROVIDER` (`openai` or `voyage`)
- `EMBEDDING_MODEL` (e.g. `text-embedding-3-small` or `voyage-code-3`)
- `EMBEDDING_API_KEY` (when omitted, the embedding stage is cleanly marked `"skipped"`)
- `GITHUB_TOKEN` (optional, for higher GitHub API rate limits or private repos)

### 2. Start PostgreSQL (`pgvector`) & Redis

```bash
docker compose up -d
```

### 3. Install & Start Backend API + RQ Worker

```bash
python3.11 -m venv api/.venv
api/.venv/bin/pip install -r requirements.txt

# Terminal 1: FastAPI Server (http://localhost:8000)
api/.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2: RQ Worker (macOS fork-safety flag included)
OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES api/.venv/bin/rq worker --url redis://localhost:6379/0 default
```

### 4. Install & Start Frontend

```bash
npm install
npm run dev
```

Open `http://localhost:5173` (or the port shown by Vite) and paste any public GitHub URL to map its architecture.

## Deploy (free): Vercel + Supabase + Gemini

One Vercel project serves both the React app and the FastAPI backend (`api/index.py` → `backend/`).
Indexing runs inside a request (`JOB_MODE=request`, up to 300s), so no Redis or worker is needed.

1. **Supabase**: create a project → Database → Extensions → enable `vector`.
   Copy the **Transaction pooler** connection string (port 6543).
2. **Gemini**: create an API key in Google AI Studio.
3. **Vercel**: import this repo and add these Environment Variables, then deploy:

| Name | Value |
|---|---|
| `DATABASE_URL` | Supabase pooler connection string |
| `JOB_MODE` | `request` |
| `MAX_REPO_SIZE_MB` | `50` |
| `LLM_PROVIDER` / `EMBEDDING_PROVIDER` | `openai` |
| `LLM_BASE_URL` / `EMBEDDING_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `LLM_MODEL` | current Gemini Flash model, e.g. `gemini-2.5-flash` |
| `EMBEDDING_MODEL` | `gemini-embedding-001` |
| `EMBEDDING_DIMENSIONS` | `768` |
| `LLM_API_KEY` / `EMBEDDING_API_KEY` | your Gemini key |
| `VITE_API_URL` | your Vercel URL, e.g. `https://repoatlas.vercel.app` |

Limits: big repos may not finish indexing within Vercel's 300s, and free Supabase projects pause after a week without use.

## Tests

Offline unit tests (no database, Redis or Ollama needed):

```bash
api/.venv/bin/pip install pytest
api/.venv/bin/python -m pytest backend/tests -q
```

Live chat regression eval on `shadcn-ui/taxonomy` (start Docker, the API, the worker and Ollama first):

```bash
api/.venv/bin/python -m backend.tests.eval_chat
# or reuse an already-indexed repo:
api/.venv/bin/python -m backend.tests.eval_chat --repo-id <REPO_ID>
```

It prints PASS/FAIL per check. Run it after every change to chat, retrieval or chunking.
