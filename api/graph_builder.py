import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple


NODE_STYLE_BY_TYPE: Dict[str, Tuple[str, str, str]] = {
    "frontend": ("FRONTEND", "globe", "#a5b4fc"),
    "api": ("API GATEWAY", "server", "#67e8f9"),
    "auth": ("AUTH SERVICE", "shield", "#c4b5fd"),
    "service": ("SERVICE", "box", "#a5b4fc"),
    "database": ("DATABASE", "database", "#7dd3fc"),
    "cache": ("CACHE", "layers", "#fda4af"),
    "queue": ("QUEUE WORKER", "activity", "#fcd34d"),
    "library": ("SHARED LIBRARY", "code", "#c4b5fd"),
}

CONTAINER_DIRS = {"apps", "services", "packages", "libs", "modules", "workers", "crates", "cmd"}
SUB_LAYER_DIRS = {
    "api",
    "routes",
    "routers",
    "endpoints",
    "controllers",
    "core",
    "auth",
    "security",
    "models",
    "schemas",
    "db",
    "database",
    "crud",
    "services",
    "workers",
    "tasks",
    "components",
    "pages",
    "client",
    "hooks",
}


def compute_embedding(text: str, dim: int = 64) -> List[float]:
    vec = [0.0] * dim
    tokens = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    if not tokens:
        return vec
    for tok in tokens:
        h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if (h // dim) % 2 == 0 else -1.0
        vec[idx] += sign
    norm = sum(x * x for x in vec) ** 0.5
    if norm > 0:
        vec = [round(x / norm, 5) for x in vec]
    return vec


def detect_tech_stack(repo_dir: Path, parsed_files: List[Dict[str, Any]]) -> List[str]:
    stack: List[str] = []
    lang_counts = Counter(f["language"] for f in parsed_files if f.get("language") in ("TypeScript", "Python", "JavaScript", "SQL"))
    for lang, _ in lang_counts.most_common(2):
        stack.append(lang)

    all_paths = {f["path"].lower() for f in parsed_files}
    combined_content = "\n".join(
        f.get("content", "")[:8000]
        for f in parsed_files
        if Path(f["path"]).name.lower() in ("package.json", "pyproject.toml", "requirements.txt", "docker-compose.yml", "docker-compose.yaml")
    ).lower()

    if "fastapi" in combined_content:
        stack.append("FastAPI")
    elif "flask" in combined_content:
        stack.append("Flask")
    elif "django" in combined_content:
        stack.append("Django")

    if '"next"' in combined_content or "next.config" in str(all_paths):
        stack.append("Next.js")
    elif '"react"' in combined_content:
        stack.append("React")
    elif '"vue"' in combined_content:
        stack.append("Vue")

    if "sqlmodel" in combined_content:
        stack.append("SQLModel")
    elif "sqlalchemy" in combined_content:
        stack.append("SQLAlchemy")
    elif "prisma" in combined_content:
        stack.append("Prisma")

    if "postgres" in combined_content or "psycopg" in combined_content or "pgvector" in combined_content:
        stack.append("PostgreSQL")
    if "redis" in combined_content:
        stack.append("Redis")

    dedup: List[str] = []
    for item in stack:
        if item not in dedup:
            dedup.append(item)
    return dedup[:5] or ["TypeScript", "Python"]


def determine_component_groups(parsed_files: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Group code files into meaningful architectural components.
    Monorepo-aware (apps/*, services/*, packages/*, backend/*, frontend/*) and
    sub-module aware so repos like full-stack-fastapi-template split into logical architectural units
    (e.g. Frontend UI, API Client, FastAPI Endpoints, Core & Auth, CRUD & Models, etc.).
    """
    code_files = [
        f for f in parsed_files
        if f.get("language") in ("Python", "TypeScript", "JavaScript", "SQL")
        and not Path(f["path"]).name.startswith(".")
        and "test" not in Path(f["path"]).parts
        and "tests" not in Path(f["path"]).parts
        and "e2e" not in Path(f["path"]).parts
        and "alembic" not in Path(f["path"]).parts
    ]
    if not code_files:
        code_files = [f for f in parsed_files if f.get("language") in ("Python", "TypeScript", "JavaScript", "SQL")]

    # First pass: coarse top-level grouping
    coarse: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for f in code_files:
        parts = Path(f["path"]).parts
        if len(parts) == 1:
            coarse["root"].append(f)
        elif parts[0] in CONTAINER_DIRS and len(parts) >= 3:
            coarse[f"{parts[0]}/{parts[1]}"].append(f)
        else:
            coarse[parts[0]].append(f)

    # Check if we should subdivide large top-level folders (e.g. backend/app/*, frontend/src/*, src/*)
    # when total coarse groups <= 4 so the architecture graph has rich component granularity (5-9 nodes).
    non_root_coarse = {k: v for k, v in coarse.items() if k != "root" and k not in ("scripts", "docs", ".github")}
    final_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    if len(non_root_coarse) <= 4:
        for group_key, files in coarse.items():
            if group_key in ("root", "scripts", "docs", ".github"):
                continue
            # Check common inner root like backend/app or frontend/src or app/ or src/
            prefix_parts = Path(group_key).parts
            inner_prefix = list(prefix_parts)
            # Drill down through single-child wrapper dir like `app` or `src`
            for wrapper in ("app", "src"):
                matching = [f for f in files if len(Path(f["path"]).parts) > len(inner_prefix) and Path(f["path"]).parts[len(inner_prefix)] == wrapper]
                if len(matching) >= max(3, int(len(files) * 0.6)):
                    inner_prefix.append(wrapper)
                    break

            # Subdivide by immediate child under inner_prefix if it matches architectural sub-layers
            sub_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
            for f in files:
                fparts = Path(f["path"]).parts
                if len(fparts) > len(inner_prefix) + 1:
                    sub = fparts[len(inner_prefix)]
                    sub_key = "/".join([*inner_prefix, sub])
                    sub_buckets[sub_key].append(f)
                elif len(fparts) == len(inner_prefix) + 1:
                    stem = Path(f["path"]).stem.lower()
                    if stem in ("models", "schemas", "db", "database"):
                        sub_buckets["/".join([*inner_prefix, "models"])].append(f)
                    elif stem in ("crud", "service", "services"):
                        sub_buckets["/".join([*inner_prefix, "crud"])].append(f)
                    elif stem in ("security", "auth", "deps"):
                        sub_buckets["/".join([*inner_prefix, "core"])].append(f)
                    else:
                        sub_buckets["/".join(inner_prefix)].append(f)
                else:
                    sub_buckets[group_key].append(f)

            if len(sub_buckets) >= 2:
                for sk, sfiles in sub_buckets.items():
                    final_groups[sk].extend(sfiles)
            else:
                final_groups["/".join(inner_prefix)].extend(files)
    else:
        for k, v in non_root_coarse.items():
            final_groups[k] = v

    # Fallback if still empty
    if not final_groups and coarse:
        for k, v in coarse.items():
            final_groups[k] = v

    # Merge tiny sibling groups if we have more than 9 groups
    if len(final_groups) > 9:
        sorted_items = sorted(final_groups.items(), key=lambda kv: len(kv[1]), reverse=True)
        kept = dict(sorted_items[:8])
        for k, v in sorted_items[8:]:
            parent = str(Path(k).parent)
            target = next((ek for ek in kept if ek.startswith(parent)), sorted_items[0][0])
            kept[target].extend(v)
        final_groups = kept

    return dict(final_groups)


def classify_component(group_path: str, files: List[Dict[str, Any]]) -> Tuple[str, str, str, str, str]:
    """
    Returns (node_type, display_name, label, icon, color)
    node_type in: frontend, api, service, database, cache, queue, library
    """
    lower_path = group_path.lower()
    parts = [p.lower() for p in Path(group_path).parts]
    last = parts[-1] if parts else lower_path
    first = parts[0] if parts else lower_path

    all_imports = " ".join(
        imp["module"].lower()
        for f in files
        for imp in f.get("imports", [])
    )
    has_routes = any(f.get("routes") for f in files)
    has_db_models = any(f.get("db_models") for f in files)
    langs = Counter(f.get("language", "TypeScript") for f in files)
    top_lang = langs.most_common(1)[0][0] if langs else "TypeScript"

    # Frontend classification
    if first in ("frontend", "web", "client", "ui") or last in ("components", "pages", "hooks", "views", "ui") or (
        top_lang in ("TypeScript", "JavaScript") and ("react" in all_imports or "@tanstack" in all_imports or "next" in all_imports)
    ):
        if last == "client":
            return ("library", "API Client SDK", "CLIENT SDK", "code", "#c4b5fd")
        if last == "routes" or last == "pages":
            return ("frontend", "Frontend Routes", "FRONTEND · ROUTES", "globe", "#a5b4fc")
        if last == "components":
            return ("frontend", "React UI Components", "FRONTEND · UI", "globe", "#a5b4fc")
        if last == "hooks":
            return ("frontend", "Frontend Hooks & Auth", "FRONTEND", "shield", "#c4b5fd")
        return ("frontend", "Web Frontend", "FRONTEND", "globe", "#a5b4fc")

    # API / Router classification
    if last in ("api", "routes", "routers", "endpoints", "controllers", "gateway") or (has_routes and top_lang == "Python"):
        framework = "FASTAPI" if "fastapi" in all_imports else "FLASK" if "flask" in all_imports else "API"
        return ("api", f"{framework.title()} Gateway & Routes" if last == "api" else f"API {last.title()}", f"API · {framework}", "server", "#67e8f9")

    # Auth / Core / Security classification
    if last in ("auth", "security", "core"):
        return ("service", "Core & Auth Service", "SERVICE · AUTH", "shield", "#c4b5fd")

    # Database / Models / CRUD classification
    if last in ("models", "db", "database", "schemas", "prisma", "migrations") or has_db_models:
        return ("service", "Data Models & Schema", "DATA MODELS", "database", "#7dd3fc")

    if last in ("crud", "repositories", "dao"):
        return ("service", "CRUD Data Service", "SERVICE · DATA", "box", "#a5b4fc")

    # Queue / Worker classification
    if last in ("worker", "workers", "tasks", "jobs", "queue", "queues", "celery"):
        return ("queue", f"{last.title()} Worker", "QUEUE WORKER", "activity", "#fcd34d")

    # Cache classification
    if "redis" in lower_path or "cache" in lower_path:
        return ("cache", "Cache Service", "CACHE", "layers", "#fda4af")

    # Shared library / utils
    if first in ("packages", "libs", "shared") or last in ("utils", "common", "lib", "shared", "client"):
        return ("library", f"{last.title()} Library", "LIBRARY", "code", "#c4b5fd")

    # Default service
    pretty = " ".join(w.capitalize() for w in re.split(r"[-_/]", group_path) if w not in ("app", "src"))
    return ("service", pretty or "Application Service", "SERVICE", "box", "#a5b4fc")


def build_architecture_graph(repo_dir: Path, parsed_files: List[Dict[str, Any]]) -> Dict[str, Any]:
    groups = determine_component_groups(parsed_files)

    # Map every file path to its component node_id
    file_to_node: Dict[str, str] = {}
    nodes: List[Dict[str, Any]] = []
    node_by_id: Dict[str, Dict[str, Any]] = {}

    for idx, (group_path, files) in enumerate(sorted(groups.items(), key=lambda kv: kv[0])):
        node_id = re.sub(r"[^a-zA-Z0-9_]", "_", group_path).strip("_").lower() or f"comp_{idx}"
        node_type, name, label, icon, color = classify_component(group_path, files)
        langs = Counter(f.get("language", "TypeScript") for f in files)
        primary_lang = langs.most_common(1)[0][0] if langs else "TypeScript"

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

    # Check if repository uses PostgreSQL or Redis (via docker-compose.yml or DB usage) and add infrastructure node(s)
    all_text_lower = "\n".join(
        f.get("content", "")[:10000]
        for f in parsed_files
        if Path(f["path"]).name.lower() in ("docker-compose.yml", "docker-compose.yaml", "pyproject.toml", "package.json", "config.py", "db.py")
    ).lower()
    all_db_models = [m for n in nodes for m in n.get("dbModels", [])]

    has_postgres = any(k in all_text_lower for k in ("postgres", "postgresql", "psycopg", "sqlmodel", "sqlalchemy", "pgvector")) or bool(all_db_models)
    has_redis = any(k in all_text_lower for k in ("redis", "rq", "celery", "ioredis"))

    db_node_id = None
    if has_postgres and not any(n["type"] == "database" for n in nodes):
        db_node_id = "postgres_db"
        sql_files = [f for f in parsed_files if f["path"].endswith(".sql") or "alembic" in f["path"] or "models" in f["path"]]
        db_node = {
            "id": db_node_id,
            "name": "PostgreSQL",
            "label": "DATABASE",
            "type": "database",
            "path": "/database/postgres",
            "files": max(1, len(sql_files)),
            "functions": len(all_db_models),
            "language": "SQL",
            "icon": "database",
            "color": "#7dd3fc",
            "topFiles": [Path(f["path"]).name for f in sql_files[:2]] or ["models.py", "db.py"],
            "keyFiles": [
                {"name": Path(f["path"]).name, "path": f["path"], "functions": f.get("functions_count", 0)}
                for f in sql_files[:4]
            ],
            "routes": [],
            "dbModels": all_db_models,
            "description": f"PostgreSQL relational database storing {len(all_db_models) or 'application'} tables and persistence state.",
        }
        nodes.append(db_node)
        node_by_id[db_node_id] = db_node

    redis_node_id = None
    if has_redis and not any(n["type"] == "cache" for n in nodes):
        redis_node_id = "redis_cache"
        redis_node = {
            "id": redis_node_id,
            "name": "Redis Cache",
            "label": "CACHE",
            "type": "cache",
            "path": "/infra/redis",
            "files": 1,
            "functions": 0,
            "language": "Redis",
            "icon": "layers",
            "color": "#fda4af",
            "topFiles": ["docker-compose.yml"],
            "keyFiles": [{"name": "docker-compose.yml", "path": "docker-compose.yml", "functions": 0}],
            "routes": [],
            "dbModels": [],
            "description": "Redis in-memory data store for caching, sessions, and job queues.",
        }
        nodes.append(redis_node)
        node_by_id[redis_node_id] = redis_node

    # Build lookup index for resolving imports across components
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
            clean_mod = mod
            if clean_mod.startswith("@/") or clean_mod.startswith("~/"):
                # Resolve relative to top-level app dir (e.g. frontend/src)
                top_parts = Path(f["path"]).parts[:2]
                prefix = "/".join(top_parts) if len(top_parts) == 2 and top_parts[1] in ("src", "app") else Path(f["path"]).parts[0]
                clean_mod = f"{prefix}/{clean_mod[2:]}"
            elif clean_mod.startswith("."):
                rel_resolved = os.path.normpath(os.path.join(f_dir, clean_mod.lstrip("."))).replace("\\", "/")
                if mod.startswith(".."):
                    rel_resolved = os.path.normpath(os.path.join(f_dir, mod)).replace("\\", "/")
                clean_mod = rel_resolved

            for candidate in (clean_mod, clean_mod.lstrip("."), mod.lstrip(".")):
                if (lang_family, candidate) in module_index:
                    target_nid = module_index[(lang_family, candidate)]
                    break
                cand_slash = candidate.replace(".", "/")
                for n in nodes:
                    n_family = "py" if n["language"] == "Python" else "ts"
                    if n_family != lang_family:
                        continue
                    npath = n["path"].lstrip("/")
                    if npath.endswith(cand_slash) or cand_slash.startswith(npath.split("/")[-1] + "/"):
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
                    target_top = node_by_id[target_nid]["topFiles"][0] if node_by_id[target_nid]["topFiles"] else "index.ts"
                    edge_files[pair] = (f["path"], f"{node_by_id[target_nid]['path'].lstrip('/')}/{target_top}")

        # Connect DB usage to postgres_db node
        if db_node_id and src_nid != db_node_id:
            if f.get("db_usage") and any(u in ("SQLAlchemy/SQLModel", "Prisma", "SQL") for u in f["db_usage"]):
                pair = (src_nid, db_node_id)
                for m in f.get("db_models", []):
                    edge_symbols[pair][m["class_name"]] += 2
                if not edge_symbols[pair]:
                    edge_symbols[pair]["SQLModel query"] += 1
                edge_files.setdefault(pair, (f["path"], "database/postgres/schema.sql"))

        if redis_node_id and src_nid != redis_node_id:
            if "Redis" in f.get("db_usage", []):
                pair = (src_nid, redis_node_id)
                edge_symbols[pair]["Redis client"] += 1
                edge_files.setdefault(pair, (f["path"], "infra/redis"))

    # Also bridge Frontend -> API across HTTP/OpenAPI client when present
    fe_nodes = [n for n in nodes if n["type"] == "frontend"]
    sdk_nodes = [n for n in nodes if n["type"] == "library" and "client" in n["path"].lower()]
    api_nodes = [n for n in nodes if n["type"] == "api"]

    if fe_nodes and sdk_nodes and api_nodes:
        for sdk in sdk_nodes:
            for api in api_nodes:
                pair = (sdk["id"], api["id"])
                if pair not in edge_symbols:
                    edge_symbols[pair]["REST /api/v1"] += 3
                    edge_files[pair] = (
                        f"{sdk['path'].lstrip('/')}/{sdk['topFiles'][0]}",
                        f"{api['path'].lstrip('/')}/{api['topFiles'][0]}",
                    )
    elif fe_nodes and api_nodes:
        pair = (fe_nodes[0]["id"], api_nodes[0]["id"])
        if pair not in edge_symbols:
            edge_symbols[pair]["HTTPS /api"] += 3
            edge_files[pair] = (
                f"{fe_nodes[0]['path'].lstrip('/')}/{fe_nodes[0]['topFiles'][0]}",
                f"{api_nodes[0]['path'].lstrip('/')}/{api_nodes[0]['topFiles'][0]}",
            )

    edges: List[Dict[str, Any]] = []
    for (src, tgt), sym_counter in edge_symbols.items():
        top_syms = [s for s, _ in sym_counter.most_common(2)]
        label = ", ".join(top_syms) if top_syms else "imports"
        if len(label) > 20:
            label = top_syms[0][:19]
        src_file, tgt_file = edge_files.get((src, tgt), (f"{node_by_id[src]['path']}/index", f"{node_by_id[tgt]['path']}/index"))
        edges.append({
            "source": src,
            "target": tgt,
            "label": label,
            "symbols": [s for s, _ in sym_counter.most_common(6)],
            "sourceFile": src_file,
            "targetFile": tgt_file,
        })

    # Extract database schema tables for Database perspective view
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

    return {
        "nodes": nodes,
        "edges": edges,
        "database": db_tables[:6],
    }
