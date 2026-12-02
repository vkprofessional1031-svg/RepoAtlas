import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import httpx
from dotenv import load_dotenv
from backend.db import SessionLocal, init_db
from backend.models import Repository, RepoComponent, RepoChunk, RepoEdge, RepoFile
from backend.parser import parse_file, should_skip_path
from backend.graph_builder import build_architecture_graph, detect_tech_stack
from backend.embeddings import embed_texts, get_embedding_config

load_dotenv()

MAX_REPO_SIZE_MB = int(os.getenv("MAX_REPO_SIZE_MB", "200"))
# Serverless (JOB_MODE=request): finish the map first, embed code chunks in later short runs.
DEFER_EMBEDDINGS = os.getenv("JOB_MODE", "").strip().lower() == "request" or os.getenv("DEFER_EMBEDDINGS", "").strip() in ("1", "true")
MAX_REPO_SIZE_BYTES = MAX_REPO_SIZE_MB * 1024 * 1024


def _update_repo_status(
    db,
    repo: Repository,
    stage: str,
    progress: int,
    message: str,
    files_count: Optional[int] = None,
    functions_count: Optional[int] = None,
    error_code: Optional[str] = None,
    embedding_status: Optional[str] = None,
):
    repo.stage = stage
    repo.progress = progress
    repo.message = message
    if files_count is not None:
        repo.files_count = files_count
    if functions_count is not None:
        repo.functions_count = functions_count
    if error_code is not None:
        repo.error_code = error_code
    if embedding_status is not None:
        repo.embedding_status = embedding_status
    db.commit()


def _get_dir_size(path: Path) -> int:
    total = 0
    for root, dirs, files in os.walk(path):
        if ".git" in dirs:
            dirs.remove(".git")
        for f in files:
            fp = Path(root) / f
            if not fp.is_symlink():
                try:
                    total += fp.stat().st_size
                except OSError:
                    pass
    return total


def _check_github_metadata(owner_repo: str) -> Dict[str, Any]:
    token = os.getenv("GITHUB_TOKEN", "").strip()
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "RepoAtlas/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(f"https://api.github.com/repos/{owner_repo}", headers=headers)
            if resp.status_code == 200:
                return {"ok": True, "data": resp.json()}
            elif resp.status_code == 404:
                return {"ok": False, "code": "private_repo", "message": "Repository not found or is private."}
    except Exception:
        pass
    return {"ok": True, "data": {}}


def _download_tarball(owner_repo: str, branch: str, dest: Path) -> Optional[str]:
    """Download and extract a GitHub repo archive into `dest`. Returns an error message or None."""
    token = os.getenv("GITHUB_TOKEN", "").strip()
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "RepoAtlas/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    archive = dest.parent / "repo.tar.gz"
    try:
        with httpx.Client(timeout=120.0, follow_redirects=True) as client:
            # No ref = the default branch. (The branch name may be a guess if the metadata call was rate-limited.)
            with client.stream("GET", f"https://api.github.com/repos/{owner_repo}/tarball", headers=headers) as resp:
                if resp.status_code == 404:
                    return "Repository is private or does not exist on GitHub."
                if resp.status_code in (403, 429):
                    return "GitHub rate limit reached. Set GITHUB_TOKEN on the server, or try again later."
                if resp.status_code != 200:
                    return f"Failed to download repository (HTTP {resp.status_code})."
                size = 0
                with open(archive, "wb") as fh:
                    for part in resp.iter_bytes():
                        size += len(part)
                        if size > MAX_REPO_SIZE_BYTES:
                            return f"Repository exceeds the {MAX_REPO_SIZE_MB}MB limit."
                        fh.write(part)
        extract_dir = dest.parent / "extract"
        with tarfile.open(archive, "r:gz") as tar:
            if hasattr(tarfile, "data_filter"):
                tar.extractall(extract_dir, filter="data")
            else:
                for member in tar.getmembers():
                    target = (extract_dir / member.name).resolve()
                    if not str(target).startswith(str(extract_dir.resolve())) or member.issym() or member.islnk():
                        continue
                    tar.extract(member, extract_dir)
        roots = [p for p in extract_dir.iterdir() if p.is_dir()]
        if len(roots) != 1:
            return "Downloaded archive had an unexpected layout."
        roots[0].rename(dest)
        archive.unlink(missing_ok=True)
        return None
    except Exception as exc:
        return f"Failed to download repository: {str(exc)[:200]}"


def process_repository_job(repo_id: str):
    init_db()
    db = SessionLocal()
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        db.close()
        return

    temp_dir = Path(tempfile.mkdtemp(prefix=f"repoatlas_{repo_id}_"))
    try:
        _update_repo_status(db, repo, "cloning", 10, f"Cloning {repo.name}…")

        meta = _check_github_metadata(repo.name)
        if not meta.get("ok"):
            _update_repo_status(
                db,
                repo,
                "error",
                0,
                meta.get("message", "Repository not found or is private."),
                error_code=meta.get("code", "private_repo"),
            )
            return

        gh_data = meta.get("data") or {}
        if gh_data.get("private") and not os.getenv("GITHUB_TOKEN"):
            _update_repo_status(
                db,
                repo,
                "error",
                0,
                "Private repositories require a configured GITHUB_TOKEN.",
                error_code="private_repo",
            )
            return

        size_kb = gh_data.get("size", 0)
        if size_kb and size_kb * 1024 > MAX_REPO_SIZE_BYTES:
            _update_repo_status(
                db,
                repo,
                "error",
                0,
                f"Repository exceeds the {MAX_REPO_SIZE_MB}MB limit ({round(size_kb / 1024, 1)}MB).",
                error_code="too_large",
            )
            return

        if gh_data.get("default_branch"):
            repo.branch = gh_data["default_branch"]
            db.commit()

        clone_url = repo.url
        token = os.getenv("GITHUB_TOKEN", "").strip()
        if token and clone_url.startswith("https://github.com/"):
            clone_url = clone_url.replace("https://github.com/", f"https://x-access-token:{token}@github.com/", 1)

        if not shutil.which("git") or os.getenv("REPO_FETCH") == "tarball":
            # Serverless hosts (e.g. Vercel) have no git: download the source archive instead.
            err = _download_tarball(repo.name, repo.branch, temp_dir / "repo")
            if err:
                code = "private_repo" if "private" in err.lower() else ("rate_limited" if "rate limit" in err.lower() else "invalid_url")
                _update_repo_status(db, repo, "error", 0, err, error_code=code)
                return
        else:
            env = os.environ.copy()
            env["GIT_TERMINAL_PROMPT"] = "0"

            proc = subprocess.run(
                ["git", "clone", "--depth", "1", clone_url, str(temp_dir / "repo")],
                capture_output=True,
                text=True,
                timeout=120,
                env=env,
            )

            if proc.returncode != 0:
                stderr = (proc.stderr or "").lower()
                if "authentication failed" in stderr or "repository not found" in stderr or "could not read username" in stderr:
                    _update_repo_status(
                        db,
                        repo,
                        "error",
                        0,
                        "Repository is private or does not exist on GitHub.",
                        error_code="private_repo",
                    )
                else:
                    _update_repo_status(
                        db,
                        repo,
                        "error",
                        0,
                        f"Failed to clone repository: {(proc.stderr or 'git error').strip()[:200]}",
                        error_code="invalid_url",
                    )
                return

        repo_path = temp_dir / "repo"

        if (repo_path / ".git").exists():
            branch_proc = subprocess.run(
                ["git", "-C", str(repo_path), "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True,
                text=True,
            )
            if branch_proc.returncode == 0 and branch_proc.stdout.strip():
                repo.branch = branch_proc.stdout.strip()
                db.commit()

        dir_size = _get_dir_size(repo_path)
        if dir_size > MAX_REPO_SIZE_BYTES:
            _update_repo_status(
                db,
                repo,
                "error",
                0,
                f"Cloned repository size ({round(dir_size / (1024 * 1024), 1)}MB) exceeds the {MAX_REPO_SIZE_MB}MB limit.",
                error_code="too_large",
            )
            return

        _update_repo_status(db, repo, "parsing", 30, "Parsing AST with tree-sitter…")

        candidate_files: List[Tuple[Path, str]] = []
        dir_paths: List[str] = []

        for root, dirs, files in os.walk(repo_path):
            rel_root = Path(root).relative_to(repo_path)
            rel_parts = rel_root.parts
            dirs[:] = [
                d for d in sorted(dirs)
                if not should_skip_path((*rel_parts, d), d)
            ]
            for d in dirs:
                rel_d = str((rel_root / d)).replace("\\", "/")
                if not rel_d.startswith("."):
                    dir_paths.append(rel_d)

            for fname in sorted(files):
                if should_skip_path(rel_parts, fname):
                    continue
                fpath = Path(root) / fname
                if fpath.is_symlink():
                    continue
                rel_f = str((rel_root / fname)).replace("\\", "/")
                candidate_files.append((fpath, rel_f))

        parsed_files: List[Dict[str, Any]] = []
        total_candidates = max(1, len(candidate_files))
        running_functions = 0

        for i, (fpath, rel_f) in enumerate(candidate_files):
            info = parse_file(fpath, rel_f)
            if info:
                parsed_files.append(info)
                running_functions += info.get("functions_count", 0)
            if i % 25 == 0 or i == total_candidates - 1:
                pct = 30 + int((i + 1) / total_candidates * 30)
                _update_repo_status(
                    db,
                    repo,
                    "parsing",
                    min(60, pct),
                    f"Parsed {len(parsed_files)} files · {running_functions} functions",
                    files_count=len(parsed_files),
                    functions_count=running_functions,
                )

        if not parsed_files:
            _update_repo_status(
                db,
                repo,
                "error",
                0,
                "No supported source files found in repository.",
                error_code="parse_failed",
            )
            return

        _update_repo_status(
            db,
            repo,
            "graphing",
            72,
            "Resolving imports and building component graph…",
            files_count=len(parsed_files),
            functions_count=running_functions,
        )

        graph = build_architecture_graph(repo_path, parsed_files)
        tech_stack = detect_tech_stack(repo_path, parsed_files)
        # Dedupe chunks by exact span so the same code is never embedded twice
        _seen_spans = set()
        code_chunks = []
        for _ch in graph.get("chunks", []):
            _key = (_ch["file_path"], _ch["start_line"], _ch["end_line"], _ch.get("chunk_type"))
            if _key in _seen_spans:
                continue
            _seen_spans.add(_key)
            code_chunks.append(_ch)

        # Clear previous components/chunks/edges/files for this repo if re-run
        db.query(RepoChunk).filter(RepoChunk.repo_id == repo.id).delete()
        db.query(RepoComponent).filter(RepoComponent.repo_id == repo.id).delete()
        db.query(RepoEdge).filter(RepoEdge.repo_id == repo.id).delete()
        db.query(RepoFile).filter(RepoFile.repo_id == repo.id).delete()

        for node in graph["nodes"]:
            comp = RepoComponent(
                repo_id=repo.id,
                node_id=node["id"],
                name=node["name"],
                label=node["label"],
                node_type=node["type"],
                path=node.get("path"),
                inferred=bool(node.get("inferred", False)),
                grouped=bool(node.get("grouped", False)),
                member_files=node.get("memberFiles", []),
                evidence=node.get("evidence", []),
                files_count=node["files"],
                functions_count=node.get("functions", 0),
                language=node["language"],
                icon=node["icon"],
                color=node["color"],
                top_files=node.get("topFiles", []),
                key_files=node.get("keyFiles", []),
                routes=node.get("routes", []),
                db_models=node.get("dbModels", []),
                description=node.get("description", ""),
            )
            db.add(comp)

        for edge in graph["edges"]:
            db_edge = RepoEdge(
                repo_id=repo.id,
                source=edge["source"],
                target=edge["target"],
                label=edge["label"],
                symbols=edge.get("symbols", []),
                source_file=edge.get("sourceFile", ""),
                target_file=edge.get("targetFile", ""),
                evidence=edge.get("evidence", []),
            )
            db.add(db_edge)

        # Embedding stage: embed function/class chunks via real provider or mark stage "skipped"
        emb_cfg = get_embedding_config()
        chunk_vectors: Optional[List[List[float]]] = None

        if emb_cfg["enabled"] and code_chunks and DEFER_EMBEDDINGS:
            # Serverless: show the map now; vectors are built afterwards by embed_pending_chunks().
            repo.embedding_status = "pending"
        elif emb_cfg["enabled"] and code_chunks:
            _update_repo_status(
                db,
                repo,
                "embedding",
                88,
                f"Embedding {len(code_chunks)} code chunks with {emb_cfg['provider']} ({emb_cfg['model']})…",
                files_count=len(parsed_files),
                functions_count=running_functions,
                embedding_status="running",
            )
            chunk_texts = [
                f"# {c['file_path']}:{c['start_line']}-{c['end_line']} ({c['component_id']})\n{c['content']}"
                for c in code_chunks
            ]
            try:
                chunk_vectors, detected_dim = embed_texts(chunk_texts)
                repo.embedding_status = "done" if chunk_vectors else "skipped"
                repo.embedding_dimension = detected_dim if chunk_vectors else None
            except Exception as emb_err:
                chunk_vectors = None
                repo.embedding_status = "skipped"
                _update_repo_status(
                    db,
                    repo,
                    "skipped",
                    90,
                    f"Embedding skipped ({str(emb_err)[:100]})",
                    files_count=len(parsed_files),
                    functions_count=running_functions,
                    embedding_status="skipped",
                )
        else:
            _update_repo_status(
                db,
                repo,
                "skipped",
                90,
                "Embedding skipped (no embedding provider configured)",
                files_count=len(parsed_files),
                functions_count=running_functions,
                embedding_status="skipped",
            )

        for idx, ch in enumerate(code_chunks):
            vec = chunk_vectors[idx] if (chunk_vectors and idx < len(chunk_vectors)) else None
            db.add(
                RepoChunk(
                    repo_id=repo.id,
                    component_id=ch["component_id"],
                    file_path=ch["file_path"],
                    symbol_name=ch["symbol_name"],
                    chunk_type=ch.get("chunk_type", "function"),
                    start_line=ch["start_line"],
                    end_line=ch["end_line"],
                    content=ch["content"],
                    embedding=vec,
                )
            )

        for dpath in dir_paths:
            db.add(
                RepoFile(
                    repo_id=repo.id,
                    path=dpath,
                    is_dir=1,
                    size=0,
                    functions_count=0,
                    language="Folder",
                    content=None,
                )
            )

        for pf in parsed_files:
            db.add(
                RepoFile(
                    repo_id=repo.id,
                    path=pf["path"],
                    is_dir=0,
                    size=pf.get("size", 0),
                    functions_count=pf.get("functions_count", 0),
                    language=pf.get("language", "Text"),
                    content=pf.get("content", ""),
                    metadata_json={
                        "exports": pf.get("exports", [])[:20],
                        "functions": pf.get("functions", [])[:20],
                        "classes": pf.get("classes", [])[:20],
                        "routes": pf.get("routes", [])[:15],
                    },
                )
            )

        repo.tech_stack = tech_stack
        repo.graph_data = {
            "nodes": graph["nodes"],
            "edges": graph["edges"],
            "database": graph["database"],
        }
        repo.stage = "done"
        repo.progress = 100
        repo.message = "Architecture map ready" + (" (embeddings skipped)" if repo.embedding_status == "skipped" else "")
        repo.error_code = None
        db.commit()

    except Exception as exc:
        db.rollback()
        try:
            repo = db.query(Repository).filter(Repository.id == repo_id).first()
            if repo:
                _update_repo_status(
                    db,
                    repo,
                    "error",
                    0,
                    f"Failed to parse repository: {str(exc)[:180]}",
                    error_code="parse_failed",
                )
        except Exception:
            pass
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
        db.close()


def _chunk_text(c: RepoChunk) -> str:
    return f"# {c.file_path}:{c.start_line}-{c.end_line} ({c.component_id})\n{c.content}"


def embed_pending_chunks(repo_id: str, time_budget_s: float = 240.0) -> Dict[str, Any]:
    """Embed chunks that have no vector yet, batch by batch, until done or out of time.
    Safe to call repeatedly; each call continues where the last one stopped."""
    import time as _time

    start = _time.monotonic()
    cfg = get_embedding_config()
    db = SessionLocal()
    try:
        repo = db.query(Repository).filter(Repository.id == repo_id).first()
        if not repo:
            return {"status": "not_found", "remaining": 0}
        if not cfg["enabled"]:
            repo.embedding_status = "skipped"
            db.commit()
            return {"status": "skipped", "remaining": 0}

        batch_size = int(os.getenv("EMBEDDING_BATCH_SIZE", "64"))
        while _time.monotonic() - start < time_budget_s:
            pending = (
                db.query(RepoChunk)
                .filter(RepoChunk.repo_id == repo_id, RepoChunk.embedding.is_(None))
                .order_by(RepoChunk.id)
                .limit(batch_size)
                .all()
            )
            if not pending:
                break
            vectors, dim = embed_texts([_chunk_text(c) for c in pending])
            if not vectors:
                break
            for c, v in zip(pending, vectors):
                c.embedding = v
            repo.embedding_dimension = dim
            repo.embedding_status = "running"
            db.commit()

        remaining = (
            db.query(RepoChunk)
            .filter(RepoChunk.repo_id == repo_id, RepoChunk.embedding.is_(None))
            .count()
        )
        repo.embedding_status = "done" if remaining == 0 else "pending"
        db.commit()
        return {"status": repo.embedding_status, "remaining": remaining}
    except Exception as exc:
        db.rollback()
        return {"status": "pending", "remaining": -1, "error": str(exc)[:200]}
    finally:
        db.close()
