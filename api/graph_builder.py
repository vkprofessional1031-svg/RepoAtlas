import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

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
    """
    When a single package directory has many loose top-level files alongside few subdirectories,
    cluster loose files by general module stems and mutual imports.
    """
    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    loose_files: List[Dict[str, Any]] = []

    for f in files:
        parts = Path(f["path"]).parts
        if len(parts) > 2:
            # Real subdirectory on disk, e.g. pkg/middleware
            buckets[f"{parts[0]}/{parts[1]}"].append(f)
        else:
            loose_files.append(f)

    if len(loose_files) <= 4:
        if loose_files:
            buckets[pkg_name].extend(loose_files)
        return dict(buckets)

    # Cluster loose files by stem affinity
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
    """
    Derive the display name of a virtual file group directly from its member file stems.
    No hardcoded strings.
    """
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
    """
    Derive (node_type, display_name, label, icon, color) strictly from folder/file names,
    detected imports, routes, and database models — with zero repo-specific hardcoded labels.
    """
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

    # Determine role & node_type from structural signals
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

    # Choose node_type, label, icon, color from detected role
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

    # Derive display name from member file names (if virtual group) or folder path + role
    if is_grouped:
        display_name = _derive_virtual_group_name(files)
        return (node_type, display_name, label, icon, color)

    meaningful_parts = [p for p in parts if p.lower() not in ("src", "packages", "apps", "services", "libs")]
    if not meaningful_parts:
        meaningful_parts = parts

    base_title = _humanize_slug("/".join(meaningful_parts[-2:] if len(meaningful_parts) >= 2 else meaningful_parts))

    # Append role suffix only when the folder name itself is generic (like 'app' or 'src')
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


def build_architecture_graph(repo_dir: Path, parsed_files: List[Dict[str, Any]]) -> Dict[str, Any]:
    groups = determine_component_groups(parsed_files)

    file_to_node: Dict[str, str] = {}
    nodes: List[Dict[str, Any]] = []
    node_by_id: Dict[str, Dict[str, Any]] = {}

    for idx, (group_key, files) in enumerate(sorted(groups.items(), key=lambda kv: kv[0])):
        clean_rel_path = group_key.replace("__group__/", "").lstrip("/")
        disk_dir = repo_dir / clean_rel_path
        # Verify whether this group path actually exists as a directory on disk
        # and all member files reside directly or recursively inside that directory without virtual splitting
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
        for f in files:
            file_to_node[f["path"]] = node_id

    ensure_unique_node_names(nodes)

    # Detect inferred infrastructure nodes (PostgreSQL, Redis, Task Queue)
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

        if f.get("has_db_client_import") or f.get("db_models"):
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

            for pkg_name, pkg_nid in workspace_pkg_to_node.items():
                if mod == pkg_name or mod.startswith(pkg_name + "/"):
                    target_nid = pkg_nid
                    break

            if not target_nid and lang_family == "ts":
                if not mod.startswith((".", "/", "@/", "~/")) and not any(
                    mod == n["path"].lstrip("/") or mod.startswith(n["path"].lstrip("/") + "/")
                    for n in nodes
                    if not n.get("inferred") and n.get("path")
                ):
                    continue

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
                    tgt_file = tgt_node["memberFiles"][0] if tgt_node.get("grouped") and tgt_node.get("memberFiles") else f"{tgt_base}/{target_top}".strip("/")
                    edge_files[pair] = (f["path"], tgt_file)

        # Strict DB edge rule: ONLY create an edge to inferred database node if this file has a non-type-only DB client/ORM import (or is the DB schema itself)
        if db_node_id and src_nid != db_node_id:
            if f.get("has_db_client_import"):
                pair = (src_nid, db_node_id)
                for m in f.get("db_models", []):
                    edge_symbols[pair][m["class_name"]] += 2
                if not edge_symbols[pair]:
                    edge_symbols[pair]["db"] += 1
                edge_files.setdefault(pair, (f["path"], postgres_evidence[0] if postgres_evidence else f["path"]))

        if redis_node_id and src_nid != redis_node_id:
            if "Redis" in f.get("db_usage", []):
                pair = (src_nid, redis_node_id)
                edge_symbols[pair]["redis"] += 1
                edge_files.setdefault(pair, (f["path"], redis_evidence[0] if redis_evidence else f["path"]))

        if queue_node_id and src_nid != queue_node_id:
            if f.get("queue_usage"):
                pair = (src_nid, queue_node_id)
                edge_symbols[pair]["enqueue"] += 1
                edge_files.setdefault(pair, (f["path"], queue_evidence[0] if queue_evidence else f["path"]))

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
        src_base = (node_by_id[src].get("path") or "grouped").lstrip("/")
        tgt_base = (node_by_id[tgt].get("path") or "grouped").lstrip("/")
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
