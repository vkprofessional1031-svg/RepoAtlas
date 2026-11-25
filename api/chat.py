import json
import re
from collections import deque
from typing import Any, AsyncGenerator, Dict, List, Optional, Set, Tuple
import httpx
from sqlalchemy.orm import Session

from api.embeddings import embed_texts, get_embedding_config, get_llm_config
from api.models import RepoChunk, RepoComponent, RepoEdge, Repository

FLOW_KEYWORDS = re.compile(
    r"\b(flow|trace|journey|step[- ]by[- ]step|how\s+does\s+.*?\s+reach|request\s+path|pipeline|sequence|lifecycle|walk\s+through)\b",
    re.IGNORECASE,
)


def is_flow_question(message: str) -> bool:
    return bool(FLOW_KEYWORDS.search(message))


def retrieve_top_chunks(db: Session, repo_id: str, query: str, limit: int = 8) -> List[Tuple[RepoChunk, float]]:
    cfg = get_embedding_config()
    if cfg["enabled"]:
        try:
            qvecs, _ = embed_texts([query], input_type="query")
            if qvecs and qvecs[0]:
                dist_col = RepoChunk.embedding.cosine_distance(qvecs[0]).label("distance")
                rows = (
                    db.query(RepoChunk, dist_col)
                    .filter(RepoChunk.repo_id == repo_id, RepoChunk.embedding.is_not(None))
                    .order_by(dist_col.asc())
                    .limit(limit * 3)
                    .all()
                )
                if rows:
                    q_terms = {w.lower() for w in re.findall(r"[a-zA-Z0-9_]{3,}", query)}
                    reranked: List[Tuple[RepoChunk, float]] = []
                    for chunk, dist in rows:
                        base_sim = 1.0 - float(dist)
                        path_low = chunk.file_path.lower()
                        sym_low = chunk.symbol_name.lower()
                        bonus = 0.0
                        for term in q_terms:
                            if term in path_low or term in sym_low:
                                bonus += 0.03
                        # Prefer substantive code chunks over tiny 3-line metadata exports when scores are close
                        line_span = chunk.end_line - chunk.start_line + 1
                        if line_span >= 8 and chunk.symbol_name != "metadata":
                            bonus += 0.015
                        reranked.append((chunk, round(base_sim + bonus, 4)))
                    reranked.sort(key=lambda x: x[1], reverse=True)
                    return reranked[:limit]
        except Exception:
            pass

    # Fallback keyword retrieval if embeddings are disabled
    words = [w.lower() for w in re.findall(r"[a-zA-Z0-9_]{3,}", query)]
    all_chunks = db.query(RepoChunk).filter(RepoChunk.repo_id == repo_id).limit(400).all()
    scored: List[Tuple[RepoChunk, float]] = []
    for ch in all_chunks:
        hay = f"{ch.file_path} {ch.symbol_name} {ch.content}".lower()
        score = sum(2.0 if w in ch.symbol_name.lower() or w in ch.file_path.lower() else (1.0 if w in hay else 0.0) for w in words)
        if score > 0:
            scored.append((ch, score))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:limit] or [(c, 0.5) for c in all_chunks[:limit]]


def compute_flow_node_ids(
    question: str,
    retrieved_chunks: List[Tuple[RepoChunk, float]],
    components: List[RepoComponent],
    edges: List[RepoEdge],
) -> List[str]:
    """
    For flow questions ('explain the login flow', 'how does a request reach the database'),
    build an ordered path of node_ids connected along real edges in the repository graph.
    """
    if not is_flow_question(question) or not components:
        return []

    comp_by_id = {c.node_id: c for c in components}
    adj: Dict[str, List[str]] = {c.node_id: [] for c in components}
    for e in edges:
        if e.source in adj and e.target in comp_by_id and e.target not in adj[e.source]:
            adj[e.source].append(e.target)

    # Identify relevant components from the retrieved chunks and question keywords
    q_low = question.lower()
    rel_weights: Dict[str, float] = {c.node_id: 0.0 for c in components}
    for idx, (ch, score) in enumerate(retrieved_chunks):
        if ch.component_id in rel_weights:
            rel_weights[ch.component_id] += max(0.2, score) * (1.5 if idx < 4 else 1.0)

    for c in components:
        if c.name.lower() in q_low or c.node_id.lower() in q_low:
            rel_weights[c.node_id] += 3.0
        if ("database" in q_low or "db" in q_low or "postgres" in q_low or "login" in q_low or "auth" in q_low) and c.node_type == "database":
            rel_weights[c.node_id] += 2.5
        if ("login" in q_low or "auth" in q_low or "request" in q_low) and c.node_type in ("frontend", "api"):
            rel_weights[c.node_id] += 1.5

    # Choose start node (prefer a relevant frontend/entry node that has outgoing edges)
    fe_candidates = [
        c.node_id
        for c in components
        if c.node_type == "frontend" and adj.get(c.node_id)
    ]
    fe_candidates.sort(key=lambda nid: (rel_weights.get(nid, 0.0), len(adj.get(nid, []))), reverse=True)
    start_id = fe_candidates[0] if fe_candidates else max(comp_by_id.keys(), key=lambda nid: rel_weights.get(nid, 0.0))

    # Choose target sink (prefer database node if mentioned or relevant, else highest-weighted downstream service)
    db_candidates = [c.node_id for c in components if c.node_type == "database"]
    end_id: Optional[str] = db_candidates[0] if db_candidates else None

    # Find a directed path of length 3..5 along real edges using weighted BFS/DFS
    best_path: List[str] = [start_id]
    best_score = -1.0

    queue: deque[List[str]] = deque([[start_id]])
    while queue:
        path = queue.popleft()
        last = path[-1]
        if len(path) >= 2:
            path_score = sum(rel_weights.get(n, 0.1) for n in path) + len(path) * 0.8
            if end_id and last == end_id:
                path_score += 4.0
            # Bonus if path transitions frontend -> api/components -> service/lib -> database
            types_in_path = [comp_by_id[n].node_type for n in path]
            if len(set(types_in_path)) >= 2:
                path_score += 1.5
            if path_score > best_score:
                best_score = path_score
                best_path = path

        if len(path) >= 5:
            continue
        for nxt in adj.get(last, []):
            if nxt not in path:
                queue.append([*path, nxt])

    return best_path if len(best_path) >= 2 else []


def extract_citations_from_answer(
    answer_text: str,
    retrieved_chunks: List[Tuple[RepoChunk, float]],
    edges: List[RepoEdge],
    components: List[RepoComponent],
) -> List[Dict[str, Any]]:
    """
    Parse [file:line] or [file:start-end] citations from the LLM answer and match them to component node_ids.
    Also falls back to top retrieved chunks if a cited file matches.
    """
    file_to_comp: Dict[str, str] = {}
    comp_paths: List[Tuple[str, str]] = []
    db_node_id = next((c.node_id for c in components if c.node_type == "database"), components[0].node_id if components else "app")

    for ch, _ in retrieved_chunks:
        file_to_comp[ch.file_path] = ch.component_id

    for c in components:
        if c.path:
            comp_paths.append((c.path.lstrip("/"), c.node_id))
        for mf in c.member_files or []:
            file_to_comp[mf] = c.node_id

    comp_paths.sort(key=lambda x: len(x[0]), reverse=True)

    def resolve_node_id_for_file(fpath: str) -> str:
        clean = fpath.lstrip("/")
        if clean in file_to_comp:
            return file_to_comp[clean]
        for prefix, nid in comp_paths:
            if clean == prefix or clean.startswith(prefix + "/"):
                return nid
        for c in components:
            if clean in (c.evidence or []):
                return c.node_id
        return db_node_id

    citations: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, int]] = set()

    def add_citation(fpath: str, start_l: int, end_l: int) -> None:
        clean_f = fpath.lstrip("/[(`'\"")
        for ch, _ in retrieved_chunks:
            if ch.file_path == clean_f and (ch.start_line <= start_l <= ch.end_line or ch.start_line == start_l):
                end_l = max(end_l, ch.end_line)
                break
        key = (clean_f, start_l)
        if key not in seen:
            seen.add(key)
            citations.append({
                "file": clean_f,
                "start_line": start_l,
                "end_line": end_l,
                "node_id": resolve_node_id_for_file(clean_f),
            })

    # 1. Match explicit [path/to/file.ext:12] or [path/to/file.ext:12-34] (including Next.js dynamic route segments like [postId] or [...nextauth])
    pattern_direct = re.compile(r"([a-zA-Z0-9_()-]+/(?:[a-zA-Z0-9_.\[\]()-]+/)*[a-zA-Z0-9_.\[\]()-]+\.[a-zA-Z0-9]+):(\d+)(?:-(\d+))?")
    for m in pattern_direct.finditer(answer_text):
        fpath = m.group(1)
        start_l = int(m.group(2))
        end_l = int(m.group(3)) if m.group(3) else start_l
        add_citation(fpath, start_l, end_l)

    # 2. Match `path/to/file.ext` followed shortly by [file:12-34] or [line 12]
    pattern_split = re.compile(
        r"([a-zA-Z0-9_()-]+/(?:[a-zA-Z0-9_.\[\]()-]+/)*[a-zA-Z0-9_.\[\]()-]+\.[a-zA-Z0-9]+)[`\]\"']?\s*(?:\[file:|\[lines?\s*|:\s*)(\d+)(?:-(\d+))?"
    )
    for m in pattern_split.finditer(answer_text):
        fpath = m.group(1)
        start_l = int(m.group(2))
        end_l = int(m.group(3)) if m.group(3) else start_l
        add_citation(fpath, start_l, end_l)

    # 3. Match bare file paths mentioned in the answer that match a retrieved chunk
    pattern_file_only = re.compile(r"([a-zA-Z0-9_()-]+/(?:[a-zA-Z0-9_.\[\]()-]+/)*[a-zA-Z0-9_.\[\]()-]+\.[a-zA-Z0-9]+)")
    for m in pattern_file_only.finditer(answer_text):
        fpath = m.group(1).lstrip("/[(`'\"")
        if any(c["file"] == fpath for c in citations):
            continue
        for ch, _ in retrieved_chunks:
            if ch.file_path == fpath:
                add_citation(fpath, ch.start_line, ch.end_line)
                break

    # If the model output fewer than 2 explicit [file:line] citations, append top retrieved chunk citations
    if not citations:
        for ch, _ in retrieved_chunks[:3]:
            key = (ch.file_path, ch.start_line)
            if key not in seen:
                seen.add(key)
                citations.append({
                    "file": ch.file_path,
                    "start_line": ch.start_line,
                    "end_line": ch.end_line,
                    "node_id": ch.component_id,
                })

    return citations[:8]


def build_rag_prompt(
    repo: Repository,
    question: str,
    retrieved_chunks: List[Tuple[RepoChunk, float]],
    components: List[RepoComponent],
    edges: List[RepoEdge],
) -> Tuple[str, str]:
    comp_by_id = {c.node_id: c for c in components}
    relevant_comp_ids: Set[str] = {ch.component_id for ch, _ in retrieved_chunks if ch.component_id in comp_by_id}

    q_low = question.lower()
    for c in components:
        if (
            c.name.lower() in q_low
            or c.node_id.lower() in q_low
            or (c.node_type == "database" and any(k in q_low for k in ("database", "db", "postgres", "sql", "prisma", "depend")))
            or ("stripe" in q_low or "billing" in q_low or "subscription" in q_low)
        ):
            relevant_comp_ids.add(c.node_id)

    # Also include neighbor components connected to relevant_comp_ids
    relevant_edges: List[RepoEdge] = []
    for e in edges:
        if e.source in relevant_comp_ids or e.target in relevant_comp_ids:
            relevant_edges.append(e)

    comp_lines: List[str] = []
    for c in components:
        loc = f"Inferred from {len(c.evidence or [])} files: {', '.join((c.evidence or [])[:6])}" if c.inferred else (
            f"Grouped from {len(c.member_files or [])} files: {', '.join((c.member_files or [])[:6])}" if c.grouped else f"path={c.path}"
        )
        comp_lines.append(f"- Component `{c.name}` (id={c.node_id}, type={c.node_type}, {loc}, files={c.files_count}): {c.description}")

    edge_lines: List[str] = []
    for e in relevant_edges:
        src_name = comp_by_id[e.source].name if e.source in comp_by_id else e.source
        tgt_name = comp_by_id[e.target].name if e.target in comp_by_id else e.target
        ev_strs = []
        for ev in (e.evidence or [])[:5]:
            if ev.get("external") or ev.get("target_line") is None:
                ev_strs.append(f"[{ev['source_file']}:{ev['source_line']}] imports `{ev['symbol']}` from external `{ev['target_file']}`")
            else:
                ev_strs.append(f"[{ev['source_file']}:{ev['source_line']}] imports `{ev['symbol']}` defined at [{ev['target_file']}:{ev['target_line']}]")
        edge_lines.append(f"- Edge `{src_name}` ({e.source}) -> `{tgt_name}` ({e.target}) [symbols: {', '.join(e.symbols or [e.label])}]: " + "; ".join(ev_strs))

    chunk_blocks: List[str] = []
    for idx, (ch, score) in enumerate(retrieved_chunks, start=1):
        comp_name = comp_by_id[ch.component_id].name if ch.component_id in comp_by_id else ch.component_id
        chunk_blocks.append(
            f"--- CHUNK {idx}: [{ch.file_path}:{ch.start_line}-{ch.end_line}] "
            f"(symbol=`{ch.symbol_name}`, type={ch.chunk_type}, component=`{comp_name}` / {ch.component_id}, similarity={score}) ---\n"
            f"{ch.content}"
        )

    system_prompt = (
        "You are Atlas, an expert software architecture assistant for RepoAtlas.\n"
        "RULES:\n"
        "1. Answer ONLY from the provided repository architecture graph, dependency edge evidence, and code chunks.\n"
        "2. If something is not present in the provided context or you are unsure, explicitly state that it is not shown in the provided code.\n"
        "3. Cite every claim using exact bracketed file and line references in the format [path/to/file.ts:12] or [path/to/file.ts:12-34] (always put the real file path inside the brackets, never write literal '[file:12]').\n"
        "4. Be concise, technical, and directly name the components, functions, and files involved."
    )

    user_context_prompt = (
        f"Repository: {repo.name} (branch: {repo.branch})\n\n"
        f"=== ARCHITECTURE COMPONENTS ===\n"
        + "\n".join(comp_lines)
        + "\n\n=== DEPENDENCY EDGES & EXACT IMPORT EVIDENCE ===\n"
        + ("\n".join(edge_lines) if edge_lines else "No direct edges.")
        + "\n\n=== RETRIEVED CODE CHUNKS (TOP 8 FROM PGVECTOR) ===\n"
        + "\n\n".join(chunk_blocks)
        + f"\n\n=== USER QUESTION ===\n{question}\n\n"
        "Provide a clear, code-grounded answer citing every claim with [file:line]."
    )

    return system_prompt, user_context_prompt


async def stream_repo_chat(
    repo: Repository,
    message: str,
    history: List[Dict[str, str]],
    retrieved_chunks: List[Tuple[RepoChunk, float]],
    components: List[RepoComponent],
    edges: List[RepoEdge],
) -> AsyncGenerator[str, None]:
    llm_cfg = get_llm_config()
    system_prompt, user_context_prompt = build_rag_prompt(
        repo, message, retrieved_chunks, components, edges
    )
    flow_nodes = compute_flow_node_ids(message, retrieved_chunks, components, edges)

    messages_payload: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for h in (history or [])[-4:]:
        role = "assistant" if h.get("role") in ("atlas", "assistant") else "user"
        if h.get("text") or h.get("content"):
            messages_payload.append({"role": role, "content": (h.get("text") or h.get("content") or "")[:1500]})
    messages_payload.append({"role": "user", "content": user_context_prompt})

    full_answer: List[str] = []

    if flow_nodes:
        yield f"data: {json.dumps({'type': 'flow', 'node_ids': flow_nodes})}\n\n"

    provider = llm_cfg["provider"]
    model = llm_cfg["model"]

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            if provider == "ollama":
                async with client.stream(
                    "POST",
                    f"{llm_cfg['ollama_url']}/api/chat",
                    json={
                        "model": model,
                        "messages": messages_payload,
                        "stream": True,
                        "options": {"temperature": 0.1},
                    },
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        data = json.loads(line)
                        token = data.get("message", {}).get("content", "")
                        if token:
                            full_answer.append(token)
                            yield f"data: {json.dumps({'type': 'token', 'text': token})}\n\n"
                        if data.get("done"):
                            break
            elif provider == "openai":
                async with client.stream(
                    "POST",
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {llm_cfg['api_key']}"},
                    json={"model": model, "messages": messages_payload, "stream": True, "temperature": 0.1},
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        raw = line[6:].strip()
                        if raw == "[DONE]":
                            break
                        data = json.loads(raw)
                        token = data.get("choices", [{}])[0].get("delta", {}).get("content", "")
                        if token:
                            full_answer.append(token)
                            yield f"data: {json.dumps({'type': 'token', 'text': token})}\n\n"
            elif provider == "anthropic":
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": llm_cfg["api_key"],
                        "anthropic-version": "2023-06-01",
                    },
                    json={
                        "model": model,
                        "max_tokens": 1024,
                        "system": system_prompt,
                        "messages": [m for m in messages_payload if m["role"] != "system"],
                    },
                )
                resp.raise_for_status()
                text = resp.json().get("content", [{}])[0].get("text", "")
                full_answer.append(text)
                yield f"data: {json.dumps({'type': 'token', 'text': text})}\n\n"
    except Exception as exc:
        err_msg = f"Error generating response from {provider} ({model}): {exc}"
        full_answer.append(err_msg)
        yield f"data: {json.dumps({'type': 'token', 'text': err_msg})}\n\n"

    combined_text = "".join(full_answer)
    citations = extract_citations_from_answer(combined_text, retrieved_chunks, edges, components)

    done_payload = {
        "type": "done",
        "text": combined_text,
        "citations": citations,
        "node_ids": flow_nodes,
        "model": model,
        "provider": provider,
    }
    yield f"data: {json.dumps(done_payload)}\n\n"
