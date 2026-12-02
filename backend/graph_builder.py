import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

CONTAINER_DIRS = {"apps", "services", "packages", "libs", "modules", "workers", "crates", "cmd"}

IGNORED_TOP_DIRS = {
    "tests",
    "test",
    "e2e",
    "docs",
    "doc",
    "scripts",
    ".github",
    ".husky",
    ".changeset",
    "public",
    "assets",
    "static",
    "examples",
    "benchmarks",
    "turbo",
    "tooling",
}



# External services detected from imports: key -> display spec
EXTERNAL_SERVICE_SPECS: Dict[str, Dict[str, str]] = {
    "llm": {"name": "LLM API ({providers})", "label": "AI MODEL", "type": "service", "icon": "spark", "color": "#c4b5fd"},
    "vector_db": {"name": "{providers}", "label": "VECTOR DATABASE", "type": "database", "icon": "database", "color": "#7dd3fc"},
    "docker": {"name": "Docker", "label": "CONTAINER RUNTIME", "type": "service", "icon": "box", "color": "#67e8f9"},
    "payments": {"name": "{providers}", "label": "PAYMENTS API", "type": "service", "icon": "credit", "color": "#f9a8d4"},
    "email": {"name": "Email ({providers})", "label": "EMAIL SERVICE", "type": "service", "icon": "server", "color": "#fcd34d"},
}

# module root -> (service key, provider display name)
EXTERNAL_MODULES: Dict[str, Tuple[str, str]] = {
    "groq": ("llm", "Groq"), "groq-sdk": ("llm", "Groq"),
    "openai": ("llm", "OpenAI"), "anthropic": ("llm", "Anthropic"), "@anthropic-ai/sdk": ("llm", "Anthropic"),
    "google.generativeai": ("llm", "Gemini"), "@google/generative-ai": ("llm", "Gemini"),
    "cohere": ("llm", "Cohere"), "mistralai": ("llm", "Mistral"), "ollama": ("llm", "Ollama"),
    "chromadb": ("vector_db", "ChromaDB"), "pinecone": ("vector_db", "Pinecone"),
    "@pinecone-database/pinecone": ("vector_db", "Pinecone"), "qdrant_client": ("vector_db", "Qdrant"),
    "weaviate": ("vector_db", "Weaviate"), "faiss": ("vector_db", "FAISS"),
    "docker": ("docker", "Docker"), "dockerode": ("docker", "Docker"),
    "stripe": ("payments", "Stripe"),
    "postmark": ("email", "Postmark"), "resend": ("email", "Resend"),
    "nodemailer": ("email", "Nodemailer"), "@sendgrid/mail": ("email", "SendGrid"), "sendgrid": ("email", "SendGrid"),
}


def match_external_service(module: str) -> Optional[Tuple[str, str]]:
    """Map an import module to an external service, e.g. 'groq' -> ('llm', 'Groq')."""
    if not module or module.startswith((".", "/", "@/", "~/")):
        return None
    if module in EXTERNAL_MODULES:
        return EXTERNAL_MODULES[module]
    if module.startswith("@"):
        scoped = "/".join(module.split("/")[:2])
        return EXTERNAL_MODULES.get(scoped)
    root = module.split("/")[0]
    if root in EXTERNAL_MODULES:
        return EXTERNAL_MODULES[root]
    dotted = ".".join(module.split(".")[:2])
    return EXTERNAL_MODULES.get(dotted) or EXTERNAL_MODULES.get(module.split(".")[0])


def detect_tech_stack(repo_dir: Path, parsed_files: List[Dict[str, Any]]) -> List[str]:
    stack: List[str] = []
    lang_counts = Counter(
        f["language"]
        for f in parsed_files
        if f.get("language") in ("TypeScript", "Python", "JavaScript", "SQL", "Prisma")
    )
    for lang, _ in lang_counts.most_common(2):
        if lang == "Prisma":
            continue
        stack.append(lang)

    all_paths = {f["path"].lower() for f in parsed_files}
    combined_content = "\n".join(
        f.get("content", "")[:8000]
        for f in parsed_files
        if Path(f["path"]).name.lower()
        in ("package.json", "pyproject.toml", "requirements.txt", "docker-compose.yml", "docker-compose.yaml")
    ).lower()

    if "fastapi" in combined_content:
        stack.append("FastAPI")
    elif "starlette" in combined_content:
        stack.append("Starlette")
    elif "flask" in combined_content:
        stack.append("Flask")
    elif "django" in combined_content:
        stack.append("Django")

    if '"next"' in combined_content or any("next.config" in p for p in all_paths):
        stack.append("Next.js")
    elif '"expo"' in combined_content:
        stack.append("Expo")
    elif '"react"' in combined_content:
        stack.append("React")
    elif '"vue"' in combined_content:
        stack.append("Vue")

    if "@trpc/server" in combined_content:
        stack.append("tRPC")

    if "sqlmodel" in combined_content:
        stack.append("SQLModel")
    elif "sqlalchemy" in combined_content:
        stack.append("SQLAlchemy")
    elif "drizzle-orm" in combined_content:
        stack.append("Drizzle")
    elif "prisma" in combined_content:
        stack.append("Prisma")

    if any(k in combined_content for k in ("postgres", "postgresql", "psycopg", "pgvector")):
        stack.append("PostgreSQL")
    if "redis" in combined_content:
        stack.append("Redis")

    dedup: List[str] = []
    for item in stack:
        if item not in dedup:
            dedup.append(item)
    return dedup[:5] or ["TypeScript", "Python"]


def _humanize_slug(slug: str) -> str:
    ACRONYMS = {
        "api": "API",
        "ui": "UI",
        "db": "DB",
        "sdk": "SDK",
        "ssr": "SSR",
        "trpc": "tRPC",
        "http": "HTTP",
        "asgi": "ASGI",
        "jwt": "JWT",
        "mdx": "MDX",
        "orm": "ORM",
        "ws": "WS",
        "cli": "CLI",
        "crud": "CRUD",
    }
    words = [w for w in re.split(r"[-_/.]+", slug) if w]
    return " ".join(ACRONYMS.get(w.lower(), w.capitalize()) for w in words)


def _group_flat_package_files(pkg_name: str, files: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    loose_files: List[Dict[str, Any]] = []

    for f in files:
        parts = Path(f["path"]).parts
        if len(parts) > 2:
            buckets[f"{parts[0]}/{parts[1]}"].append(f)
        else:
            loose_files.append(f)

    if len(loose_files) <= 4:
        if loose_files:
            buckets[pkg_name].extend(loose_files)
        return dict(buckets)

    for f in loose_files:
        stem = Path(f["path"]).stem.lstrip("_").lower()
        if any(k in stem for k in ("route", "routing", "router", "endpoint", "url")):
            buckets[f"__group__/{pkg_name}/routing"].append(f)
        elif any(k in stem for k in ("request", "response", "form", "header", "cookie", "http")):
            buckets[f"__group__/{pkg_name}/requests_responses"].append(f)
        elif any(k in stem for k in ("websocket", "socket", "stream", "sse")):
            buckets[f"__group__/{pkg_name}/websockets"].append(f)
        elif any(k in stem for k in ("auth", "security", "permission", "exception", "error", "status")):
            buckets[f"__group__/{pkg_name}/auth_exceptions"].append(f)
        elif any(k in stem for k in ("static", "template", "templating", "background", "task", "testclient")):
            buckets[f"__group__/{pkg_name}/static_templates"].append(f)
        elif any(k in stem for k in ("data", "struct", "type", "convert", "util", "compat", "concurren")):
            buckets[f"__group__/{pkg_name}/datastructures_utils"].append(f)
        else:
            buckets[f"__group__/{pkg_name}/applications"].append(f)

    return dict(buckets)


def determine_component_groups(parsed_files: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    code_files = [
        f
        for f in parsed_files
        if f.get("language") in ("Python", "TypeScript", "JavaScript", "SQL", "Prisma")
        and not Path(f["path"]).name.startswith(".")
        and not any(part.lower() in IGNORED_TOP_DIRS for part in Path(f["path"]).parts[:-1])
        and "alembic" not in Path(f["path"]).parts
    ]
    if not code_files:
        code_files = [f for f in parsed_files if f.get("language") in ("Python", "TypeScript", "JavaScript", "SQL", "Prisma")]

    monorepo_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    non_mono_files: List[Dict[str, Any]] = []
    for f in code_files:
        parts = Path(f["path"]).parts
        if len(parts) >= 3 and parts[0] in CONTAINER_DIRS:
            monorepo_groups[f"{parts[0]}/{parts[1]}"].append(f)
        else:
            non_mono_files.append(f)

    if len(monorepo_groups) >= 3:
        for f in non_mono_files:
            parts = Path(f["path"]).parts
            if len(parts) >= 2 and parts[0] not in IGNORED_TOP_DIRS:
                monorepo_groups[parts[0]].append(f)
        return dict(monorepo_groups)

    coarse: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for f in code_files:
        parts = Path(f["path"]).parts
        if len(parts) == 1:
            continue
        elif parts[0] in CONTAINER_DIRS and len(parts) >= 3:
            coarse[f"{parts[0]}/{parts[1]}"].append(f)
        else:
            coarse[parts[0]].append(f)

    if len(coarse) > 2:
        coarse = {
            k: v
            for k, v in coarse.items()
            if not (k == "hooks" and len(v) == 1 and all(f.get("language") == "Python" for f in v))
        }

    if len(coarse) == 1:
        only_key, only_files = next(iter(coarse.items()))
        sub_dirs = {Path(f["path"]).parts[1] for f in only_files if len(Path(f["path"]).parts) > 2}
        if len(sub_dirs) <= 2 and len(only_files) >= 6:
            return _group_flat_package_files(only_key, only_files)

    if len(coarse) >= 4 and not any(k in ("backend", "frontend", "server", "client") for k in coarse):
        final_single: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for group_key, files in coarse.items():
            if group_key in ("app", "src/app"):
                api_files = [f for f in files if "api" in Path(f["path"]).parts]
                page_files = [f for f in files if "api" not in Path(f["path"]).parts]
                if api_files and page_files:
                    final_single[f"{group_key}/api"].extend(api_files)
                    final_single[group_key].extend(page_files)
                    continue
            final_single[group_key].extend(files)
        return _trim_component_groups(dict(final_single))

    final_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for group_key, files in coarse.items():
        if group_key.startswith(("packages/", "libs/")):
            final_groups[group_key].extend(files)
            continue
        prefix_parts = list(Path(group_key).parts)
        for wrapper in ("app", "src"):
            matching = [
                f
                for f in files
                if len(Path(f["path"]).parts) > len(prefix_parts)
                and Path(f["path"]).parts[len(prefix_parts)] == wrapper
            ]
            if len(matching) >= max(3, int(len(files) * 0.6)):
                prefix_parts.append(wrapper)
                break

        sub_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for f in files:
            fparts = Path(f["path"]).parts
            if len(fparts) > len(prefix_parts) + 1:
                sub = fparts[len(prefix_parts)]
                sub_key = "/".join([*prefix_parts, sub])
                sub_buckets[sub_key].append(f)
            else:
                sub_buckets["/".join(prefix_parts)].append(f)

        if len(sub_buckets) >= 2:
            for sk, sfiles in sub_buckets.items():
                final_groups[sk].extend(sfiles)
        else:
            final_groups["/".join(prefix_parts)].extend(files)

    return _trim_component_groups(dict(final_groups))


def _trim_component_groups(groups: Dict[str, List[Dict[str, Any]]]) -> Dict[str, List[Dict[str, Any]]]:
    if len(groups) <= 9:
        return groups
    sorted_items = sorted(groups.items(), key=lambda kv: len(kv[1]), reverse=True)
    kept = dict(sorted_items[:8])
    for k, v in sorted_items[8:]:
        parent = str(Path(k).parent)
        target = next((ek for ek in kept if ek.startswith(parent) and parent != "."), sorted_items[0][0])
        kept[target].extend(v)
    return kept


def _derive_virtual_group_name(files: List[Dict[str, Any]]) -> str:
    stems: List[str] = []
    sorted_files = sorted(files, key=lambda x: (x.get("functions_count", 0), x.get("size", 0)), reverse=True)
    for f in sorted_files:
        s = Path(f["path"]).stem.lstrip("_")
        if s and s.lower() != "init":
            pretty = _humanize_slug(s)
            if pretty not in stems:
                stems.append(pretty)
    if not stems:
        return "Module Group"
    if len(stems) == 1:
        return f"{stems[0]} Module"
    if len(stems) == 2:
        return f"{stems[0]} & {stems[1]}"
    return f"{stems[0]}, {stems[1]} & {stems[2]}"


def classify_component(group_key: str, files: List[Dict[str, Any]], is_grouped: bool) -> Tuple[str, str, str, str, str]:
    clean_key = group_key.replace("__group__/", "")
    parts = [p for p in Path(clean_key).parts if p]
    lower_parts = [p.lower() for p in parts]
    last = lower_parts[-1] if lower_parts else clean_key.lower()
    first = lower_parts[0] if lower_parts else clean_key.lower()

    all_imports = " ".join(imp["module"].lower() for f in files for imp in f.get("imports", []))
    has_routes = any(f.get("routes") for f in files)
    has_db_models = any(f.get("db_models") for f in files)
    has_db_client = any(f.get("has_db_client_import") for f in files)
    langs = Counter(f.get("language", "TypeScript") for f in files)
    top_lang = langs.most_common(1)[0][0] if langs else "TypeScript"

    is_ui = (
        first in ("frontend", "web", "client")
        or last in ("components", "pages", "routes", "hooks", "views", "styles", "nextjs", "expo")
        or (top_lang in ("TypeScript", "JavaScript") and any(fw in all_imports for fw in ("react", "next", "expo", "@tanstack/react-router")))
    ) and not (first == "packages" and last in ("api", "db", "auth", "validators"))

    is_api = (
        last in ("api", "routers", "endpoints", "controllers", "gateway", "routing", "http", "requests_responses", "websockets")
        or (has_routes and not is_ui)
    )

    is_auth = last in ("auth", "security", "authentication", "auth_exceptions")
    is_data = last in ("db", "database", "models", "prisma", "schemas", "crud", "migrations") or (has_db_models and not is_api and not is_ui)
    is_queue = last in ("worker", "workers", "tasks", "jobs", "queue", "queues", "background")
    is_lib = (
        first in ("packages", "libs")
        or last in ("lib", "utils", "common", "shared", "client", "config", "validators", "types", "ui", "datastructures_utils")
    ) and not is_api and not is_auth and not is_data

    if is_api:
        node_type, label, icon, color = ("api", "API", "server", "#67e8f9")
    elif is_auth:
        node_type, label, icon, color = ("service", "AUTH · SECURITY", "shield", "#c4b5fd")
    elif is_data:
        node_type, label, icon, color = ("service", "DATA LAYER", "database", "#7dd3fc")
    elif is_queue:
        node_type, label, icon, color = ("queue", "QUEUE WORKER", "activity", "#fcd34d")
    elif is_lib or (is_grouped and not has_db_client):
        if has_db_client and last in ("lib", "core", "server"):
            node_type, label, icon, color = ("service", "SERVICE · LIB", "box", "#c4b5fd")
        else:
            node_type, label, icon, color = ("library", "LIBRARY", "code", "#c4b5fd")
    elif is_ui:
        node_type, label, icon, color = ("frontend", "FRONTEND", "globe", "#a5b4fc")
    else:
        node_type, label, icon, color = ("service", "SERVICE", "box", "#a5b4fc")

    if is_grouped:
        display_name = _derive_virtual_group_name(files)
        return (node_type, display_name, label, icon, color)

    meaningful_parts = [p for p in parts if p.lower() not in ("src", "packages", "apps", "services", "libs")]
    if not meaningful_parts:
        meaningful_parts = parts

    base_title = _humanize_slug("/".join(meaningful_parts[-2:] if len(meaningful_parts) >= 2 else meaningful_parts))

    role_suffix_map = {
        "api": "API",
        "frontend": "Frontend",
        "queue": "Worker",
        "library": "Library",
        "service": "Service",
    }
    role_word = role_suffix_map.get(node_type, "Module")
    if base_title.lower() in ("app", "src", "main", "core", "index"):
        parent_title = _humanize_slug(parts[0]) if parts else "App"
        display_name = f"{parent_title} {base_title}" if parent_title.lower() != base_title.lower() else f"{base_title} {role_word}"
    elif role_word.lower() not in base_title.lower() and len(meaningful_parts) == 1:
        display_name = f"{base_title} {role_word}"
    else:
        display_name = base_title

    return (node_type, display_name, label, icon, color)


def ensure_unique_node_names(nodes: List[Dict[str, Any]]) -> None:
    name_counts = Counter(n["name"] for n in nodes)
    for n in nodes:
        if name_counts[n["name"]] > 1:
            if n.get("path"):
                clean_p = n["path"].lstrip("/")
                n["name"] = f"{n['name']} ({clean_p})"
            elif n.get("topFiles"):
                n["name"] = f"{n['name']} ({n['topFiles'][0]})"


def _find_symbol_line_in_file(file_obj: Dict[str, Any], symbol: str) -> Optional[int]:
    """
    Find the exact 1-based line number where `symbol` is defined in `file_obj`.
    Checks AST `symbol_lines` first, then regex declaration search on `file_obj["content"]`.
    """
    if not symbol or symbol == "*":
        return None
    sym_lines = file_obj.get("symbol_lines") or {}
    if symbol in sym_lines:
        return sym_lines[symbol]

    content = file_obj.get("content") or ""
    if not content:
        return None

    esc = re.escape(symbol)
    patterns = [
        rf"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|const|let|var|class|type|interface|enum)\s+{esc}\b",
        rf"^\s*(?:async\s+)?(?:function|const|let|var|class|type|interface|enum|def|model)\s+{esc}\b",
        rf"^\s*{esc}\s*(?::[^=]+)?=\s*",
        rf"\b{esc}\b",
    ]
    lines = content.splitlines()
    for pat in patterns[:3]:
        regex = re.compile(pat)
        for idx, line in enumerate(lines, start=1):
            if regex.search(line):
                return idx
    return None


def build_architecture_graph(repo_dir: Path, parsed_files: List[Dict[str, Any]]) -> Dict[str, Any]:
    groups = determine_component_groups(parsed_files)

    file_to_node: Dict[str, str] = {}
    file_by_path: Dict[str, Dict[str, Any]] = {f["path"]: f for f in parsed_files}
    nodes: List[Dict[str, Any]] = []
    node_by_id: Dict[str, Dict[str, Any]] = {}
    node_files_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for idx, (group_key, files) in enumerate(sorted(groups.items(), key=lambda kv: kv[0])):
        clean_rel_path = group_key.replace("__group__/", "").lstrip("/")
        disk_dir = repo_dir / clean_rel_path
        is_virtual_group = (
            group_key.startswith("__group__/")
            or not disk_dir.exists()
            or not disk_dir.is_dir()
        )

        node_id = re.sub(r"[^a-zA-Z0-9_]", "_", clean_rel_path).strip("_").lower() or f"comp_{idx}"
        node_type, name, label, icon, color = classify_component(group_key, files, is_virtual_group)
        langs = Counter(f.get("language", "TypeScript") for f in files)
        primary_lang = langs.most_common(1)[0][0] if langs else "TypeScript"
        if primary_lang == "Prisma":
            primary_lang = "SQL"

        sorted_files = sorted(files, key=lambda x: (x.get("functions_count", 0), x.get("size", 0)), reverse=True)
        top_files = [Path(f["path"]).name for f in sorted_files[:3]] or ["index"]
        member_files = [f["path"] for f in sorted_files]
        key_files = [
            {
                "name": Path(f["path"]).name,
                "path": f["path"],
                "functions": f.get("functions_count", 0),
            }
            for f in sorted_files[: (12 if is_virtual_group else 5)]
        ]
        routes = [r for f in files for r in f.get("routes", [])][:12]
        db_models = [m for f in files for m in f.get("db_models", [])]

        total_fn = sum(f.get("functions_count", 0) for f in files)
        loc_desc = f"grouped from {len(files)} files" if is_virtual_group else f"in /{clean_rel_path}"
        desc_parts = [f"{name} ({len(files)} files, {total_fn} functions/classes) {loc_desc}."]
        if routes:
            sample_routes = ", ".join(f"{r['method']} {r['path']}" for r in routes[:3])
            desc_parts.append(f"Exposes routes: {sample_routes}.")
        if db_models:
            sample_models = ", ".join(m["class_name"] for m in db_models[:3])
            desc_parts.append(f"Defines database models: {sample_models}.")

        node_obj = {
            "id": node_id,
            "name": name,
            "label": label,
            "type": node_type,
            "path": None if is_virtual_group else f"/{clean_rel_path}",
            "inferred": False,
            "grouped": is_virtual_group,
            "memberFiles": member_files if is_virtual_group else [],
            "evidence": [],
            "files": len(files),
            "functions": total_fn,
            "language": primary_lang,
            "icon": icon,
            "color": color,
            "topFiles": top_files,
            "keyFiles": key_files,
            "routes": routes,
            "dbModels": db_models,
            "description": " ".join(desc_parts),
        }
        nodes.append(node_obj)
        node_by_id[node_id] = node_obj
        node_files_map[node_id] = files
        for f in files:
            file_to_node[f["path"]] = node_id

    ensure_unique_node_names(nodes)

    # Identify the canonical DB client file (e.g. lib/db.ts, packages/db/src/client.ts, backend/app/core/db.py)
    # and canonical DB schema file (e.g. prisma/schema.prisma, backend/app/models.py)
    db_client_target: Optional[Tuple[str, int, str]] = None  # (file_path, line, symbol)
    db_schema_target: Optional[Tuple[str, int, str]] = None  # (file_path, line, symbol)

    for f in parsed_files:
        fpath = f["path"]
        stem_low = Path(fpath).stem.lower()
        sym_lines = f.get("symbol_lines") or {}
        if fpath.endswith(".prisma") and f.get("db_models"):
            first_model = f["db_models"][0]
            db_schema_target = (fpath, first_model.get("line", 1), first_model["class_name"])
        elif f.get("db_models") and not db_schema_target:
            first_model = f["db_models"][0]
            db_schema_target = (fpath, first_model.get("line", 1), first_model["class_name"])

        if stem_low in ("db", "prisma", "database", "client") and any(
            k in sym_lines for k in ("db", "prisma", "engine", "SessionLocal", "get_db", "pool")
        ):
            for sym_k in ("db", "prisma", "engine", "get_db", "SessionLocal", "pool"):
                if sym_k in sym_lines:
                    db_client_target = (fpath, sym_lines[sym_k], sym_k)
                    break

    # Detect inferred infrastructure nodes (PostgreSQL, Redis, Task Queue)
    postgres_evidence: List[str] = []
    redis_evidence: List[str] = []
    queue_evidence: List[str] = []

    # Put db_client_target and db_schema_target first in postgres_evidence so evidence is prioritized by actual DB code
    if db_client_target:
        postgres_evidence.append(db_client_target[0])
    if db_schema_target:
        postgres_evidence.append(db_schema_target[0])

    for f in parsed_files:
        fpath = f["path"]
        fname_lower = Path(fpath).name.lower()
        content_lower = (f.get("content") or "")[:12000].lower()

        if f.get("has_db_client_import") or f.get("db_models"):
            postgres_evidence.append(fpath)
        if "Redis" in f.get("db_usage", []):
            redis_evidence.append(fpath)
        if f.get("queue_usage"):
            queue_evidence.append(fpath)

        if fname_lower in ("docker-compose.yml", "docker-compose.yaml", "pyproject.toml", "package.json", "schema.prisma", ".env.example"):
            if any(k in content_lower for k in ("postgres", "postgresql", "psycopg", "pgvector", "sqlmodel", "sqlalchemy", "drizzle-orm", "@prisma/client")):
                postgres_evidence.append(fpath)
            if any(k in content_lower for k in ("redis", "ioredis", "@upstash/redis")):
                redis_evidence.append(fpath)
            if any(k in content_lower for k in ("celery", "bullmq", "inngest", "rabbitmq", "dramatiq")):
                queue_evidence.append(fpath)

    postgres_evidence = list(dict.fromkeys(postgres_evidence))
    redis_evidence = list(dict.fromkeys(redis_evidence))
    queue_evidence = list(dict.fromkeys(queue_evidence))

    all_db_models = [m for n in nodes for m in n.get("dbModels", [])]

    db_node_id = None
    if postgres_evidence and not any(n["type"] == "database" for n in nodes):
        db_node_id = "postgres_db"
        db_node = {
            "id": db_node_id,
            "name": "PostgreSQL",
            "label": "DATABASE",
            "type": "database",
            "path": None,
            "inferred": True,
            "grouped": False,
            "memberFiles": [],
            "evidence": postgres_evidence[:12],
            "files": len(postgres_evidence),
            "functions": len(all_db_models),
            "language": "SQL",
            "icon": "database",
            "color": "#7dd3fc",
            "topFiles": [Path(p).name for p in postgres_evidence[:3]],
            "keyFiles": [{"name": Path(p).name, "path": p, "functions": 0} for p in postgres_evidence[:6]],
            "routes": [],
            "dbModels": all_db_models,
            "description": f"Inferred PostgreSQL database referenced across {len(postgres_evidence)} files ({', '.join(Path(p).name for p in postgres_evidence[:3])}).",
        }
        nodes.append(db_node)
        node_by_id[db_node_id] = db_node

    redis_node_id = None
    if redis_evidence and not any(n["type"] == "cache" for n in nodes):
        redis_node_id = "redis_cache"
        redis_node = {
            "id": redis_node_id,
            "name": "Redis Cache",
            "label": "CACHE",
            "type": "cache",
            "path": None,
            "inferred": True,
            "grouped": False,
            "memberFiles": [],
            "evidence": redis_evidence[:12],
            "files": len(redis_evidence),
            "functions": 0,
            "language": "Redis",
            "icon": "layers",
            "color": "#fda4af",
            "topFiles": [Path(p).name for p in redis_evidence[:3]],
            "keyFiles": [{"name": Path(p).name, "path": p, "functions": 0} for p in redis_evidence[:6]],
            "routes": [],
            "dbModels": [],
            "description": f"Inferred Redis cache/store referenced in {len(redis_evidence)} files.",
        }
        nodes.append(redis_node)
        node_by_id[redis_node_id] = redis_node

    queue_node_id = None
    if queue_evidence and not any(n["type"] == "queue" for n in nodes):
        queue_node_id = "task_queue"
        queue_node = {
            "id": queue_node_id,
            "name": "Task Queue",
            "label": "QUEUE WORKER",
            "type": "queue",
            "path": None,
            "inferred": True,
            "grouped": False,
            "memberFiles": [],
            "evidence": queue_evidence[:12],
            "files": len(queue_evidence),
            "functions": 0,
            "language": "Queue",
            "icon": "activity",
            "color": "#fcd34d",
            "topFiles": [Path(p).name for p in queue_evidence[:3]],
            "keyFiles": [{"name": Path(p).name, "path": p, "functions": 0} for p in queue_evidence[:6]],
            "routes": [],
            "dbModels": [],
            "description": f"Inferred background task queue referenced in {len(queue_evidence)} files.",
        }
        nodes.append(queue_node)
        node_by_id[queue_node_id] = queue_node

    # Detect external services from real import statements (LLM APIs, vector DBs, Docker, payments, email).
    # Each service becomes an inferred node; edges carry the exact import line as evidence.
    ext_hits: List[Tuple[str, str, str, int, str]] = []  # (src_nid, service_key, file, line, module)
    ext_providers: Dict[str, List[str]] = defaultdict(list)
    ext_evidence: Dict[str, List[str]] = defaultdict(list)
    for f in parsed_files:
        src = file_to_node.get(f["path"])
        if not src:
            continue
        for imp in f.get("imports", []):
            if imp.get("type_only"):
                continue
            mod = (imp.get("module") or "").strip()
            hit = match_external_service(mod)
            if not hit:
                continue
            key, provider = hit
            ext_hits.append((src, key, f["path"], int(imp.get("line") or 1), mod))
            if provider not in ext_providers[key]:
                ext_providers[key].append(provider)
            if f["path"] not in ext_evidence[key]:
                ext_evidence[key].append(f["path"])
    ext_node_ids: Dict[str, str] = {}
    for key, providers in ext_providers.items():
        spec = EXTERNAL_SERVICE_SPECS[key]
        nid = f"ext_{key}"
        if nid in node_by_id:
            continue
        evidence = ext_evidence[key]
        name = spec["name"].format(providers=" / ".join(providers))
        node = {
            "id": nid,
            "name": name,
            "label": spec["label"],
            "type": spec["type"],
            "path": None,
            "inferred": True,
            "external": True,
            "grouped": False,
            "memberFiles": [],
            "evidence": evidence[:12],
            "files": len(evidence),
            "functions": 0,
            "language": providers[0],
            "icon": spec["icon"],
            "color": spec["color"],
            "topFiles": [Path(x).name for x in evidence[:3]],
            "keyFiles": [{"name": Path(x).name, "path": x, "functions": 0} for x in evidence[:6]],
            "routes": [],
            "dbModels": [],
            "description": f"External {spec['label'].lower()} ({', '.join(providers)}) imported in {len(evidence)} files.",
        }
        nodes.append(node)
        node_by_id[nid] = node
        ext_node_ids[key] = nid

    workspace_pkg_to_node: Dict[str, str] = {}
    for f in parsed_files:
        if Path(f["path"]).name == "package.json":
            parent_dir = str(Path(f["path"]).parent).replace("\\", "/")
            m = re.search(r'"name"\s*:\s*"([^"]+)"', f.get("content") or "")
            if m:
                pkg_name = m.group(1)
                for n in nodes:
                    if n.get("path") and n["path"].lstrip("/") == parent_dir:
                        workspace_pkg_to_node[pkg_name] = n["id"]

    # Map (lang_family, module_candidate) -> exact file path (and component node_id)
    module_to_file: Dict[Tuple[str, str], str] = {}
    module_index: Dict[Tuple[str, str], str] = {}

    # Sort so non-index files register their stem, and index/__init__ files register the parent directory path
    for f in parsed_files:
        fpath = f["path"]
        nid = file_to_node.get(fpath)
        if not nid:
            continue
        lang_family = "py" if f.get("language") == "Python" else "ts"
        p = Path(fpath)
        stem = p.stem
        no_ext = str(p.with_suffix("")).replace("\\", "/")
        dotted = no_ext.replace("/", ".")
        module_index[(lang_family, no_ext)] = nid
        module_index[(lang_family, dotted)] = nid
        module_to_file[(lang_family, no_ext)] = fpath
        module_to_file[(lang_family, dotted)] = fpath

        if stem in ("index", "__init__"):
            parent_slash = str(p.parent).replace("\\", "/")
            parent_dotted = parent_slash.replace("/", ".")
            module_index.setdefault((lang_family, parent_slash), nid)
            module_index.setdefault((lang_family, parent_dotted), nid)
            module_to_file.setdefault((lang_family, parent_slash), fpath)
            module_to_file.setdefault((lang_family, parent_dotted), fpath)

        parts = no_ext.split("/")
        for i in range(len(parts)):
            sub_dotted = ".".join(parts[i:])
            sub_slash = "/".join(parts[i:])
            module_index.setdefault((lang_family, sub_dotted), nid)
            module_index.setdefault((lang_family, sub_slash), nid)
            module_to_file.setdefault((lang_family, sub_dotted), fpath)
            module_to_file.setdefault((lang_family, sub_slash), fpath)
        if stem not in ("__init__", "index", "main", "utils", "config"):
            module_index.setdefault((lang_family, stem), nid)
            module_to_file.setdefault((lang_family, stem), fpath)

    def resolve_exact_target_file_and_line(
        target_nid: str,
        lang_family: str,
        candidates: List[str],
        symbol: str,
    ) -> Tuple[str, int]:
        """
        Given a target component, module path candidates, and imported symbol,
        find the exact file in target_nid that defines `symbol` and the exact 1-based line number.
        """
        comp_files = node_files_map.get(target_nid, [])
        matched_file_path: Optional[str] = None

        for cand in candidates:
            if (lang_family, cand) in module_to_file:
                cand_fpath = module_to_file[(lang_family, cand)]
                if file_to_node.get(cand_fpath) == target_nid:
                    matched_file_path = cand_fpath
                    break
            cand_slash = cand.replace(".", "/")
            for cf in comp_files:
                no_ext = str(Path(cf["path"]).with_suffix("")).replace("\\", "/")
                if no_ext == cand_slash or no_ext.endswith("/" + cand_slash) or no_ext == f"{cand_slash}/index" or no_ext == f"{cand_slash}/__init__":
                    matched_file_path = cf["path"]
                    break
            if matched_file_path:
                break

        # 1. If we matched a specific file by import path, check if `symbol` is defined there
        if matched_file_path and matched_file_path in file_by_path:
            f_obj = file_by_path[matched_file_path]
            line = _find_symbol_line_in_file(f_obj, symbol)
            # If the matched file is an index/__init__ barrel that re-exports from another file in the same component,
            # check if another file in the component defines the symbol directly
            if Path(matched_file_path).stem in ("index", "__init__"):
                for cf in comp_files:
                    if cf["path"] == matched_file_path:
                        continue
                    if symbol in (cf.get("symbol_lines") or {}):
                        return cf["path"], cf["symbol_lines"][symbol]
            if line is not None:
                return matched_file_path, line

        # 2. Search all files in the target component for `symbol` in `symbol_lines`
        for cf in comp_files:
            sym_lines = cf.get("symbol_lines") or {}
            if symbol in sym_lines:
                return cf["path"], sym_lines[symbol]

        # 3. Search all files in the target component by declaration regex
        for cf in comp_files:
            line = _find_symbol_line_in_file(cf, symbol)
            if line is not None:
                return cf["path"], line

        # 4. Fallback to the matched file path at line 1, or first file in component
        if matched_file_path:
            return matched_file_path, 1
        if comp_files:
            return comp_files[0]["path"], 1
        return "index", 1

    edge_symbols: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    edge_evidence: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    seen_evidence_keys: Dict[Tuple[str, str], Set[Tuple[str, int, str, str]]] = defaultdict(set)

    for f in parsed_files:
        src_nid = file_to_node.get(f["path"])
        if not src_nid:
            continue
        lang_family = "py" if f.get("language") == "Python" else "ts"
        f_dir = str(Path(f["path"]).parent).replace("\\", "/")
        for imp in f.get("imports", []):
            mod = imp.get("module", "").strip()
            syms = [s for s in imp.get("symbols", []) if s and s != "*"]
            imp_line = imp.get("line", 1)
            if not mod:
                continue

            target_nid = None
            pkg_subpath = ""

            for pkg_name, pkg_nid in workspace_pkg_to_node.items():
                if mod == pkg_name or mod.startswith(pkg_name + "/"):
                    target_nid = pkg_nid
                    if mod.startswith(pkg_name + "/"):
                        pkg_subpath = mod[len(pkg_name) + 1 :]
                    break

            if not target_nid and lang_family == "ts":
                if not mod.startswith((".", "/", "@/", "~/")) and not any(
                    mod == n["path"].lstrip("/") or mod.startswith(n["path"].lstrip("/") + "/")
                    for n in nodes
                    if not n.get("inferred") and n.get("path")
                ):
                    continue

            candidates: List[str] = []
            if target_nid:
                tgt_path = (node_by_id[target_nid].get("path") or "").lstrip("/")
                if pkg_subpath:
                    candidates.extend([f"{tgt_path}/src/{pkg_subpath}", f"{tgt_path}/{pkg_subpath}", pkg_subpath])
                else:
                    candidates.extend([f"{tgt_path}/src/index", f"{tgt_path}/index"])
            else:
                clean_mod = mod
                if clean_mod.startswith("@/") or clean_mod.startswith("~/"):
                    top_parts = Path(f["path"]).parts[:2]
                    if len(top_parts) == 2 and top_parts[0] in ("frontend", "backend", "web") and top_parts[1] in ("src", "app"):
                        clean_mod = f"{top_parts[0]}/{top_parts[1]}/{clean_mod[2:]}"
                    elif len(top_parts) >= 2 and top_parts[0] in CONTAINER_DIRS:
                        clean_mod = f"{top_parts[0]}/{top_parts[1]}/src/{clean_mod[2:]}"
                    else:
                        clean_mod = clean_mod[2:]
                elif clean_mod.startswith("."):
                    if lang_family == "py":
                        dots = len(clean_mod) - len(clean_mod.lstrip("."))
                        remainder = clean_mod.lstrip(".").replace(".", "/")
                        base_parts = list(Path(f_dir).parts)
                        up = max(0, dots - 1)
                        if up > 0 and up <= len(base_parts):
                            base_parts = base_parts[: len(base_parts) - up]
                        clean_mod = "/".join([*base_parts, remainder]).strip("/")
                    else:
                        clean_mod = os.path.normpath(os.path.join(f_dir, clean_mod)).replace("\\", "/")

                candidates = [clean_mod, clean_mod.lstrip("."), mod.lstrip(".")]
                for candidate in candidates:
                    if (lang_family, candidate) in module_index:
                        target_nid = module_index[(lang_family, candidate)]
                        break
                    cand_slash = candidate.replace(".", "/")
                    for n in nodes:
                        if n.get("inferred") or not n.get("path"):
                            continue
                        n_family = "py" if n["language"] == "Python" else "ts"
                        if n_family != lang_family:
                            continue
                        npath = n["path"].lstrip("/")
                        if cand_slash == npath or cand_slash.startswith(npath + "/") or npath.endswith("/" + cand_slash):
                            target_nid = n["id"]
                            break
                    if target_nid:
                        break

            if target_nid and target_nid != src_nid:
                pair = (src_nid, target_nid)
                effective_syms = syms or [mod.split(".")[-1].split("/")[-1]]
                for sym in effective_syms:
                    if len(sym) > 1:
                        edge_symbols[pair][sym] += 1
                    tgt_file, tgt_line = resolve_exact_target_file_and_line(target_nid, lang_family, candidates, sym)
                    ev_key = (f["path"], imp_line, tgt_file, sym)
                    if ev_key not in seen_evidence_keys[pair]:
                        seen_evidence_keys[pair].add(ev_key)
                        edge_evidence[pair].append({
                            "source_file": f["path"],
                            "source_line": imp_line,
                            "target_file": tgt_file,
                            "target_line": tgt_line,
                            "symbol": sym,
                        })

        # Strict DB edge rule: resolve target to exact DB client file (e.g. lib/db.ts) or schema file (e.g. prisma/schema.prisma)
        if db_node_id and src_nid != db_node_id:
            if f.get("has_db_client_import"):
                pair = (src_nid, db_node_id)
                details = f.get("db_import_details") or []
                is_schema_file = f["path"].endswith((".prisma", ".sql")) or bool(f.get("db_models"))

                if is_schema_file and db_schema_target:
                    for m in f.get("db_models", []):
                        sym = m["class_name"]
                        mline = m.get("line", 1)
                        edge_symbols[pair][sym] += 2
                        tgt_f, tgt_l, _ = db_client_target if (db_client_target and db_client_target[0] != f["path"]) else (f["path"], mline, sym)
                        # Schema file points to prisma/schema.prisma model line (or db client)
                        if f["path"].endswith(".prisma"):
                            tgt_f, tgt_l = f["path"], mline
                        ev_key = (f["path"], mline, tgt_f, sym)
                        if ev_key not in seen_evidence_keys[pair]:
                            seen_evidence_keys[pair].add(ev_key)
                            edge_evidence[pair].append({
                                "source_file": f["path"],
                                "source_line": mline,
                                "target_file": tgt_f,
                                "target_line": tgt_l,
                                "symbol": sym,
                            })
                else:
                    for det in details or [{"line": 1, "symbol": "db", "external": False}]:
                        sym = det["symbol"]
                        s_line = det["line"]
                        is_ext = bool(det.get("external", False))
                        edge_symbols[pair][sym] += 1
                        if is_ext:
                            tgt_f = det.get("module") or "@prisma/client"
                            tgt_l = None
                        elif db_client_target:
                            tgt_f, tgt_l, _ = db_client_target
                        elif db_schema_target:
                            tgt_f, tgt_l, _ = db_schema_target
                        else:
                            tgt_f, tgt_l = f["path"], s_line
                        ev_key = (f["path"], s_line, str(tgt_f), sym)
                        if ev_key not in seen_evidence_keys[pair]:
                            seen_evidence_keys[pair].add(ev_key)
                            ev_obj: Dict[str, Any] = {
                                "source_file": f["path"],
                                "source_line": s_line,
                                "target_file": tgt_f,
                                "target_line": tgt_l,
                                "symbol": sym,
                            }
                            if is_ext:
                                ev_obj["external"] = True
                            edge_evidence[pair].append(ev_obj)

        if redis_node_id and src_nid != redis_node_id:
            if "Redis" in f.get("db_usage", []):
                pair = (src_nid, redis_node_id)
                edge_symbols[pair]["redis"] += 1
                tgt_f = redis_evidence[0] if redis_evidence else f["path"]
                edge_evidence[pair].append({
                    "source_file": f["path"],
                    "source_line": 1,
                    "target_file": tgt_f,
                    "target_line": 1,
                    "symbol": "redis",
                })

        if queue_node_id and src_nid != queue_node_id:
            if f.get("queue_usage"):
                pair = (src_nid, queue_node_id)
                edge_symbols[pair]["enqueue"] += 1
                tgt_f = queue_evidence[0] if queue_evidence else f["path"]
                edge_evidence[pair].append({
                    "source_file": f["path"],
                    "source_line": 1,
                    "target_file": tgt_f,
                    "target_line": 1,
                    "symbol": "enqueue",
                })

    for src, key, fpath, line, mod in ext_hits:
        nid = ext_node_ids.get(key)
        if not nid or src == nid:
            continue
        pair = (src, nid)
        edge_symbols[pair][mod.split(".")[0].split("/")[-1] if not mod.startswith("@") else mod] += 1
        edge_evidence[pair].append({
            "source_file": fpath,
            "source_line": line,
            "target_file": mod,
            "target_line": None,
            "symbol": mod,
            "external": True,
        })

    fe_nodes = [n for n in nodes if n["type"] == "frontend"]
    sdk_nodes = [n for n in nodes if n["type"] == "library" and "client" in (n.get("path") or "").lower()]
    api_nodes = [n for n in nodes if n["type"] == "api"]

    if fe_nodes and sdk_nodes and api_nodes:
        for sdk in sdk_nodes:
            for api in api_nodes:
                pair = (sdk["id"], api["id"])
                if pair not in edge_symbols:
                    edge_symbols[pair]["REST /api/v1"] += 3
                    src_f = f"{(sdk.get('path') or '').lstrip('/')}/{sdk['topFiles'][0]}"
                    tgt_f = f"{(api.get('path') or '').lstrip('/')}/{api['topFiles'][0]}"
                    edge_evidence[pair].append({
                        "source_file": src_f,
                        "source_line": 1,
                        "target_file": tgt_f,
                        "target_line": 1,
                        "symbol": "REST /api/v1",
                    })

    edges: List[Dict[str, Any]] = []
    for (src, tgt), sym_counter in edge_symbols.items():
        top_syms = [s for s, _ in sym_counter.most_common(2)]
        label = ", ".join(top_syms) if top_syms else "imports"
        if len(label) > 20:
            label = top_syms[0][:19]

        ev_list = edge_evidence.get((src, tgt), [])
        # Sort evidence so the most frequent symbol's evidence appears first
        top_sym_set = set(top_syms)
        ev_sorted = sorted(ev_list, key=lambda item: (0 if item["symbol"] in top_sym_set else 1, item["source_file"], item["source_line"]))
        primary_ev = ev_sorted[0] if ev_sorted else None

        src_file = f"{primary_ev['source_file']}:{primary_ev['source_line']}" if primary_ev else "index:1"
        if primary_ev:
            if primary_ev.get("external") or primary_ev.get("target_line") is None:
                tgt_file = f"{primary_ev['target_file']} (external)"
            else:
                tgt_file = f"{primary_ev['target_file']}:{primary_ev['target_line']}"
        else:
            tgt_file = "index:1"

        edges.append({
            "source": src,
            "target": tgt,
            "label": label,
            "symbols": [s for s, _ in sym_counter.most_common(6)],
            "sourceFile": src_file,
            "targetFile": tgt_file,
            "evidence": ev_sorted[:15],
        })

    db_tables: List[Dict[str, Any]] = []
    seen_tables: Set[str] = set()
    for n in nodes:
        for m in n.get("dbModels", []):
            tname = m["name"]
            if tname not in seen_tables:
                seen_tables.add(tname)
                db_tables.append({
                    "name": tname,
                    "fields": m["fields"][:5],
                })

    chunks_out: List[Dict[str, Any]] = []
    for f in parsed_files:
        comp_id = file_to_node.get(f["path"])
        if not comp_id:
            continue
        for ch in f.get("chunks", []):
            chunks_out.append({
                **ch,
                "component_id": comp_id,
            })

    return {
        "nodes": nodes,
        "edges": edges,
        "database": db_tables[:6],
        "chunks": chunks_out,
    }
