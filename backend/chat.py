import json
import logging
import os
import re
from collections import deque
from typing import Any, AsyncGenerator, Dict, List, Optional, Set, Tuple
import httpx
from sqlalchemy.orm import Session

from backend.embeddings import embed_texts, get_embedding_config, get_llm_config
from backend.models import RepoChunk, RepoComponent, RepoEdge, Repository

FLOW_KEYWORDS = re.compile(
    r"\b(flow|trace|journey|step[- ]by[- ]step|how\s+does\s+.*?\s+reach|request\s+path|pipeline|sequence|lifecycle|walk\s+through)\b",
    re.IGNORECASE,
)


def is_flow_question(message: str) -> bool:
    return bool(FLOW_KEYWORDS.search(message))


logger = logging.getLogger("repoatlas.chat")

# Ollama's default context window is small (2-4k tokens) and it silently drops the START of
# long prompts (system rules, components, edges). Give it room and keep the prompt within budget.
LLM_NUM_CTX = int(os.getenv("LLM_NUM_CTX", "16384"))
MAX_CHUNK_CHARS = 4500
MIN_CHUNK_CHARS = 1200
# Hosted free tiers have per-minute token limits, so the code budget is configurable.
MAX_TOTAL_CHUNK_CHARS = int(os.getenv("CHAT_CONTEXT_CHARS", "34000"))


def numbered_excerpt(content: str, start_line: int, terms: Set[str], cap: int) -> str:
    """Prefix every line with its real line number (helps exact citations). If the chunk is too
    long, keep the first lines plus windows around lines that match the question's terms,
    instead of blindly cutting the end off."""
    lines = content.splitlines()
    numbered = [f"{start_line + i}| {ln}" for i, ln in enumerate(lines)]
    full = "\n".join(numbered)
    if len(full) <= cap:
        return full
    keep: Set[int] = set(range(min(8, len(lines))))
    for i, ln in enumerate(lines):
        low = ln.lower()
        if any(t in low for t in terms):
            keep.update(range(max(0, i - 3), min(len(lines), i + 5)))
    out: List[str] = []
    used = 0
    prev = -1
    for i in sorted(keep):
        if i != prev + 1 and prev >= 0:
            out.append(f"… (lines {start_line + prev + 1}-{start_line + i - 1} omitted)")
        line = numbered[i]
        if used + len(line) > cap:
            out.append("… (rest of chunk omitted)")
            break
        out.append(line)
        used += len(line) + 1
        prev = i
    return "\n".join(out)

# Query expansion so "login" also finds auth/session code, "database" finds db/prisma, etc.
SYNONYMS = {
    "login": ["auth", "signin", "session", "nextauth"],
    "signin": ["auth", "login", "session"],
    "auth": ["login", "session", "signin", "nextauth"],
    "authentication": ["auth", "login", "session"],
    "database": ["db", "prisma", "sql", "schema", "model"],
    "db": ["database", "prisma", "schema"],
    "subscription": ["stripe", "billing", "plan", "checkout", "webhook"],
    "subscriptions": ["stripe", "billing", "plan", "checkout", "webhook"],
    "billing": ["stripe", "subscription", "plan", "checkout"],
    "payment": ["stripe", "checkout", "billing"],
    "payments": ["stripe", "checkout", "billing"],
    "stripe": ["webhook", "checkout", "billing", "subscription"],
}
STOPWORDS = {"the", "and", "for", "how", "what", "where", "are", "does", "this", "that", "explain", "with", "from", "handled", "depends", "work", "works"}


def query_terms(query: str) -> Set[str]:
    terms = {w.lower() for w in re.findall(r"[a-zA-Z0-9_]{3,}", query)} - STOPWORDS
    for t in list(terms):
        terms.update(SYNONYMS.get(t, []))
    return terms

SUMMARY_PENALTY = 0.06
MAX_CHUNKS_PER_FILE = 3


def _contains(outer: RepoChunk, inner: RepoChunk) -> bool:
    return (
        outer.file_path == inner.file_path
        and outer.start_line <= inner.start_line
        and inner.end_line <= outer.end_line
    )


def _rerank(query: str, rows: List[Tuple[RepoChunk, float]]) -> List[Tuple[RepoChunk, float]]:
    """rows hold (chunk, similarity). Adds small keyword bonuses and penalizes file summaries."""
    q_terms = query_terms(query)
    out: List[Tuple[RepoChunk, float]] = []
    for chunk, sim in rows:
        path_low = chunk.file_path.lower()
        sym_low = (chunk.symbol_name or "").lower()
        bonus = 0.0
        for term in q_terms:
            if term in path_low or term in sym_low:
                bonus += 0.03
        span = chunk.end_line - chunk.start_line + 1
        if chunk.chunk_type == "file_summary":
            bonus -= SUMMARY_PENALTY
        elif span >= 8 and sym_low != "metadata":
            bonus += 0.015
        out.append((chunk, round(sim + bonus, 4)))
    out.sort(key=lambda x: x[1], reverse=True)
    return out


def select_diverse(ranked: List[Tuple[RepoChunk, float]], limit: int) -> List[Tuple[RepoChunk, float]]:
    """Pick top chunks with at most MAX_CHUNKS_PER_FILE per file, skipping exact duplicates
    and chunks fully contained in an already-selected chunk of the same file."""
    selected: List[Tuple[RepoChunk, float]] = []
    per_file: Dict[str, int] = {}
    seen_spans: Set[Tuple[str, int, int]] = set()
    for chunk, score in ranked:
        key = (chunk.file_path, chunk.start_line, chunk.end_line)
        if key in seen_spans:
            continue
        if per_file.get(chunk.file_path, 0) >= MAX_CHUNKS_PER_FILE:
            continue
        if any(_contains(sel, chunk) for sel, _ in selected):
            continue
        seen_spans.add(key)
        per_file[chunk.file_path] = per_file.get(chunk.file_path, 0) + 1
        selected.append((chunk, score))
        if len(selected) >= limit:
            break
    return selected


def add_edge_definition_chunks(
    db: Session,
    repo_id: str,
    selected: List[Tuple[RepoChunk, float]],
    edges: List[RepoEdge],
    max_extra: int = 4,
    one_hop: bool = False,
) -> List[Tuple[RepoChunk, float]]:
    """For edges between components already present in `selected`, include the chunk that
    defines each imported symbol (target_file:target_line) if it is not already selected.
    With one_hop=True (flow questions) also follow edges OUT of selected components, so the
    function a flow goes through (e.g. run_pipeline) is shown, not guessed."""
    comp_ids = {ch.component_id for ch, _ in selected}
    inner = [e for e in edges if e.source in comp_ids and e.target in comp_ids]
    outer = [e for e in edges if one_hop and e.source in comp_ids and e.target not in comp_ids]
    wanted: List[Tuple[str, int]] = []
    for e in inner + outer:
        if True:
            for ev in e.evidence or []:
                tf, tl = ev.get("target_file"), ev.get("target_line")
                if ev.get("external") or not tf or not tl:
                    continue
                if (tf, tl) not in wanted:
                    wanted.append((tf, tl))
    if not wanted:
        return selected
    result = list(selected)
    min_score = min((s for _, s in selected), default=0.5)
    added = 0
    for tf, tl in wanted:
        if added >= max_extra:
            break
        if any(ch.file_path == tf and ch.start_line <= tl <= ch.end_line for ch, _ in result):
            continue
        cand = (
            db.query(RepoChunk)
            .filter(
                RepoChunk.repo_id == repo_id,
                RepoChunk.file_path == tf,
                RepoChunk.start_line <= tl,
                RepoChunk.end_line >= tl,
                RepoChunk.chunk_type != "file_summary",
            )
            .order_by((RepoChunk.end_line - RepoChunk.start_line).asc())
            .first()
        )
        if cand is not None:
            result.append((cand, round(min_score - 0.01, 4)))
            added += 1
    return result


def keyword_candidates(db: Session, repo_id: str, query: str, qvec: List[float], limit: int = 30) -> List[Tuple[RepoChunk, float]]:
    """Chunks whose file path or symbol matches a query term (incl. synonyms). Scored with the
    same cosine similarity so they compete fairly with the pure vector results."""
    terms = [t for t in query_terms(query) if len(t) >= 3]
    if not terms:
        return []
    from sqlalchemy import or_, func

    conds = []
    for t in terms:
        conds.append(func.lower(RepoChunk.file_path).contains(t))
        conds.append(func.lower(RepoChunk.symbol_name).contains(t))
    dist_col = RepoChunk.embedding.cosine_distance(qvec).label("distance")
    rows = (
        db.query(RepoChunk, dist_col)
        .filter(RepoChunk.repo_id == repo_id, RepoChunk.embedding.is_not(None), or_(*conds))
        .order_by(dist_col.asc())
        .limit(limit)
        .all()
    )
    return [(c, 1.0 - float(d)) for c, d in rows]


def hub_chunks(db: Session, repo_id: str, edges: List[RepoEdge], limit: int = 2) -> List[RepoChunk]:
    """Functions that wire several components together (e.g. an orchestrator's run_pipeline).
    Found by counting how many symbols imported from OTHER components appear in each chunk."""
    symbols_by_file: Dict[str, Set[str]] = {}
    for e in edges:
        for ev in e.evidence or []:
            src, sym = ev.get("source_file"), ev.get("symbol")
            if src and sym and not ev.get("external"):
                symbols_by_file.setdefault(src, set()).add(sym)
    hub_files = [f for f, syms in symbols_by_file.items() if len(syms) >= 3]
    if not hub_files:
        return []
    scored: List[Tuple[int, int, RepoChunk]] = []
    for ch in (
        db.query(RepoChunk)
        .filter(RepoChunk.repo_id == repo_id, RepoChunk.file_path.in_(hub_files), RepoChunk.chunk_type != "file_summary")
        .all()
    ):
        syms = symbols_by_file.get(ch.file_path, set())
        hits = sum(1 for s in syms if re.search(r"(?<![A-Za-z0-9_])" + re.escape(s) + r"\s*\(", ch.content or ""))
        if hits >= 3:
            scored.append((hits, -(ch.end_line - ch.start_line), ch))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [ch for _, _, ch in scored[:limit]]


def retrieve_top_chunks(
    db: Session,
    repo_id: str,
    query: str,
    limit: int = 12,
    edges: Optional[List[RepoEdge]] = None,
) -> List[Tuple[RepoChunk, float]]:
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
                    .limit(limit * 5)
                    .all()
                )
                if rows:
                    candidates = {(c.file_path, c.start_line, c.end_line, c.chunk_type): (c, 1.0 - float(d)) for c, d in rows}
                    for kc, ksim in keyword_candidates(db, repo_id, query, qvecs[0]):
                        candidates.setdefault((kc.file_path, kc.start_line, kc.end_line, kc.chunk_type), (kc, ksim))
                    ranked = _rerank(query, list(candidates.values()))
                    selected = select_diverse(ranked, limit)
                    if edges:
                        flow = is_flow_question(query)
                        if flow:
                            top = max((sc for _, sc in selected), default=0.7)
                            for hub in hub_chunks(db, repo_id, edges):
                                hub._is_hub = True  # transient marker for the prompt (not stored)
                                selected = [(sel, sc) for sel, sc in selected if not _contains(hub, sel)]
                                selected.insert(0, (hub, round(top + 0.01, 4)))
                        selected = add_edge_definition_chunks(
                            db, repo_id, selected, edges, max_extra=6 if flow else 4, one_hop=flow
                        )
                    return selected
        except Exception:
            logger.exception("Vector retrieval failed; falling back to keyword retrieval")

    words = [w.lower() for w in re.findall(r"[a-zA-Z0-9_]{3,}", query)]
    all_chunks = db.query(RepoChunk).filter(RepoChunk.repo_id == repo_id).all()
    scored: List[Tuple[RepoChunk, float]] = []
    for ch in all_chunks:
        hay = f"{ch.file_path} {ch.symbol_name} {ch.content}".lower()
        score = sum(
            2.0 if (w in (ch.symbol_name or "").lower() or w in ch.file_path.lower()) else (1.0 if w in hay else 0.0)
            for w in words
        )
        if ch.chunk_type == "file_summary":
            score -= 0.5
        if score > 0:
            scored.append((ch, score))
    scored.sort(key=lambda x: x[1], reverse=True)
    selected = select_diverse(scored, limit)
    if edges and selected:
        selected = add_edge_definition_chunks(db, repo_id, selected, edges)
    return selected or [(c, 0.5) for c in all_chunks[:limit]]


DB_WORDS = re.compile(r"\b(database|db|postgres(?:ql)?|prisma|sql|orm|redis)\b", re.IGNORECASE)


def mentioned_node_ids(answer_text: str, citations: List[Dict[str, Any]], components: List[RepoComponent]) -> List[str]:
    """Components the answer actually talks about, in order of first appearance."""
    positions: Dict[str, int] = {}
    low = answer_text.lower()
    for idx, c in enumerate(citations):
        nid = c.get("node_id")
        if nid and nid not in positions:
            pos = low.find(c["file"].lower())
            positions[nid] = pos if pos >= 0 else 10_000 + idx
    for comp in components:
        for needle in (comp.name.lower(), f"`{comp.node_id.lower()}`", f"({comp.node_id.lower()})"):
            pos = low.find(needle)
            if pos >= 0:
                positions[comp.node_id] = min(positions.get(comp.node_id, pos), pos)
        if comp.node_type == "database" and comp.node_id not in positions:
            m = DB_WORDS.search(answer_text)
            if m:
                positions[comp.node_id] = m.start()
    return [nid for nid, _ in sorted(positions.items(), key=lambda kv: kv[1])]


def compute_flow_node_ids(
    question: str,
    answer_text: str,
    citations: List[Dict[str, Any]],
    components: List[RepoComponent],
    edges: List[RepoEdge],
) -> List[str]:
    """Ordered path along real graph edges, using ONLY components the answer mentions/cites."""
    if not is_flow_question(question) or not components:
        return []
    mentioned = mentioned_node_ids(answer_text, citations, components)
    allowed = set(mentioned)
    if len(allowed) < 2:
        return []
    order = {nid: i for i, nid in enumerate(mentioned)}
    adj: Dict[str, List[str]] = {nid: [] for nid in allowed}
    for e in edges:
        if e.source in allowed and e.target in allowed and e.target not in adj[e.source]:
            adj[e.source].append(e.target)
    for nid in adj:
        adj[nid].sort(key=lambda n: order[n])

    best: List[str] = []

    def dfs(path: List[str]) -> None:
        nonlocal best
        if len(path) > len(best) or (
            len(path) == len(best) and sum(order[n] for n in path) < sum(order[n] for n in best)
        ):
            best = list(path)
        for nxt in adj[path[-1]]:
            if nxt not in path:
                path.append(nxt)
                dfs(path)
                path.pop()

    for start in mentioned:
        dfs([start])
    return best if len(best) >= 2 else []


CITATION_RE = re.compile(
    r"([A-Za-z0-9_@.()\[\]-]+(?:/[A-Za-z0-9_@.()\[\]-]+)*\.[A-Za-z0-9]+):(\d+)(?:\s*-\s*(\d+))?"
)


def _clean_path(raw: str) -> str:
    p = raw.strip().strip("`'\"")
    # The model wraps citations as [path:line]. Strip ONE leading "[" that is not part of a
    # Next.js dynamic segment (those look like "[postId]" and are always followed by "]").
    if p.startswith("[") and not re.match(r"^\[[^\]/]+\]", p):
        p = p[1:]
    return p.lstrip("/")


def allowed_spans(
    retrieved_chunks: List[Tuple[RepoChunk, float]], edges: List[RepoEdge]
) -> Dict[str, List[Tuple[int, int]]]:
    """Line ranges the model was actually shown: retrieved chunks + edge evidence lines in the prompt."""
    spans: Dict[str, List[Tuple[int, int]]] = {}
    for ch, _ in retrieved_chunks:
        spans.setdefault(ch.file_path, []).append((ch.start_line, ch.end_line))
    for e in edges:
        for ev in (e.evidence or [])[:5]:
            if ev.get("source_file") and ev.get("source_line"):
                spans.setdefault(ev["source_file"], []).append((ev["source_line"], ev["source_line"]))
            if not ev.get("external") and ev.get("target_file") and ev.get("target_line"):
                spans.setdefault(ev["target_file"], []).append((ev["target_line"], ev["target_line"]))
    return spans


def extract_citations_from_answer(
    answer_text: str,
    retrieved_chunks: List[Tuple[RepoChunk, float]],
    edges: List[RepoEdge],
    components: List[RepoComponent],
) -> List[Dict[str, Any]]:
    """Parse [file:line] / [file:start-end] citations exactly as written, and keep only those
    that fall inside context the model was shown (retrieved chunks or edge evidence lines)."""
    file_to_comp: Dict[str, str] = {}
    comp_paths: List[Tuple[str, str]] = []
    for c in components:
        if c.path:
            comp_paths.append((c.path.strip("/"), c.node_id))
        for mf in c.member_files or []:
            file_to_comp[mf] = c.node_id
    for ch, _ in retrieved_chunks:
        file_to_comp[ch.file_path] = ch.component_id
    comp_paths.sort(key=lambda x: len(x[0]), reverse=True)

    def node_for(fpath: str) -> Optional[str]:
        if fpath in file_to_comp:
            return file_to_comp[fpath]
        for prefix, nid in comp_paths:
            if prefix and (fpath == prefix or fpath.startswith(prefix + "/")):
                return nid
        return None

    spans = allowed_spans(retrieved_chunks, edges)
    citations: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, int, int]] = set()
    dropped: List[str] = []

    for m in CITATION_RE.finditer(answer_text):
        fpath = _clean_path(m.group(1))
        start_l = int(m.group(2))
        end_l = int(m.group(3)) if m.group(3) else start_l
        if end_l < start_l:
            start_l, end_l = end_l, start_l
        file_spans = spans.get(fpath)
        if not file_spans or not any(s <= start_l and end_l <= e for s, e in file_spans):
            # Allow a range that overlaps shown context, clamped to it (model sometimes rounds ranges).
            overlap = [(s, e) for s, e in (file_spans or []) if s <= end_l and start_l <= e]
            if not overlap:
                dropped.append(f"{fpath}:{start_l}-{end_l}")
                continue
            s, e = overlap[0]
            start_l, end_l = max(start_l, s), min(end_l, e)
        key = (fpath, start_l, end_l)
        if key in seen:
            continue
        seen.add(key)
        citations.append({
            "file": fpath,
            "start_line": start_l,
            "end_line": end_l,
            "node_id": node_for(fpath),
        })

    if dropped:
        logger.warning("Dropped %d citation(s) outside retrieved context: %s", len(dropped), ", ".join(dropped[:10]))

    # Symbol grounding: if the answer names a symbol defined in the shown context (e.g. `authOptions`)
    # but never cited its file, cite the definition so the claim is still traceable.
    cited_files = {c["file"] for c in citations}
    definitions: Dict[str, Tuple[str, int, int]] = {}
    for ch, _ in retrieved_chunks:
        sym = (ch.symbol_name or "").split(" ")[0]
        if ch.chunk_type != "file_summary" and len(sym) >= 4 and sym not in definitions:
            definitions[sym] = (ch.file_path, ch.start_line, ch.end_line)
    for e in edges:
        for ev in (e.evidence or [])[:5]:
            sym = ev.get("symbol") or ""
            if len(sym) >= 4 and not ev.get("external") and ev.get("target_file") and ev.get("target_line") and sym not in definitions:
                definitions[sym] = (ev["target_file"], ev["target_line"], ev["target_line"])
    for sym, (fpath, s_l, e_l) in definitions.items():
        if fpath in cited_files:
            continue
        if re.search(r"(?<![A-Za-z0-9_])" + re.escape(sym) + r"(?![A-Za-z0-9_])", answer_text):
            citations.append({"file": fpath, "start_line": s_l, "end_line": e_l, "node_id": node_for(fpath)})
            cited_files.add(fpath)

    if not citations:
        for ch, _ in retrieved_chunks[:3]:
            citations.append({
                "file": ch.file_path,
                "start_line": ch.start_line,
                "end_line": ch.end_line,
                "node_id": ch.component_id,
            })

    return citations[:12]


DEPENDS_RE = re.compile(r"\b(depend\w*|uses?|using|calls?|imports?|relies|connected to)\b", re.IGNORECASE)


def dependents_section(question: str, components: List[RepoComponent], edges: List[RepoEdge]) -> str:
    """For 'what depends on X' questions, give the model the COMPLETE list from the graph so it
    can't silently skip a component."""
    if not DEPENDS_RE.search(question):
        return ""
    q_low = question.lower()
    comp_by_id = {c.node_id: c for c in components}
    targets = [
        c for c in components
        if c.name.lower() in q_low
        or c.node_id.lower() in q_low
        or (c.node_type == "database" and DB_WORDS.search(question))
    ]
    lines: List[str] = []
    for t in targets:
        srcs = sorted({e.source for e in edges if e.target == t.node_id and e.source in comp_by_id})
        if srcs:
            names = ", ".join(f"`{comp_by_id[s].name}` ({s})" for s in srcs)
            lines.append(f"- `{t.name}` ({t.node_id}) is depended on by {len(srcs)} components: {names}")
    if not lines:
        return ""
    return "\n\n=== COMPLETE DEPENDENT LIST FROM THE GRAPH (mention every one) ===\n" + "\n".join(lines)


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
    terms = query_terms(question)
    # Every retrieved chunk is shown; long ones are trimmed to the lines that matter.
    cap = max(MIN_CHUNK_CHARS, min(MAX_CHUNK_CHARS, MAX_TOTAL_CHUNK_CHARS // max(1, len(retrieved_chunks))))
    for idx, (ch, score) in enumerate(retrieved_chunks, start=1):
        body = numbered_excerpt(ch.content, ch.start_line, terms, cap)
        comp_name = comp_by_id[ch.component_id].name if ch.component_id in comp_by_id else ch.component_id
        hub_tag = (
            "MAIN FLOW FUNCTION — walk through its calls in order, line by line. "
            if getattr(ch, "_is_hub", False)
            else ""
        )
        if hub_tag:
            body = numbered_excerpt(ch.content, ch.start_line, terms, MAX_CHUNK_CHARS)  # never trim the main flow
        chunk_blocks.append(
            f"--- {hub_tag}CHUNK {idx}: [{ch.file_path}:{ch.start_line}-{ch.end_line}] "
            f"(symbol=`{ch.symbol_name}`, type={ch.chunk_type}, component=`{comp_name}` / {ch.component_id}, similarity={score}) ---\n"
            f"{body}"
        )

    system_prompt = (
        "You are Atlas, an expert software architecture assistant for RepoAtlas.\n"
        "RULES:\n"
        "1. Answer ONLY from the provided repository architecture graph, dependency edge evidence, and code chunks.\n"
        "2. If something is not present in the provided context or you are unsure, explicitly state that it is not shown in the provided code.\n"
        "Code lines are prefixed with their real line number (e.g. `23| code`); use those numbers in citations.\n"
        "3. Cite every claim using exact bracketed file and line references in the format [path/to/file.ts:12] or [path/to/file.ts:12-34] (always put the real file path inside the brackets, never write literal '[file:12]').\n"
        "4. Be concise, technical, and directly name the components, functions, and files involved.\n"
        "5. For 'what depends on X' questions, list EVERY component that has a dependency edge into X, using the edge evidence.\n"
        "6. For flows, follow the request from the UI through API routes and services down to the data layer, naming each hop.\n"
        "7. Name the key calls in the code you cite (e.g. `db.user.findFirst(...)`, `stripe.checkout.sessions.create(...)`), not just the file.\n"
        "8. Describe steps in the order they appear in the code shown. Never invent a call or step that is not in the provided code.\n"
        "9. If the question is about something this repository does not implement, say so in one sentence and suggest what the code does cover. Never answer with generic advice that is not about this code."
    )

    user_context_prompt = (
        f"Repository: {repo.name} (branch: {repo.branch})\n\n"
        f"=== ARCHITECTURE COMPONENTS ===\n"
        + "\n".join(comp_lines)
        + "\n\n=== DEPENDENCY EDGES & EXACT IMPORT EVIDENCE ===\n"
        + ("\n".join(edge_lines) if edge_lines else "No direct edges.")
        + dependents_section(question, components, edges)
        + f"\n\n=== RETRIEVED CODE CHUNKS (TOP {len(retrieved_chunks)}) ===\n"
        + "\n\n".join(chunk_blocks)
        + f"\n\n=== USER QUESTION ===\n{question}\n\n"
        + (
            "This is a FLOW question. If a MAIN FLOW FUNCTION chunk is present, explain the flow by walking through "
            "that function from top to bottom: list each call in the order it happens with its [file:line], and call out "
            "loops, retries and if/else branches. Do not list import statements as steps.\n"
            if is_flow_question(question) else ""
        )
        + "Provide a clear, code-grounded answer citing every claim with [file:line]."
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

    messages_payload: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for h in (history or [])[-4:]:
        role = "assistant" if h.get("role") in ("atlas", "assistant") else "user"
        if h.get("text") or h.get("content"):
            messages_payload.append({"role": role, "content": (h.get("text") or h.get("content") or "")[:1500]})
    messages_payload.append({"role": "user", "content": user_context_prompt})

    full_answer: List[str] = []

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
                        "options": {"temperature": 0, "seed": 7, "num_ctx": LLM_NUM_CTX},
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
                    f"{llm_cfg['base_url']}/chat/completions",
                    headers={"Authorization": f"Bearer {llm_cfg['api_key']}"},
                    json={"model": model, "messages": messages_payload, "stream": True, "temperature": 0.1},
                ) as resp:
                    if resp.status_code == 429:
                        raise RuntimeError("the AI service is busy (free-tier rate limit). Please try again in a minute.")
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        raw = line[6:].strip()
                        if raw == "[DONE]":
                            break
                        data = json.loads(raw)
                        choices = data.get("choices") or [{}]
                        token = (choices[0].get("delta") or {}).get("content") or ""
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
    # The trail is derived from the finished answer and sent once, in the "done" event.
    flow_nodes = compute_flow_node_ids(message, combined_text, citations, components, edges)

    done_payload = {
        "type": "done",
        "text": combined_text,
        "citations": citations,
        "node_ids": flow_nodes,
        "model": model,
        "provider": provider,
    }
    yield f"data: {json.dumps(done_payload)}\n\n"
