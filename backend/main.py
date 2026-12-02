from datetime import datetime, timedelta, timezone
import os
import re
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Any, Dict, List, Optional
import threading
from sqlalchemy.orm import Session

from backend.chat import retrieve_top_chunks, stream_repo_chat
from backend.onboarding import get_or_build_onboarding
from backend.db import get_db, init_db
from backend.embeddings import embed_texts, get_embedding_config
from backend.models import Repository, RepoComponent, RepoChunk, RepoEdge, RepoFile
import time
from backend.worker import embed_pending_chunks, process_repository_job

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
# How indexing jobs run:
#   rq      - Redis queue + `rq worker` (default, local dev)
#   thread  - background thread inside the API (single always-on server, no Redis)
#   request - the browser calls POST /repos/{id}/index, which runs the job in that request (serverless, e.g. Vercel)
JOB_MODE = os.getenv("JOB_MODE", "rq").strip().lower()
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://localhost:5174,http://localhost:5175,http://127.0.0.1:5173,http://127.0.0.1:5174",
    ).split(",")
    if origin.strip()
]

GITHUB_REPO_REGEX = re.compile(
    r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


def parse_github_url(url: str) -> tuple[str, str]:
    cleaned = url.strip()
    m = GITHUB_REPO_REGEX.match(cleaned)
    if not m:
        raise ValueError("Please enter a valid public GitHub repository URL (e.g. https://github.com/owner/repo).")
    owner, repo = m.group(1), m.group(2)
    if owner.lower() == "acme" and repo.lower() == "shopflow":
        raise ValueError("acme/shopflow is the built-in sample. Click 'Try sample' or paste a real GitHub URL.")
    return f"https://github.com/{owner}/{repo}", f"{owner}/{repo}"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="RepoAtlas API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CreateRepoRequest(BaseModel):
    url: str


class ChatMessageInput(BaseModel):
    role: str
    text: Optional[str] = None
    content: Optional[str] = None


class ChatRequest(BaseModel):
    message: str
    history: List[Dict[str, Any]] = []


ACTIVE_JOB_WINDOW = timedelta(minutes=3)


def _is_recently_active(repo: Repository) -> bool:
    last = repo.updated_at or repo.created_at
    if last is None:
        return False
    if last.tzinfo is not None:
        last = last.astimezone(timezone.utc).replace(tzinfo=None)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return now - last < ACTIVE_JOB_WINDOW


@app.post("/repos")
def create_repo(payload: CreateRepoRequest, db: Session = Depends(get_db)):
    try:
        canonical_url, repo_name = parse_github_url(payload.url)
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_url", "message": str(e)},
        )

    existing = (
        db.query(Repository)
        .filter(Repository.url == canonical_url)
        .order_by(Repository.created_at.desc())
        .first()
    )
    if existing is not None and existing.stage not in ("done", "error") and _is_recently_active(existing):
        # Already indexing this repo right now: reuse that job instead of starting a duplicate.
        # Jobs with no progress for a few minutes (e.g. the worker was stopped) are ignored.
        return {"repo_id": existing.id, "name": existing.name, "url": existing.url}

    repo = Repository(
        url=canonical_url,
        name=repo_name,
        branch="main",
        stage="cloning",
        embedding_status="pending",
        progress=5,
        files_count=0,
        functions_count=0,
        message=f"Queued {repo_name} for cloning…",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    if JOB_MODE == "request":
        return {"repo_id": repo.id, "name": repo.name, "url": repo.url, "start_indexing": True}

    try:
        if JOB_MODE == "thread":
            threading.Thread(target=process_repository_job, args=(repo.id,), daemon=True).start()
        else:
            from redis import Redis
            from rq import Queue

            redis_conn = Redis.from_url(REDIS_URL)
            q = Queue("default", connection=redis_conn)
            q.enqueue(process_repository_job, repo.id, job_timeout=300)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={"code": "queue_error", "message": f"Failed to enqueue job: {exc}"},
        )

    return {"repo_id": repo.id, "name": repo.name, "url": repo.url}


@app.post("/repos/{repo_id}/index")
def run_index(repo_id: str, db: Session = Depends(get_db)):
    """Runs the indexing job inside this request (JOB_MODE=request). The browser polls /status meanwhile."""
    if JOB_MODE != "request":
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Not available in this mode."})
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Repository job not found."})
    if repo.stage != "cloning" or (repo.progress or 0) > 5:
        # Already started or finished: don't run the same job twice.
        return {"repo_id": repo.id, "stage": repo.stage}
    db.close()
    started = time.monotonic()
    process_repository_job(repo_id)
    # Use the rest of this request (Vercel allows 300s) to start building search vectors.
    emb = embed_pending_chunks(repo_id, time_budget_s=max(0.0, 240.0 - (time.monotonic() - started)))
    return {"repo_id": repo_id, "stage": "finished", "embedding": emb}


@app.post("/repos/{repo_id}/embed")
def run_embed(repo_id: str):
    """Continue building search vectors (serverless mode). The app calls this until remaining == 0."""
    return embed_pending_chunks(repo_id, time_budget_s=240.0)


@app.get("/repos/{repo_id}/status")
def get_repo_status(repo_id: str, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Repository job not found."})

    return {
        "repo_id": repo.id,
        "name": repo.name,
        "branch": repo.branch,
        "stage": repo.stage,
        "embedding_status": repo.embedding_status,
        "progress": repo.progress,
        "files": repo.files_count,
        "functions": repo.functions_count,
        "message": repo.message,
        "error_code": repo.error_code,
    }


@app.get("/repos/{repo_id}/graph")
def get_repo_graph(repo_id: str, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Repository not found."})
    if repo.stage == "error":
        raise HTTPException(
            status_code=422,
            detail={"code": repo.error_code or "parse_failed", "message": repo.message},
        )

    components = db.query(RepoComponent).filter(RepoComponent.repo_id == repo_id).all()
    edges = db.query(RepoEdge).filter(RepoEdge.repo_id == repo_id).all()

    nodes_out = [
        {
            "id": c.node_id,
            "name": c.name,
            "label": c.label,
            "type": c.node_type,
            "path": c.path,
            "inferred": bool(c.inferred),
            "grouped": bool(c.grouped),
            "memberFiles": c.member_files or [],
            "evidence": c.evidence or [],
            "files": c.files_count,
            "functions": c.functions_count,
            "language": c.language,
            "icon": c.icon,
            "color": c.color,
            "topFiles": c.top_files or [],
            "keyFiles": c.key_files or [],
            "routes": c.routes or [],
            "dbModels": c.db_models or [],
            "description": c.description or "",
        }
        for c in components
    ]

    edges_out = [
        {
            "source": e.source,
            "target": e.target,
            "label": e.label,
            "symbols": e.symbols or [],
            "sourceFile": e.source_file or "",
            "targetFile": e.target_file or "",
            "evidence": e.evidence or [],
        }
        for e in edges
    ]

    graph_meta = repo.graph_data or {}
    return {
        "repo_id": repo.id,
        "name": repo.name,
        "url": repo.url,
        "branch": repo.branch,
        "files": repo.files_count,
        "functions": repo.functions_count,
        "embeddingStatus": repo.embedding_status,
        "embeddingDimension": repo.embedding_dimension,
        "techStack": repo.tech_stack or ["TypeScript", "Python"],
        "nodes": nodes_out,
        "edges": edges_out,
        "database": graph_meta.get("database", []),
    }


@app.get("/repos/{repo_id}/files")
def get_repo_files(repo_id: str, path: str = Query("", description="Optional path prefix"), db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Repository not found."})

    clean_prefix = path.strip("/")
    query = db.query(RepoFile).filter(RepoFile.repo_id == repo_id)
    if clean_prefix:
        query = query.filter(RepoFile.path.like(f"{clean_prefix}%"))

    entries = query.order_by(RepoFile.path.asc()).limit(1000).all()

    tree_items = [
        {
            "path": e.path,
            "name": e.path.split("/")[-1],
            "isDir": bool(e.is_dir),
            "depth": e.path.count("/"),
            "size": e.size,
            "functions": e.functions_count,
            "language": e.language,
        }
        for e in entries
    ]
    return {"repo_id": repo_id, "path": clean_prefix, "files": tree_items}


@app.get("/repos/{repo_id}/file")
def get_repo_file_content(repo_id: str, path: str = Query(..., description="File path inside repository"), db: Session = Depends(get_db)):
    clean_path = path.strip("/")
    file_row = (
        db.query(RepoFile)
        .filter(RepoFile.repo_id == repo_id, RepoFile.path == clean_path, RepoFile.is_dir == 0)
        .first()
    )
    if not file_row:
        file_row = (
            db.query(RepoFile)
            .filter(RepoFile.repo_id == repo_id, RepoFile.path.like(f"%{clean_path}"), RepoFile.is_dir == 0)
            .first()
        )
    if not file_row:
        raise HTTPException(status_code=404, detail={"code": "file_not_found", "message": f"File '{clean_path}' not found."})

    return {
        "repo_id": repo_id,
        "path": file_row.path,
        "language": file_row.language,
        "size": file_row.size,
        "functions": file_row.functions_count,
        "content": file_row.content or "",
        "metadata": file_row.metadata_json or {},
    }


@app.get("/repos/{repo_id}/search")
def search_repo_chunks(
    repo_id: str,
    q: str = Query(..., description="Semantic search query"),
    limit: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db),
):
    cfg = get_embedding_config()
    if not cfg["enabled"]:
        raise HTTPException(
            status_code=400,
            detail={"code": "embeddings_disabled", "message": "EMBEDDING_API_KEY is not configured."},
        )

    query_vecs, detected_dim = embed_texts([q], input_type="query")
    if not query_vecs:
        raise HTTPException(status_code=500, detail={"code": "embed_failed", "message": "Failed to embed query."})

    qvec = query_vecs[0]
    distance_col = RepoChunk.embedding.cosine_distance(qvec).label("distance")
    rows = (
        db.query(RepoChunk, distance_col)
        .filter(RepoChunk.repo_id == repo_id, RepoChunk.embedding.is_not(None))
        .order_by(distance_col.asc())
        .limit(limit)
        .all()
    )

    return {
        "repo_id": repo_id,
        "query": q,
        "provider": cfg["provider"],
        "model": cfg["model"],
        "dimension": detected_dim,
        "results": [
            {
                "symbol_name": chunk.symbol_name,
                "chunk_type": chunk.chunk_type,
                "file_path": chunk.file_path,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
                "component_id": chunk.component_id,
                "similarity": round(1.0 - float(dist), 4),
                "preview": chunk.content[:300],
            }
            for chunk, dist in rows
        ],
    }


@app.get("/repos/{repo_id}/onboarding")
def get_onboarding(repo_id: str, refresh: bool = False, db: Session = Depends(get_db)):
    """Guided tour + first-day checklist for someone new to the repo (built once, then cached)."""
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Repository not found."})
    if repo.stage != "done":
        raise HTTPException(status_code=409, detail={"code": "not_ready", "message": "Repository is still being mapped."})
    return get_or_build_onboarding(db, repo, refresh=refresh)


@app.post("/repos/{repo_id}/chat")
async def chat_with_repo(repo_id: str, payload: ChatRequest, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Repository not found."})

    components = db.query(RepoComponent).filter(RepoComponent.repo_id == repo_id).all()
    edges = db.query(RepoEdge).filter(RepoEdge.repo_id == repo_id).all()
    retrieved_chunks = retrieve_top_chunks(db, repo_id, payload.message, limit=12, edges=edges)

    return StreamingResponse(
        stream_repo_chat(repo, payload.message, payload.history, retrieved_chunks, components, edges),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
