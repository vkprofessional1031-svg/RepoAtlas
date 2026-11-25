import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

CONTAINER_DIRS = {"apps", "services", "packages", "libs", "modules", "workers", "crates", "cmd", "tooling"}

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

PYTHON_LIB_MODULES: Dict[str, Tuple[str, str, str, str, str]] = {
    "routing": ("api", "Routing Engine", "ROUTING", "branch", "#67e8f9"),
    "middleware": ("service", "Middleware Stack", "MIDDLEWARE", "layers", "#c4b5fd"),
    "requests": ("api", "HTTP Requests & Responses", "HTTP CORE", "globe", "#67e8f9"),
    "responses": ("api", "HTTP Requests & Responses", "HTTP CORE", "globe", "#67e8f9"),
    "websockets": ("api", "WebSocket Protocol", "WEBSOCKETS", "activity", "#67e8f9"),
    "authentication": ("service", "Auth & Permissions", "SECURITY", "shield", "#c4b5fd"),
    "endpoints": ("api", "Class Endpoints", "ENDPOINTS", "server", "#67e8f9"),
    "applications": ("service", "ASGI Application Core", "CORE", "box", "#a5b4fc"),
    "background": ("queue", "Background Tasks", "TASKS", "activity", "#fcd34d"),
    "staticfiles": ("service", "Static Files & Templates", "STATIC & TEMPLATES", "folder", "#a5b4fc"),
    "templating": ("service", "Static Files & Templates", "STATIC & TEMPLATES", "folder", "#a5b4fc"),
    "testclient": ("library", "Test Client", "TESTING", "code", "#c4b5fd"),
    "exceptions": ("library", "Exceptions & Errors", "CORE · ERRORS", "shield", "#fda4af"),
    "datastructures": ("library", "Data Structures & Types", "DATA STRUCTURES", "code", "#c4b5fd"),
}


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
    elif "starlette" in combined_content or any(p.startswith("starlette/") for p in all_paths):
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


def _group_single_python_package(pkg_name: str, files: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    When a repository is a single Python library package (e.g., starlette/*.py) with mostly flat files
    or a couple subpackages, group its files into cohesive architectural modules instead of 1 giant node.
    """
    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for f in files:
        parts = Path(f["path"]).parts
        if len(parts) > 2:
            # Subpackage folder e.g. starlette/middleware
            buckets[f"{parts[0]}/{parts[1]}"].append(f)
        else:
            stem = Path(f["path"]).stem.lower()
            if stem in ("routing", "endpoints", "schemas"):
                buckets[f"{pkg_name}/routing"].append(f)
            elif stem in ("requests", "responses", "formparsers"):
                buckets[f"{pkg_name}/http"].append(f)
            elif stem in ("websockets",):
                buckets[f"{pkg_name}/websockets"].append(f)
            elif stem in ("authentication", "exceptions", "status"):
                buckets[f"{pkg_name}/security"].append(f)
            elif stem in ("staticfiles", "templating", "background", "testclient"):
                buckets[f"{pkg_name}/features"].append(f)
            elif stem in ("datastructures", "types", "convertors", "_utils", "concurrency", "_compat"):
                buckets[f"{pkg_name}/core"].append(f)
            else:
                buckets[f"{pkg_name}/applications"].append(f)
    return dict(buckets)


def determine_component_groups(parsed_files: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    General component grouping strategy across:
    1. Multi-package monorepos (apps/*, packages/*, services/*)
    2. Client/server split repos (backend/*, frontend/*)
    3. Single-app repos (Next.js app/, components/, lib/, hooks/, pages/)
    4. Single-package Python/JS libraries (e.g. starlette/*)
    """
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

    # Check if this is a monorepo with apps/* or packages/* or services/*
    monorepo_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    non_mono_files: List[Dict[str, Any]] = []
    for f in code_files:
        parts = Path(f["path"]).parts
        if len(parts) >= 3 and parts[0] in CONTAINER_DIRS:
            if parts[0] == "tooling":
                continue
            monorepo_groups[f"{parts[0]}/{parts[1]}"].append(f)
        else:
            non_mono_files.append(f)

    # Case 1: Monorepo with >= 3 workspace packages (e.g. create-t3-turbo: apps/nextjs, apps/expo, packages/api, packages/auth, packages/db, packages/ui)
    if len(monorepo_groups) >= 3:
        for f in non_mono_files:
            parts = Path(f["path"]).parts
            if len(parts) >= 2 and parts[0] not in IGNORED_TOP_DIRS:
                monorepo_groups[parts[0]].append(f)
        return dict(monorepo_groups)

    # Coarse top-level directories
    coarse: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for f in code_files:
        parts = Path(f["path"]).parts
        if len(parts) == 1:
            continue
        elif parts[0] in CONTAINER_DIRS and len(parts) >= 3:
            coarse[f"{parts[0]}/{parts[1]}"].append(f)
        else:
            coarse[parts[0]].append(f)

    # Filter out 1-file root utility folders (like copier/cookiecutter `hooks`) when real app folders exist
    if len(coarse) > 2:
        coarse = {
            k: v
            for k, v in coarse.items()
            if not (k == "hooks" and all(f.get("language") == "Python" for f in v))
        }

    # Case 2: Single Python package library (e.g. starlette/ where 1 top-level folder holds >80% of code files)
    if len(coarse) == 1:
        only_key, only_files = next(iter(coarse.items()))
        langs = Counter(f.get("language") for f in only_files)
        if langs.most_common(1)[0][0] == "Python":
            sub_dirs = {Path(f["path"]).parts[1] for f in only_files if len(Path(f["path"]).parts) > 2}
            if len(sub_dirs) <= 2 and len(only_files) >= 6:
                return _group_single_python_package(only_key, only_files)

    # Case 3: Single-app repo with top-level architectural folders (e.g. shadcn-ui/taxonomy: app/, components/, lib/, hooks/, config/, prisma/)
    if len(coarse) >= 4 and not any(k in ("backend", "frontend", "server", "client") for k in coarse):
        final_single: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for group_key, files in coarse.items():
            if group_key == "app" or group_key == "src/app":
                api_files = [f for f in files if "api" in Path(f["path"]).parts]
                page_files = [f for f in files if "api" not in Path(f["path"]).parts]
                if api_files and page_files:
                    final_single[f"{group_key}/api"].extend(api_files)
                    final_single[group_key].extend(page_files)
                    continue
            final_single[group_key].extend(files)
        return _trim_component_groups(dict(final_single))

    # Case 4: Client/server or 1-3 large top-level folders (e.g. backend/ + frontend/, or src/) -> drill into inner architectural layers
    final_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for group_key, files in coarse.items():
        if group_key.startswith("packages/") or group_key.startswith("libs/"):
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
                sub_key = "/".join([*inner_sub_path(prefix_parts, sub)])
                sub_buckets[sub_key].append(f)
            else:
                sub_buckets["/".join(prefix_parts)].append(f)

        if len(sub_buckets) >= 2:
            for sk, sfiles in sub_buckets.items():
                final_groups[sk].extend(sfiles)
        else:
            final_groups["/".join(prefix_parts)].extend(files)

    return _trim_component_groups(dict(final_groups))


def inner_sub_path(prefix_parts: List[str], sub: str) -> List[str]:
    return [*prefix_parts, sub]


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


def _humanize_slug(slug: str) -> str:
    ACRONYMS = {"api": "API", "ui": "UI", "db": "DB", "sdk": "SDK", "ssr": "SSR", "trpc": "tRPC", "http": "HTTP", "asgi": "ASGI", "jwt": "JWT", "mdx": "MDX", "orm": "ORM"}
    words = [w for w in re.split(r"[-_/]", slug) if w]
    return " ".join(ACRONYMS.get(w.lower(), w.capitalize()) for w in words)


def classify_component(group_path: str, files: List[Dict[str, Any]]) -> Tuple[str, str, str, str, str]:
    """
    Derive an accurate, descriptive (node_type, display_name, label, icon, color)
    from folder names, imports, routes, and framework signals.
    """
    lower_path = group_path.lower()
    parts = [p.lower() for p in Path(group_path).parts]
    last = parts[-1] if parts else lower_path
    first = parts[0] if parts else lower_path
    parent = parts[-2] if len(parts) >= 2 else ""

    all_imports = " ".join(imp["module"].lower() for f in files for imp in f.get("imports", []))
    has_routes = any(f.get("routes") for f in files)
    has_db_models = any(f.get("db_models") for f in files)
    langs = Counter(f.get("language", "TypeScript") for f in files)
    top_lang = langs.most_common(1)[0][0] if langs else "TypeScript"

    # Special domain-specific folders (e.g. react-email, email templates, expo mobile app, nextjs web app)
    if "email" in lower_path:
        return ("library", "Email Templates", "LIBRARY · EMAIL", "code", "#c4b5fd")
    if "expo" in lower_path or "mobile" in lower_path:
        return ("frontend", "Expo Mobile App", "FRONTEND · MOBILE", "globe", "#a5b4fc")
    if "tanstack" in lower_path:
        return ("frontend", "TanStack Start App", "FRONTEND · TANSTACK", "globe", "#a5b4fc")
    if last in ("nextjs", "web") and first == "apps":
        return ("frontend", "Next.js Web App", "FRONTEND · NEXT.JS", "globe", "#a5b4fc")
    if last == "ui" and first == "packages":
        return ("library", "Shared UI Kit", "LIBRARY · UI", "layers", "#a5b4fc")
    if last == "validators" or "validator" in lower_path:
        return ("library", "Schema Validators", "LIBRARY · ZOD", "shield", "#c4b5fd")
    if last == "db" and first == "packages":
        return ("service", "Database Client & Schema", "DATA LAYER", "database", "#7dd3fc")
    if last == "auth" and first == "packages":
        return ("service", "Auth Package", "SERVICE · AUTH", "shield", "#c4b5fd")
    if last == "api" and first == "packages":
        label = "API · TRPC" if "trpc" in all_imports else "API PACKAGE"
        return ("api", "tRPC API Routers" if "trpc" in all_imports else "API Layer", label, "server", "#67e8f9")

    # Python library module buckets (e.g. starlette/*)
    if top_lang == "Python" and first not in ("backend", "apps", "services"):
        if last == "routing":
            return ("api", "URL Routing Engine", "LIBRARY · ROUTING", "branch", "#67e8f9")
        if last == "middleware":
            return ("service", "ASGI Middleware Stack", "LIBRARY · MIDDLEWARE", "layers", "#c4b5fd")
        if last == "http":
            return ("api", "HTTP Requests & Responses", "LIBRARY · HTTP", "globe", "#67e8f9")
        if last == "websockets":
            return ("api", "WebSocket Protocol", "LIBRARY · WEBSOCKETS", "activity", "#67e8f9")
        if last == "security":
            return ("service", "Auth & Exception Handling", "LIBRARY · SECURITY", "shield", "#c4b5fd")
        if last == "features":
            return ("service", "Static Files, Templates & Tasks", "LIBRARY · FEATURES", "box", "#a5b4fc")
        if last == "core":
            return ("library", "Data Structures & Utilities", "LIBRARY · CORE", "code", "#c4b5fd")
        if last == "applications":
            return ("service", f"{_humanize_slug(first)} Application Core", "ASGI CORE", "server", "#67e8f9")

    # Next.js / React app directories
    if group_path in ("app", "src/app"):
        return ("frontend", "Next.js App Router", "FRONTEND · ROUTES", "globe", "#a5b4fc")
    if group_path in ("app/api", "src/app/api", "pages/api", "src/pages/api"):
        return ("api", "Next.js API Routes", "API · NEXT.JS", "server", "#67e8f9")
    if last == "components":
        prefix = "React " if first in ("frontend", "src", "components") else f"{_humanize_slug(first)} "
        return ("frontend", f"{prefix}UI Components".strip(), "FRONTEND · UI", "globe", "#a5b4fc")
    if last in ("routes", "pages"):
        return ("frontend", "Frontend Pages & Routes", "FRONTEND · ROUTES", "globe", "#a5b4fc")
    if last == "hooks":
        return ("frontend", "React Hooks", "FRONTEND · HOOKS", "code", "#c4b5fd")
    if last == "styles":
        return ("frontend", "Styles & Theme", "FRONTEND · STYLES", "layers", "#a5b4fc")
    if last == "config":
        return ("library", "Site & App Configuration", "CONFIGURATION", "settings", "#c4b5fd")
    if last == "content":
        return ("library", "MDX Content Layer", "CONTENT", "folder", "#a5b4fc")
    if last == "client":
        return ("library", "API Client SDK", "CLIENT SDK", "code", "#c4b5fd")

    # Backend API / Routes
    if last in ("api", "routers", "endpoints", "controllers", "gateway") or (has_routes and top_lang == "Python"):
        framework = "FastAPI" if "fastapi" in all_imports else "Flask" if "flask" in all_imports else "API"
        return ("api", f"{framework} Routes & Endpoints", f"API · {framework.upper()}", "server", "#67e8f9")

    # Core / Auth / Security
    if last in ("auth", "security", "core"):
        return ("service", "Core & Auth Service", "SERVICE · AUTH", "shield", "#c4b5fd")

    # Prisma / Models / DB
    if last in ("prisma", "models", "db", "database", "schemas", "migrations") or has_db_models:
        if last == "prisma":
            return ("service", "Prisma Schema & Migrations", "DATA SCHEMA", "database", "#7dd3fc")
        return ("service", "Data Models & Schema", "DATA MODELS", "database", "#7dd3fc")

    if last in ("crud", "repositories", "dao"):
        return ("service", "CRUD Data Service", "SERVICE · DATA", "box", "#a5b4fc")

    # Queue / Workers
    if last in ("worker", "workers", "tasks", "jobs", "queue", "queues", "celery"):
        return ("queue", f"{_humanize_slug(last)} Worker", "QUEUE WORKER", "activity", "#fcd34d")

    # Shared library / lib / utils
    if last in ("lib", "utils", "common", "shared", "helpers"):
        if "prisma" in all_imports or "auth" in all_imports or "stripe" in all_imports:
            return ("service", "Core Lib & Integrations", "SERVICE · LIB", "box", "#c4b5fd")
        return ("library", f"{_humanize_slug(last)} Utilities", "LIBRARY", "code", "#c4b5fd")

    # Frontend entry root (e.g. frontend/src)
    if first in ("frontend", "web", "client", "ui"):
        return ("frontend", "Frontend App Shell", "FRONTEND", "globe", "#a5b4fc")

    # Backend entry root (e.g. backend/app)
    if first == "backend":
        return ("service", "Backend Application Core", "SERVICE · BACKEND", "server", "#a5b4fc")

    pretty = _humanize_slug(group_path.replace("/src", "").replace("/app", ""))
    return ("service", pretty or "Application Service", "SERVICE", "box", "#a5b4fc")


def ensure_unique_node_names(nodes: List[Dict[str, Any]]) -> None:
    """
    Guarantee every node has a unique display name. If two nodes share the same name,
    append their relative folder path in parentheses, e.g. 'Web Frontend (frontend/src)'.
    """
    name_counts = Counter(n["name"] for n in nodes)
    for n in nodes:
        if name_counts[n["name"]] > 1 and n.get("path"):
            clean_p = n["path"].lstrip("/")
            n["name"] = f"{n['name']} ({clean_p})"


def build_architecture_graph(repo_dir: Path, parsed_files: List[Dict[str, Any]]) -> Dict[str, Any]:
    groups = determine_component_groups(parsed_files)

    file_to_node: Dict[str, str] = {}
    nodes: List[Dict[str, Any]] = []
    node_by_id: Dict[str, Dict[str, Any]] = {}

    for idx, (group_path, files) in enumerate(sorted(groups.items(), key=lambda kv: kv[0])):
        node_id = re.sub(r"[^a-zA-Z0-9_]", "_", group_path).strip("_").lower() or f"comp_{idx}"
        node_type, name, label, icon, color = classify_component(group_path, files)
        langs = Counter(f.get("language", "TypeScript") for f in files)
        primary_lang = langs.most_common(1)[0][0] if langs else "TypeScript"
        if primary_lang == "Prisma":
            primary_lang = "SQL"

        sorted_files = sorted(files, key=lambda x: (x.get("functions_count", 0), x.get("size", 0)), reverse=True)
        top_files = [Path(f["path"]).name for f in sorted_files[:3]] or ["index.ts"]
        key_files = [
            {
                "name": Path(f["path"]).name,
                "path": f["path"],
                "functions": f.get("functions_count", 0),
            }
            for f in sorted_files[:5]
        ]
        routes = [r for f in files for r in f.get("routes", [])][:12]
        db_models = [m for f in files for m in f.get("db_models", [])]

        total_fn = sum(f.get("functions_count", 0) for f in files)
        desc_parts = [f"{name} ({len(files)} files, {total_fn} functions/classes) in /{group_path}."]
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
            "path": f"/{group_path}",
            "inferred": False,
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
        for f in files:
            file_to_node[f["path"]] = node_id

    ensure_unique_node_names(nodes)

    # Detect inferred infrastructure nodes (PostgreSQL, Redis, Task Queue) with path=None, inferred=True, and evidence file list
    postgres_evidence: List[str] = []
    redis_evidence: List[str] = []
    queue_evidence: List[str] = []

    for f in parsed_files:
        fpath = f["path"]
        fname_lower = Path(fpath).name.lower()
        content_lower = (f.get("content") or "")[:12000].lower()

        if fname_lower in ("docker-compose.yml", "docker-compose.yaml", "pyproject.toml", "package.json", "schema.prisma", ".env.example"):
            if any(k in content_lower for k in ("postgres", "postgresql", "psycopg", "pgvector", "sqlmodel", "sqlalchemy", "drizzle-orm", "@prisma/client")):
                postgres_evidence.append(fpath)
            if any(k in content_lower for k in ("redis", "ioredis", "@upstash/redis")):
                redis_evidence.append(fpath)
            if any(k in content_lower for k in ("celery", "bullmq", "inngest", "rabbitmq", "dramatiq")):
                queue_evidence.append(fpath)

        if "PostgreSQL" in f.get("db_usage", []) or "Prisma" in f.get("db_usage", []) or f.get("db_models"):
            postgres_evidence.append(fpath)
        if "Redis" in f.get("db_usage", []):
            redis_evidence.append(fpath)
        if f.get("queue_usage"):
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
            "evidence": postgres_evidence[:12],
            "files": len(postgres_evidence),
            "functions": len(all_db_models),
            "language": "SQL",
            "icon": "database",
            "color": "#7dd3fc",
            "topFiles": [Path(p).name for p in postgres_evidence[:3]],
            "keyFiles": [
                {"name": Path(p).name, "path": p, "functions": 0}
                for p in postgres_evidence[:6]
            ],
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
            "evidence": redis_evidence[:12],
            "files": len(redis_evidence),
            "functions": 0,
            "language": "Redis",
            "icon": "layers",
            "color": "#fda4af",
            "topFiles": [Path(p).name for p in redis_evidence[:3]],
            "keyFiles": [
                {"name": Path(p).name, "path": p, "functions": 0}
                for p in redis_evidence[:6]
            ],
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
            "evidence": queue_evidence[:12],
            "files": len(queue_evidence),
            "functions": 0,
            "language": "Queue",
            "icon": "activity",
            "color": "#fcd34d",
            "topFiles": [Path(p).name for p in queue_evidence[:3]],
            "keyFiles": [
                {"name": Path(p).name, "path": p, "functions": 0}
                for p in queue_evidence[:6]
            ],
            "routes": [],
            "dbModels": [],
            "description": f"Inferred background task queue referenced in {len(queue_evidence)} files.",
        }
        nodes.append(queue_node)
        node_by_id[queue_node_id] = queue_node

    # Map workspace package names (from package.json) to component node_ids for monorepo resolution (e.g. @acme/api -> packages/api)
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

    # Map module stem / path fragments -> component node_id, scoped by language family
    module_index: Dict[Tuple[str, str], str] = {}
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
        parts = no_ext.split("/")
        for i in range(len(parts)):
            sub_dotted = ".".join(parts[i:])
            sub_slash = "/".join(parts[i:])
            module_index.setdefault((lang_family, sub_dotted), nid)
            module_index.setdefault((lang_family, sub_slash), nid)
        if stem not in ("__init__", "index", "main", "utils", "config"):
            module_index.setdefault((lang_family, stem), nid)

    # Resolve imports between components
    edge_symbols: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    edge_files: Dict[Tuple[str, str], Tuple[str, str]] = {}

    for f in parsed_files:
        src_nid = file_to_node.get(f["path"])
        if not src_nid:
            continue
        lang_family = "py" if f.get("language") == "Python" else "ts"
        f_dir = str(Path(f["path"]).parent).replace("\\", "/")
        for imp in f.get("imports", []):
            mod = imp.get("module", "").strip()
            syms = [s for s in imp.get("symbols", []) if s and s != "*"]
            if not mod:
                continue

            target_nid = None

            # 1. Check monorepo workspace package match (e.g. @acme/api, @acme/db/schema)
            for pkg_name, pkg_nid in workspace_pkg_to_node.items():
                if mod == pkg_name or mod.startswith(pkg_name + "/"):
                    target_nid = pkg_nid
                    break

            # Skip external third-party npm packages in TS/JS (bare specifiers that do not start with '.', '/', '@/', '~/')
            if not target_nid and lang_family == "ts":
                if not mod.startswith((".", "/", "@/", "~/")) and not any(
                    mod == n["path"].lstrip("/") or mod.startswith(n["path"].lstrip("/") + "/")
                    for n in nodes
                    if not n.get("inferred") and n.get("path")
                ):
                    continue

            # 2. Check alias (@/ or ~/) or relative import
            if not target_nid:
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
                        # Count leading dots for Python relative import
                        dots = len(clean_mod) - len(clean_mod.lstrip("."))
                        remainder = clean_mod.lstrip(".").replace(".", "/")
                        base_parts = list(Path(f_dir).parts)
                        up = max(0, dots - 1)
                        if up > 0 and up <= len(base_parts):
                            base_parts = base_parts[: len(base_parts) - up]
                        clean_mod = "/".join([*base_parts, remainder]).strip("/")
                    else:
                        clean_mod = os.path.normpath(os.path.join(f_dir, clean_mod)).replace("\\", "/")

                for candidate in (clean_mod, clean_mod.lstrip("."), mod.lstrip(".")):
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
                for sym in syms or [mod.split(".")[-1].split("/")[-1]]:
                    if len(sym) > 1:
                        edge_symbols[pair][sym] += 1
                if pair not in edge_files:
                    tgt_node = node_by_id[target_nid]
                    target_top = tgt_node["topFiles"][0] if tgt_node.get("topFiles") else "index"
                    tgt_base = (tgt_node.get("path") or "").lstrip("/")
                    edge_files[pair] = (f["path"], f"{tgt_base}/{target_top}".strip("/"))

        # Connect DB usage to inferred postgres_db node
        if db_node_id and src_nid != db_node_id:
            if any(u in ("PostgreSQL", "Prisma") for u in f.get("db_usage", [])) or f.get("db_models"):
                pair = (src_nid, db_node_id)
                for m in f.get("db_models", []):
                    edge_symbols[pair][m["class_name"]] += 2
                if not edge_symbols[pair]:
                    edge_symbols[pair]["db query"] += 1
                edge_files.setdefault(pair, (f["path"], postgres_evidence[0] if postgres_evidence else f["path"]))

        if redis_node_id and src_nid != redis_node_id:
            if "Redis" in f.get("db_usage", []):
                pair = (src_nid, redis_node_id)
                edge_symbols[pair]["Redis client"] += 1
                edge_files.setdefault(pair, (f["path"], redis_evidence[0] if redis_evidence else f["path"]))

        if queue_node_id and src_nid != queue_node_id:
            if f.get("queue_usage"):
                pair = (src_nid, queue_node_id)
                edge_symbols[pair][" enqueue"] += 1
                edge_files.setdefault(pair, (f["path"], queue_evidence[0] if queue_evidence else f["path"]))

    # Bridge Frontend -> API across HTTP/OpenAPI client when present and not already linked
    fe_nodes = [n for n in nodes if n["type"] == "frontend"]
    sdk_nodes = [n for n in nodes if n["type"] == "library" and "client" in (n.get("path") or "").lower()]
    api_nodes = [n for n in nodes if n["type"] == "api"]

    if fe_nodes and sdk_nodes and api_nodes:
        for sdk in sdk_nodes:
            for api in api_nodes:
                pair = (sdk["id"], api["id"])
                if pair not in edge_symbols:
                    edge_symbols[pair]["REST /api/v1"] += 3
                    edge_files[pair] = (
                        f"{(sdk.get('path') or '').lstrip('/')}/{sdk['topFiles'][0]}",
                        f"{(api.get('path') or '').lstrip('/')}/{api['topFiles'][0]}",
                    )

    edges: List[Dict[str, Any]] = []
    for (src, tgt), sym_counter in edge_symbols.items():
        top_syms = [s for s, _ in sym_counter.most_common(2)]
        label = ", ".join(top_syms) if top_syms else "imports"
        if len(label) > 20:
            label = top_syms[0][:19]
        src_base = (node_by_id[src].get("path") or "inferred").lstrip("/")
        tgt_base = (node_by_id[tgt].get("path") or "inferred").lstrip("/")
        src_file, tgt_file = edge_files.get((src, tgt), (f"{src_base}/index", f"{tgt_base}/index"))
        edges.append({
            "source": src,
            "target": tgt,
            "label": label,
            "symbols": [s for s, _ in sym_counter.most_common(6)],
            "sourceFile": src_file,
            "targetFile": tgt_file,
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

    # Collect code chunks with component_id attached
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
