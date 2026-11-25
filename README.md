# RepoAtlas

Turn any GitHub repository into an interactive, code-grounded architecture map.

## Stack

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, `elkjs` (layered top-to-bottom auto-layout)
- **Backend (`/api`)**: Python 3.11, FastAPI, SQLAlchemy 2, PostgreSQL 16 + `pgvector`, Redis + RQ worker, Tree-sitter AST parser (`tree-sitter-python`, `tree-sitter-typescript`, `tree-sitter-javascript`)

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
api/.venv/bin/pip install -r api/requirements.txt

# Terminal 1: FastAPI Server (http://localhost:8000)
api/.venv/bin/uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2: RQ Worker (macOS fork-safety flag included)
OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES api/.venv/bin/rq worker --url redis://localhost:6379/0 default
```

### 4. Install & Start Frontend

```bash
npm install
npm run dev
```

Open `http://localhost:5173` (or the port shown by Vite) and paste any public GitHub URL to map its architecture.
