import re
from pathlib import Path
from typing import Any, Dict, List
import tree_sitter_python as tspython
import tree_sitter_javascript as tsjavascript
import tree_sitter_typescript as tstypescript
from tree_sitter import Language, Parser

PY_LANGUAGE = Language(tspython.language())
JS_LANGUAGE = Language(tsjavascript.language())
TS_LANGUAGE = Language(tstypescript.language_typescript())
TSX_LANGUAGE = Language(tstypescript.language_tsx())

SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    "vendor",
    ".next",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "coverage",
    ".turbo",
    ".idea",
    ".vscode",
    "htmlcov",
    "playwright-report",
    "test-results",
    ".expo",
    "out",
    "target",
}

SKIP_FILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "Pipfile.lock",
    "bun.lockb",
    "cargo.lock",
    "composer.lock",
    "gemfile.lock",
}

CODE_EXTENSIONS = {
    ".py": ("Python", PY_LANGUAGE),
    ".ts": ("TypeScript", TS_LANGUAGE),
    ".tsx": ("TypeScript", TSX_LANGUAGE),
    ".js": ("JavaScript", JS_LANGUAGE),
    ".jsx": ("JavaScript", JS_LANGUAGE),
    ".mjs": ("JavaScript", JS_LANGUAGE),
    ".cjs": ("JavaScript", JS_LANGUAGE),
}

OTHER_KNOWN_EXTENSIONS = {
    ".sql": "SQL",
    ".prisma": "Prisma",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".md": "Markdown",
    ".mdx": "MDX",
    ".html": "HTML",
    ".css": "CSS",
    ".sh": "Shell",
    ".dockerfile": "Docker",
}


def should_skip_path(rel_parts: tuple[str, ...], filename: str) -> bool:
    for part in rel_parts:
        if part in SKIP_DIRS or part == ".git":
            return True
    if filename.lower() in SKIP_FILES or filename.endswith(".min.js") or filename.endswith(".map"):
        return True
    return False


def _node_text(node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def parse_python_ast(root_node, source_bytes: bytes, source_text: str, rel_path: str) -> Dict[str, Any]:
    imports: List[Dict[str, Any]] = []
    exports: List[str] = []
    functions: List[str] = []
    classes: List[str] = []
    chunks: List[Dict[str, Any]] = []
    routes: List[Dict[str, str]] = []
    db_models: List[Dict[str, Any]] = []
    db_usage: List[str] = []
    queue_usage: List[str] = []

    def walk(node):
        ntype = node.type
        if ntype == "import_statement":
            text = _node_text(node, source_bytes).strip()
            for child in node.children:
                if child.type == "dotted_name":
                    mod = _node_text(child, source_bytes)
                    imports.append({"module": mod, "symbols": [mod.split(".")[-1]], "raw": text})
                elif child.type == "aliased_import":
                    for sub in child.children:
                        if sub.type == "dotted_name":
                            mod = _node_text(sub, source_bytes)
                            imports.append({"module": mod, "symbols": [mod.split(".")[-1]], "raw": text})
        elif ntype == "import_from_statement":
            text = _node_text(node, source_bytes).strip()
            module_name = ""
            symbols: List[str] = []
            found_import_kw = False
            for child in node.children:
                if child.type == "import":
                    found_import_kw = True
                elif not found_import_kw and child.type in ("dotted_name", "relative_import"):
                    module_name = _node_text(child, source_bytes)
                elif found_import_kw:
                    if child.type == "dotted_name":
                        symbols.append(_node_text(child, source_bytes))
                    elif child.type == "aliased_import":
                        for sub in child.children:
                            if sub.type in ("dotted_name", "identifier"):
                                symbols.append(_node_text(sub, source_bytes))
                                break
                    elif child.type == "wildcard_import":
                        symbols.append("*")
            if module_name:
                imports.append({"module": module_name, "symbols": symbols or [module_name.split(".")[-1]], "raw": text})

        elif ntype == "function_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                fn_name = _node_text(name_node, source_bytes)
                functions.append(fn_name)
                if not fn_name.startswith("_"):
                    exports.append(fn_name)
                start_line = node.start_point[0] + 1
                end_line = node.end_point[0] + 1
                chunk_src = _node_text(node, source_bytes)[:4000]
                chunks.append({
                    "file_path": rel_path,
                    "symbol_name": fn_name,
                    "chunk_type": "function",
                    "start_line": start_line,
                    "end_line": end_line,
                    "content": chunk_src,
                })

        elif ntype == "class_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source_bytes)
                classes.append(cls_name)
                if not cls_name.startswith("_"):
                    exports.append(cls_name)
                start_line = node.start_point[0] + 1
                end_line = node.end_point[0] + 1
                cls_text = _node_text(node, source_bytes)
                chunks.append({
                    "file_path": rel_path,
                    "symbol_name": cls_name,
                    "chunk_type": "class",
                    "start_line": start_line,
                    "end_line": end_line,
                    "content": cls_text[:4000],
                })
                if any(k in cls_text for k in ("SQLModel", "Base", "DeclarativeBase", "__tablename__", "Field(", "Column(", "Mapped[")):
                    fields: List[str] = []
                    for line in cls_text.splitlines()[1:25]:
                        line_s = line.strip()
                        m = re.match(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*:\s*([^=\n]+)", line_s)
                        if m and not m.group(1).startswith("_"):
                            fname, ftype = m.group(1), m.group(2).strip()
                            ftype_clean = re.sub(r"Optional\[([^\]]+)\]", r"\1", ftype).split("|")[0].strip()
                            pk = " · PK" if ("primary_key=True" in line_s or fname == "id") else ""
                            fk = " · FK" if ("foreign_key=" in line_s or "ForeignKey(" in line_s or fname.endswith("_id")) else ""
                            fields.append(f"{fname} · {ftype_clean}{pk}{fk}")
                        else:
                            m2 = re.match(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*Column\(([^,\)]+)", line_s)
                            if m2:
                                fname, ftype = m2.group(1), m2.group(2).strip()
                                pk = " · PK" if ("primary_key=True" in line_s or fname == "id") else ""
                                fk = " · FK" if ("ForeignKey" in line_s or fname.endswith("_id")) else ""
                                fields.append(f"{fname} · {ftype}{pk}{fk}")
                    if ("table=True" in cls_text or "__tablename__" in cls_text or "Column(" in cls_text) and fields:
                        db_models.append({"name": cls_name.lower() + ("s" if not cls_name.lower().endswith("s") else ""), "class_name": cls_name, "fields": fields[:6]})

        elif ntype == "decorated_definition":
            for child in node.children:
                if child.type == "decorator":
                    dec_text = _node_text(child, source_bytes)
                    m = re.search(r"@(?:app|router|api_router|bp|blueprint)\.(get|post|put|delete|patch|route|api_route|websocket_route)\(\s*['\"]([^'\"]*)['\"]", dec_text, re.IGNORECASE)
                    if m:
                        method = m.group(1).upper()
                        path_str = m.group(2)
                        routes.append({"method": method, "path": path_str})

        for child in node.children:
            walk(child)

    walk(root_node)

    # Also detect Starlette Route('/path', endpoint) patterns
    for m in re.finditer(r"\b(?:Route|WebSocketRoute|Mount)\(\s*['\"]([^'\"]+)['\"]", source_text):
        routes.append({"method": "ROUTE", "path": m.group(1)})

    lower_src = source_text.lower()
    if any(k in lower_src for k in ("sqlalchemy", "sqlmodel", "session.exec", "session.query", "create_engine", "asyncsession", "psycopg", "asyncpg")):
        db_usage.append("PostgreSQL")
    if "prisma" in lower_src:
        db_usage.append("Prisma")
    if "redis" in lower_src or "aioredis" in lower_src:
        db_usage.append("Redis")
    if any(k in lower_src for k in ("celery", "rq.queue", "from rq import", "dramatiq", "huey", "arq")):
        queue_usage.append("Task Queue")

    return {
        "imports": imports,
        "exports": list(dict.fromkeys(exports)),
        "functions": list(dict.fromkeys(functions)),
        "classes": list(dict.fromkeys(classes)),
        "chunks": chunks,
        "routes": routes,
        "db_models": db_models,
        "db_usage": list(dict.fromkeys(db_usage)),
        "queue_usage": list(dict.fromkeys(queue_usage)),
    }


def parse_ts_js_ast(root_node, source_bytes: bytes, source_text: str, rel_path: str) -> Dict[str, Any]:
    imports: List[Dict[str, Any]] = []
    exports: List[str] = []
    functions: List[str] = []
    classes: List[str] = []
    chunks: List[Dict[str, Any]] = []
    routes: List[Dict[str, str]] = []
    db_models: List[Dict[str, Any]] = []
    db_usage: List[str] = []
    queue_usage: List[str] = []

    def walk(node):
        ntype = node.type
        if ntype == "import_statement":
            text = _node_text(node, source_bytes).strip()
            source_node = node.child_by_field_name("source")
            mod = _node_text(source_node, source_bytes).strip("'\"") if source_node else ""
            if not mod:
                m = re.search(r"from\s+['\"]([^'\"]+)['\"]", text)
                if m:
                    mod = m.group(1)
            syms: List[str] = []
            for m_sym in re.findall(r"\{([^}]+)\}", text):
                for part in m_sym.split(","):
                    clean = part.strip().split(" as ")[0].strip()
                    if clean and clean != "type":
                        syms.append(clean.replace("type ", "").strip())
            if not syms and mod:
                def_m = re.search(r"import\s+([a-zA-Z0-9_$]+)\s+from", text)
                if def_m:
                    syms.append(def_m.group(1))
            if mod:
                imports.append({"module": mod, "symbols": syms or [mod.split("/")[-1]], "raw": text})

        elif ntype == "export_statement":
            text = _node_text(node, source_bytes)
            source_node = node.child_by_field_name("source")
            mod = _node_text(source_node, source_bytes).strip("'\"") if source_node else ""
            if not mod:
                m_from = re.search(r"from\s+['\"]([^'\"]+)['\"]", text)
                if m_from:
                    mod = m_from.group(1)
            if mod:
                syms = []
                for m_sym in re.findall(r"\{([^}]+)\}", text):
                    for part in m_sym.split(","):
                        clean = part.strip().split(" as ")[0].replace("type ", "").strip()
                        if clean:
                            syms.append(clean)
                imports.append({"module": mod, "symbols": syms or [mod.split("/")[-1]], "raw": text})
            for m in re.finditer(r"export\s+(?:default\s+)?(?:async\s+)?(?:function|const|let|var|class|interface|type)\s+([a-zA-Z0-9_$]+)", text):
                exports.append(m.group(1))

        elif ntype in ("function_declaration", "method_definition", "generator_function_declaration"):
            name_node = node.child_by_field_name("name")
            if name_node:
                fn_name = _node_text(name_node, source_bytes)
                if fn_name and fn_name not in ("constructor",):
                    functions.append(fn_name)
                    chunks.append({
                        "file_path": rel_path,
                        "symbol_name": fn_name,
                        "chunk_type": "function",
                        "start_line": node.start_point[0] + 1,
                        "end_line": node.end_point[0] + 1,
                        "content": _node_text(node, source_bytes)[:4000],
                    })

        elif ntype == "variable_declarator":
            name_node = node.child_by_field_name("name")
            val_node = node.child_by_field_name("value")
            if name_node and val_node and val_node.type in ("arrow_function", "function_expression", "call_expression"):
                fn_name = _node_text(name_node, source_bytes)
                if re.match(r"^[a-zA-Z_$][a-zA-Z0-9_$]*$", fn_name):
                    functions.append(fn_name)
                    if val_node.type in ("arrow_function", "function_expression"):
                        chunks.append({
                            "file_path": rel_path,
                            "symbol_name": fn_name,
                            "chunk_type": "function",
                            "start_line": node.start_point[0] + 1,
                            "end_line": node.end_point[0] + 1,
                            "content": _node_text(node, source_bytes)[:4000],
                        })

        elif ntype == "class_declaration":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source_bytes)
                classes.append(cls_name)
                chunks.append({
                    "file_path": rel_path,
                    "symbol_name": cls_name,
                    "chunk_type": "class",
                    "start_line": node.start_point[0] + 1,
                    "end_line": node.end_point[0] + 1,
                    "content": _node_text(node, source_bytes)[:4000],
                })

        for child in node.children:
            walk(child)

    walk(root_node)

    # Detect Express / Next / tRPC / API routes
    for m in re.finditer(r"\b(?:app|router)\.(get|post|put|delete|patch)\(\s*['\"`]([^'\"`]+)['\"`]", source_text):
        routes.append({"method": m.group(1).upper(), "path": m.group(2)})
    for m in re.finditer(r"export\s+async\s+function\s+(GET|POST|PUT|DELETE|PATCH)\b", source_text):
        routes.append({"method": m.group(1), "path": f"/{rel_path}"})
    if "/routes/" in rel_path or "/pages/" in rel_path or "/app/" in rel_path:
        if rel_path.endswith((".tsx", ".jsx", ".ts")) and Path(rel_path).stem in ("page", "route", "layout"):
            routes.append({"method": "ROUTE", "path": f"/{Path(rel_path).parent}"})

    # Detect Drizzle / Prisma schema tables in TS/JS
    for m in re.finditer(r"(?:pgTable|mysqlTable|sqliteTable)\(\s*['\"]([^'\"]+)['\"]", source_text):
        tname = m.group(1)
        db_models.append({"name": tname, "class_name": tname.title(), "fields": ["id · uuid · PK", "created_at · timestamp"]})

    lower_src = source_text.lower()
    if any(k in lower_src for k in ("@prisma/client", "prismaclient", "db.user.", "db.post.", "drizzle-orm", "pgtable", "kysely", "typeorm")):
        db_usage.append("PostgreSQL")
    if any(k in lower_src for k in ("ioredis", "@upstash/redis", "createclient({ url: process.env.redis")):
        db_usage.append("Redis")
    if any(k in lower_src for k in ("bullmq", "inngest", "qstash", "amqplib")):
        queue_usage.append("Task Queue")

    return {
        "imports": imports,
        "exports": list(dict.fromkeys(exports)),
        "functions": list(dict.fromkeys(functions)),
        "classes": list(dict.fromkeys(classes)),
        "chunks": chunks,
        "routes": routes,
        "db_models": db_models,
        "db_usage": list(dict.fromkeys(db_usage)),
        "queue_usage": list(dict.fromkeys(queue_usage)),
    }


def parse_prisma_schema(source_text: str) -> List[Dict[str, Any]]:
    models: List[Dict[str, Any]] = []
    for m in re.finditer(r"model\s+([A-Za-z0-9_]+)\s*\{([^}]+)\}", source_text):
        cls_name = m.group(1)
        body = m.group(2)
        fields: List[str] = []
        for line in body.splitlines():
            line_s = line.strip()
            if not line_s or line_s.startswith("//") or line_s.startswith("@@"):
                continue
            parts = line_s.split()
            if len(parts) >= 2:
                fname, ftype = parts[0], parts[1]
                pk = " · PK" if "@id" in line_s else ""
                fk = " · FK" if fname.endswith("Id") or "@relation" in line_s else ""
                fields.append(f"{fname} · {ftype}{pk}{fk}")
        if fields:
            models.append({
                "name": cls_name.lower() + ("s" if not cls_name.lower().endswith("s") else ""),
                "class_name": cls_name,
                "fields": fields[:6],
            })
    return models


def parse_file(file_path: Path, rel_path: str) -> Dict[str, Any]:
    ext = file_path.suffix.lower()
    try:
        raw_bytes = file_path.read_bytes()
    except Exception:
        return {}

    if b"\x00" in raw_bytes[:4096]:
        return {}

    text = raw_bytes.decode("utf-8", errors="replace")
    size = len(raw_bytes)

    if ext in CODE_EXTENSIONS:
        lang_name, ts_lang = CODE_EXTENSIONS[ext]
        parser = Parser(ts_lang)
        tree = parser.parse(raw_bytes)
        if ext == ".py":
            ast_info = parse_python_ast(tree.root_node, raw_bytes, text, rel_path)
        else:
            ast_info = parse_ts_js_ast(tree.root_node, raw_bytes, text, rel_path)
        return {
            "path": rel_path,
            "size": size,
            "language": lang_name,
            "content": text[:100_000],
            "functions_count": len(ast_info["functions"]) + len(ast_info["classes"]),
            **ast_info,
        }
    else:
        lang_name = OTHER_KNOWN_EXTENSIONS.get(ext, "Text")
        if file_path.name.lower().startswith("dockerfile"):
            lang_name = "Docker"
        prisma_models = parse_prisma_schema(text) if ext == ".prisma" else []
        db_usage = ["PostgreSQL"] if (ext == ".prisma" and "postgresql" in text.lower()) or (ext == ".sql") else []
        return {
            "path": rel_path,
            "size": size,
            "language": lang_name,
            "content": text[:100_000] if size < 250_000 else text[:50_000],
            "functions_count": len(prisma_models),
            "imports": [],
            "exports": [],
            "functions": [],
            "classes": [m["class_name"] for m in prisma_models],
            "chunks": [],
            "routes": [],
            "db_models": prisma_models,
            "db_usage": db_usage,
            "queue_usage": [],
        }
