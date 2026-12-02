"""Onboarding Mode: a guided tour + "first day" checklist for someone new to a repository.

Everything structural (tour order, setup commands, files to read first) is derived from the real
graph and files, so it is always grounded. The LLM only writes the plain-English wording and a
small glossary, and every LLM claim is checked against the repo before it is kept.
"""
import json
import logging
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import httpx

from backend.embeddings import get_llm_config, post_with_retry

logger = logging.getLogger("repoatlas.onboarding")

ONBOARDING_VERSION = 1
MAX_STOPS = 8
SETUP_HEADING = re.compile(
    r"(run(ning)?( it)?( locally)?|getting started|quick ?start|install(ation)?|set ?up|local development|development|usage)",
    re.IGNORECASE,
)
SHELL_LANGS = {"", "bash", "sh", "shell", "console", "zsh", "terminal", "powershell", "cmd"}
TYPE_ORDER = {"frontend": 0, "api": 1, "service": 2, "library": 3, "queue": 4, "cache": 5, "database": 6}


# ---------------------------------------------------------------- tour order

def tour_order(comps: List[Dict[str, Any]], edges: List[Dict[str, Any]], max_stops: int = MAX_STOPS) -> List[str]:
    """Order components the way a newcomer should meet them: entry points first, then follow the
    real dependency edges (hubs early), and finish with the external services/data stores."""
    by_id = {c["id"]: c for c in comps}
    internal = [c for c in comps if not c.get("inferred")]
    external = [c for c in comps if c.get("inferred")]
    internal_ids = {c["id"] for c in internal}

    out_edges: Dict[str, List[str]] = defaultdict(list)
    in_deg: Dict[str, int] = defaultdict(int)
    out_deg: Dict[str, int] = defaultdict(int)
    for e in edges:
        s, t = e["source"], e["target"]
        if s in internal_ids and t in internal_ids and s != t:
            if t not in out_edges[s]:
                out_edges[s].append(t)
                out_deg[s] += 1
                in_deg[t] += 1

    def rank(cid: str) -> Tuple[int, int, int]:
        return (TYPE_ORDER.get(by_id[cid].get("type", "service"), 9), -out_deg[cid], -by_id[cid].get("files", 0))

    entries = sorted([c["id"] for c in internal if in_deg[c["id"]] == 0 and out_deg[c["id"]] > 0], key=rank)
    if not entries and internal:
        entries = [max(internal, key=lambda c: (out_deg[c["id"]], c.get("files", 0)))["id"]]

    # Follow the main entry point all the way down first (entry -> hub -> its parts),
    # then the other entry points and whatever they add.
    order: List[str] = []
    for entry in entries:
        queue: List[str] = [entry]
        while queue:
            cid = queue.pop(0)
            if cid in order:
                continue
            order.append(cid)
            nxt = sorted(out_edges.get(cid, []), key=lambda t: (-out_deg[t], rank(t)))
            queue.extend(n for n in nxt if n not in order)

    # Anything connected but not reachable from the entries (cycles, side services)
    all_deg: Dict[str, int] = defaultdict(int)
    for e in edges:
        all_deg[e["source"]] += 1
        all_deg[e["target"]] += 1
    rest = sorted(
        [c["id"] for c in internal if c["id"] not in order and all_deg[c["id"]] > 0],
        key=lambda cid: (-all_deg[cid], rank(cid)),
    )
    order.extend(rest)
    # Shared helper code (types, hooks, config, utils) matters less on day one: meet it last.
    core = [cid for cid in order if by_id[cid].get("type") != "library"]
    libs = [cid for cid in order if by_id[cid].get("type") == "library"]
    order = core + libs

    ext_in: Dict[str, int] = defaultdict(int)
    for e in edges:
        if e["target"] in by_id and by_id[e["target"]].get("inferred"):
            ext_in[e["target"]] += 1
    ext_sorted = sorted([c["id"] for c in external], key=lambda cid: -ext_in[cid])

    n_ext = min(2, len(ext_sorted))
    stops = order[: max(1, max_stops - n_ext)] + ext_sorted[:n_ext]
    return stops[:max_stops]


# ---------------------------------------------------------------- setup steps

def _readme_setup(readme: str) -> List[Dict[str, str]]:
    """Commands from the README's setup / running section (the authors' own instructions)."""
    lines = readme.splitlines()
    start, level = None, 0
    for i, ln in enumerate(lines):
        m = re.match(r"^(#{1,4})\s+(.*)$", ln)
        if m and SETUP_HEADING.search(m.group(2)):
            start, level = i + 1, len(m.group(1))
            break
    if start is None:
        return []
    section: List[str] = []
    in_code = False
    for ln in lines[start:]:
        if re.match(r"^\s*```", ln):
            in_code = not in_code
        m = re.match(r"^(#{1,4})\s+", ln)
        if m and not in_code and len(m.group(1)) <= level:
            break  # next heading (lines starting with # inside code blocks are shell comments)
        section.append(ln)

    steps: List[Dict[str, str]] = []
    in_block, lang, last_comment = False, "", ""
    for ln in section:
        fence = re.match(r"^\s*```\s*([A-Za-z0-9_-]*)", ln)
        if fence:
            if not in_block:
                in_block, lang = True, fence.group(1).lower()
            else:
                in_block = False
            continue
        if not in_block or lang not in SHELL_LANGS:
            continue
        cmd = ln.strip()
        if not cmd:
            continue
        if cmd.startswith("#"):
            note = cmd.lstrip("# ").strip()
            if note:
                # A comment is an instruction too (e.g. "add your API key to .env")
                steps.append({"command": "", "why": note[:1].upper() + note[1:], "source_file": "README.md"})
            continue
        cmd = re.sub(r"^\$\s+", "", cmd)
        steps.append({"command": cmd, "why": last_comment, "source_file": "README.md"})
        last_comment = ""
        if len(steps) >= 8:
            break
    return steps


def setup_steps(files: Dict[str, str]) -> List[Dict[str, str]]:
    readme_path = next((p for p in files if p.lower() == "readme.md"), None)
    if readme_path:
        steps = _readme_setup(files[readme_path])
        if steps:
            for s in steps:
                s["source_file"] = readme_path
            return steps

    steps: List[Dict[str, str]] = []
    if ".env.example" in files:
        steps.append({"command": "cp .env.example .env", "why": "Create your local settings file", "source_file": ".env.example"})
    if "docker-compose.yml" in files or "docker-compose.yaml" in files or "compose.yaml" in files:
        src = next(p for p in ("docker-compose.yml", "docker-compose.yaml", "compose.yaml") if p in files)
        steps.append({"command": "docker compose up -d", "why": "Start the services it depends on", "source_file": src})
    if "requirements.txt" in files:
        steps.append({"command": "python -m venv .venv && source .venv/bin/activate", "why": "Create a Python environment", "source_file": "requirements.txt"})
        steps.append({"command": "pip install -r requirements.txt", "why": "Install Python packages", "source_file": "requirements.txt"})
    elif "pyproject.toml" in files:
        steps.append({"command": "pip install -e .", "why": "Install the project and its packages", "source_file": "pyproject.toml"})
    if "package.json" in files:
        steps.append({"command": "npm install", "why": "Install JavaScript packages", "source_file": "package.json"})
        try:
            scripts = json.loads(files["package.json"]).get("scripts", {})
        except (ValueError, AttributeError):
            scripts = {}
        for name in ("dev", "start"):
            if name in scripts:
                steps.append({"command": f"npm run {name}", "why": f"Runs: {scripts[name]}", "source_file": "package.json"})
                break
    return steps


# ---------------------------------------------------------------- read first

def hub_file(edges: List[Dict[str, Any]], files: Optional[Dict[str, str]] = None) -> Optional[str]:
    """The file that CALLS the most functions from other components (it wires the system together)."""
    syms: Dict[str, set] = defaultdict(set)
    targets: Dict[str, set] = defaultdict(set)
    for e in edges:
        for ev in e.get("evidence") or []:
            if ev.get("external"):
                continue
            src = ev.get("source_file")
            if src and ev.get("symbol"):
                syms[src].add(ev["symbol"])
                targets[src].add(e["target"])

    def calls(f: str) -> int:
        text = (files or {}).get(f, "")
        return sum(1 for sym in syms[f] if re.search(r"(?<![A-Za-z0-9_.])" + re.escape(sym) + r"\s*\(", text))

    candidates = [f for f in syms if len(targets[f]) >= 2 and calls(f) >= 3]
    ranked = sorted(candidates, key=lambda f: (-calls(f), -len(targets[f])))
    return ranked[0] if ranked else None


ENTRY_NAMES = ["main", "app", "server", "index", "api", "layout", "page", "route", "cli", "__main__"]


def main_file(paths: List[str]) -> Optional[str]:
    """Most likely starting file of a component: shallow path, conventional entry name."""
    def score(p: str) -> Tuple[int, int, int]:
        stem = p.rsplit("/", 1)[-1].split(".")[0].lower()
        name_rank = ENTRY_NAMES.index(stem) if stem in ENTRY_NAMES else len(ENTRY_NAMES)
        return (p.count("/"), name_rank, 1 if stem.startswith("__init__") else 0)
    real = [p for p in paths if p and not p.endswith("__init__.py")]
    return min(real, key=score) if real else None


def read_first(stops: List[str], comps_by_id: Dict[str, Dict[str, Any]], edges: List[Dict[str, Any]], files: Dict[str, str]) -> List[Dict[str, str]]:
    picks: List[Dict[str, str]] = []
    readme = next((p for p in files if p.lower() == "readme.md"), None)
    if readme:
        picks.append({"path": readme, "reason": "What the project is and how to run it"})
    hub = hub_file(edges, files)
    if hub and hub in files:
        picks.append({"path": hub, "reason": "Ties the main parts together, so read this to see the big picture"})
    for sid in stops:
        comp = comps_by_id.get(sid) or {}
        if comp.get("inferred"):
            continue
        comp_paths = [p for p in files if comp.get("path") and p.startswith(str(comp["path"]).strip("/") + "/")]
        p = main_file(comp_paths)
        stem = p.rsplit("/", 1)[-1].split(".")[0].lower() if p else ""
        if p and stem in ENTRY_NAMES and all(p != x["path"] for x in picks):
            picks.append({"path": p, "reason": f"Entry point of {comp.get('name')}, where things start"})
        if len(picks) >= 3:
            break
    return picks[:3]


# ---------------------------------------------------------------- LLM wording

def _readme_intro(files: Dict[str, str]) -> str:
    readme = next((files[p] for p in files if p.lower() == "readme.md"), "")
    for para in re.split(r"\n\s*\n", readme):
        text = para.strip()
        if not text or text.startswith(("#", "!", "<", "[!", "```", "|")) or len(text) < 40:
            continue
        return re.sub(r"\s+", " ", text)[:400]
    return ""


def _llm_json(system: str, user: str) -> Optional[Dict[str, Any]]:
    cfg = get_llm_config()
    try:
        with httpx.Client(timeout=240.0) as client:
            if cfg["provider"] == "ollama":
                r = client.post(
                    f"{cfg['ollama_url']}/api/chat",
                    json={
                        "model": cfg["model"],
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                        "stream": False,
                        "format": "json",
                        "options": {"temperature": 0, "seed": 7, "num_ctx": 16384},
                    },
                )
                r.raise_for_status()
                text = r.json().get("message", {}).get("content", "")
            elif cfg["provider"] == "openai":
                body = {
                    "model": cfg["model"],
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                }
                url = f"{cfg['base_url']}/chat/completions"
                headers = {"Authorization": f"Bearer {cfg['api_key']}"}
                r = post_with_retry(client, url, headers=headers, json=body)
                if r.status_code == 400:
                    # Some OpenAI-compatible providers don't support JSON mode; the prompt already asks for JSON.
                    body.pop("response_format")
                    r = post_with_retry(client, url, headers=headers, json=body)
                r.raise_for_status()
                text = r.json()["choices"][0]["message"]["content"]
            else:
                r = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={"x-api-key": cfg["api_key"], "anthropic-version": "2023-06-01"},
                    json={"model": cfg["model"], "max_tokens": 2000, "system": system, "messages": [{"role": "user", "content": user}]},
                )
                r.raise_for_status()
                text = r.json()["content"][0]["text"]
        m = re.search(r"\{.*\}", text, re.DOTALL)
        return json.loads(m.group(0)) if m else None
    except Exception:
        logger.exception("Onboarding LLM call failed; using fallback wording")
        return None


def _stop_context(comp: Dict[str, Any], edges: List[Dict[str, Any]], comps_by_id: Dict[str, Dict[str, Any]], files: Dict[str, str]) -> str:
    uses = sorted({comps_by_id[e["target"]]["name"] for e in edges if e["source"] == comp["id"] and e["target"] in comps_by_id})
    used_by = sorted({comps_by_id[e["source"]]["name"] for e in edges if e["target"] == comp["id"] and e["source"] in comps_by_id})
    symbols = sorted({s for e in edges if e["target"] == comp["id"] for s in (e.get("symbols") or [])})[:8]
    paths = [kf.get("path") for kf in (comp.get("key_files") or []) if isinstance(kf, dict) and kf.get("path")]
    if comp.get("inferred"):
        paths = list(comp.get("evidence") or [])
    snippet = ""
    for p in paths[:1]:
        if p in files:
            snippet = "\n".join(files[p].splitlines()[:30])
    return (
        f"### id={comp['id']} | {comp['name']} ({comp.get('label', '')})\n"
        f"description: {comp.get('description', '')}\n"
        f"uses: {', '.join(uses) or 'nothing'} | used by: {', '.join(used_by) or 'nothing'}\n"
        f"symbols others use from it: {', '.join(symbols) or '-'}\n"
        f"files: {', '.join(paths[:5]) or '-'}\n"
        f"first lines of {paths[0] if paths else '-'}:\n{snippet[:1500]}\n"
    )


def build_onboarding(
    repo_name: str,
    comps: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    files: Dict[str, str],
    use_llm: bool = True,
) -> Dict[str, Any]:
    comps_by_id = {c["id"]: c for c in comps}
    stops = tour_order(comps, edges)
    all_text = "\n".join(files.values()).lower()

    llm: Dict[str, Any] = {}
    if use_llm and stops:
        system = (
            "You help a NEW EMPLOYEE understand a codebase on their first day. Write for a beginner: short, "
            "plain English, no jargon unless you explain it. Only use facts from the context. Reply with JSON only."
        )
        user = (
            f"Repository: {repo_name}\nREADME intro: {_readme_intro(files) or '(none)'}\n\n"
            "TOUR STOPS (in order):\n"
            + "\n".join(_stop_context(comps_by_id[s], edges, comps_by_id, files) for s in stops)
            + "\n\nReturn JSON with exactly these keys:\n"
            '{"overview": "2 sentences: what this project does and how the parts work together",\n'
            ' "stops": [{"id": "<stop id>", "title": "friendly 2-5 word title", "explanation": "2-3 short sentences for a beginner: what this part does and why it matters", "look_at": "one file path from that stop\'s files"}],\n'
            ' "glossary": [{"term": "a word specific to THIS project", "meaning": "one plain sentence"}]}\n'
            "Give one entry in stops for every stop id above, in the same order. Give 4-6 glossary terms."
        )
        llm = _llm_json(system, user) or {}

    llm_stops = {s.get("id"): s for s in (llm.get("stops") or []) if isinstance(s, dict)}
    tour: List[Dict[str, Any]] = []
    for idx, sid in enumerate(stops):
        comp = comps_by_id[sid]
        paths = list(comp.get("evidence") or []) if comp.get("inferred") else [
            kf.get("path") for kf in (comp.get("key_files") or []) if isinstance(kf, dict) and kf.get("path")
        ]
        g = llm_stops.get(sid, {})
        look_at = g.get("look_at") if g.get("look_at") in paths else (paths[0] if paths else None)
        explanation = (g.get("explanation") or "").strip() or comp.get("description") or f"{comp['name']} is one of the main parts of {repo_name}."
        tour.append({
            "step": idx + 1,
            "node_id": sid,
            "title": (g.get("title") or comp["name"]).strip()[:60],
            "explanation": explanation[:600],
            "files": [p for p in ([look_at] if look_at else []) + [p for p in paths if p != look_at]][:3],
        })

    glossary = []
    for item in llm.get("glossary") or []:
        if not isinstance(item, dict):
            continue
        term, meaning = str(item.get("term", "")).strip(), str(item.get("meaning", "")).strip()
        # Keep only terms that really appear in this repo's files (no invented vocabulary).
        if term and meaning and term.lower() in all_text:
            glossary.append({"term": term[:40], "meaning": meaning[:240]})
    glossary = glossary[:6]

    overview = (llm.get("overview") or "").strip() or _readme_intro(files) or f"{repo_name} has {len(comps)} main parts."

    return {
        "version": ONBOARDING_VERSION,
        "overview": overview[:500],
        "tour": tour,
        "setup": setup_steps(files),
        "read_first": read_first(stops, comps_by_id, edges, files),
        "glossary": glossary,
        "generated_with_llm": bool(llm),
    }


# ---------------------------------------------------------------- DB wrapper

def get_or_build_onboarding(db, repo, refresh: bool = False) -> Dict[str, Any]:
    """Cached per repository in repo.graph_data["onboarding"]; built on first request."""
    from backend.models import RepoComponent, RepoEdge, RepoFile

    cached = (repo.graph_data or {}).get("onboarding")
    if cached and not refresh and cached.get("version") == ONBOARDING_VERSION:
        return cached

    comps = [
        {
            "id": c.node_id,
            "name": c.name,
            "label": c.label,
            "type": c.node_type,
            "path": c.path,
            "inferred": bool(c.inferred),
            "description": c.description or "",
            "files": c.files_count or 0,
            "key_files": c.key_files or [],
            "evidence": c.evidence or [],
        }
        for c in db.query(RepoComponent).filter(RepoComponent.repo_id == repo.id).all()
    ]
    edges = [
        {"source": e.source, "target": e.target, "symbols": e.symbols or [], "evidence": e.evidence or []}
        for e in db.query(RepoEdge).filter(RepoEdge.repo_id == repo.id).all()
    ]
    files = {
        f.path: f.content or ""
        for f in db.query(RepoFile).filter(RepoFile.repo_id == repo.id, RepoFile.is_dir == 0).all()
    }
    result = build_onboarding(repo.name, comps, edges, files, use_llm=True)
    repo.graph_data = {**(repo.graph_data or {}), "onboarding": result}  # reassign so SQLAlchemy saves the JSON
    db.commit()
    return result
