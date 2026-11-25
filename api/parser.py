import re
from pathlib import Path
from typing import Any, Dict, List, Tuple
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

PY_ORM_MODULES = {
    "sqlmodel",
    "sqlalchemy",
    "psycopg",
    "psycopg2",
    "asyncpg",
    "peewee",
    "tortoise",
    "prisma",
    "databases",
}

TS_ORM_MODULES = {
    "@prisma/client",
    "drizzle-orm",
    "typeorm",
    "sequelize",
    "kysely",
    "pg",
    "postgres",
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
    symbol_lines: Dict[str, int] = {}
    chunks: List[Dict[str, Any]] = []
    routes: List[Dict[str, str]] = []
    db_models: List[Dict[str, Any]] = []
    db_usage: List[str] = []
    queue_usage: List[str] = []

    def walk(node, in_type_checking=False):
        ntype = node.type
        line_no = node.start_point[0] + 1
        if ntype == "if_statement":
            cond = node.child_by_field_name("condition")
            if cond and "TYPE_CHECKING" in _node_text(cond, source_bytes):
                in_type_checking = True

        if ntype == "import_statement":
            text = _node_text(node, source_bytes).strip()
            for child in node.children:
                if child.type == "dotted_name":
                    mod = _node_text(child, source_bytes)
                    imports.append({"module": mod, "symbols": [mod.split(".")[-1]], "line": line_no, "raw": text, "type_only": in_type_checking})
                elif child.type == "aliased_import":
                    for sub in child.children:
                        if sub.type == "dotted_name":
                            mod = _node_text(sub, source_bytes)
                            imports.append({"module": mod, "symbols": [mod.split(".")[-1]], "line": line_no, "raw": text, "type_only": in_type_checking})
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
                imports.append({
                    "module": module_name,
                    "symbols": symbols or [module_name.split(".")[-1]],
                    "line": line_no,
                    "raw": text,
                    "type_only": in_type_checking,
                })

        elif ntype == "function_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                fn_name = _node_text(name_node, source_bytes)
                functions.append(fn_name)
                symbol_lines.setdefault(fn_name, line_no)
                if not fn_name.startswith("_"):
                    exports.append(fn_name)
                chunks.append({
                    "file_path": rel_path,
                    "symbol_name": fn_name,
                    "chunk_type": "function",
                    "start_line": line_no,
                    "end_line": node.end_point[0] + 1,
                    "content": _node_text(node, source_bytes)[:4000],
                })

        elif ntype == "class_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source_bytes)
                classes.append(cls_name)
                symbol_lines.setdefault(cls_name, line_no)
                if not cls_name.startswith("_"):
                    exports.append(cls_name)
                cls_text = _node_text(node, source_bytes)
                chunks.append({
                    "file_path": rel_path,
                    "symbol_name": cls_name,
                    "chunk_type": "class",
                    "start_line": line_no,
                    "end_line": node.end_point[0] + 1,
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
                        db_models.append({
                            "name": cls_name.lower() + ("s" if not cls_name.lower().endswith("s") else ""),
                            "class_name": cls_name,
                            "line": line_no,
                            "fields": fields[:6],
                        })

        elif ntype == "assignment":
            left = node.child_by_field_name("left")
            if left and left.type == "identifier":
                var_name = _node_text(left, source_bytes)
                symbol_lines.setdefault(var_name, line_no)

        elif ntype == "decorated_definition":
            for child in node.children:
                if child.type == "decorator":
                    dec_text = _node_text(child, source_bytes)
                    m = re.search(r"@(?:app|router|api_router|bp|blueprint)\.(get|post|put|delete|patch|route|api_route|websocket_route)\(\s*['\"]([^'\"]*)['\"]", dec_text, re.IGNORECASE)
                    if m:
                        routes.append({"method": m.group(1).upper(), "path": m.group(2)})

        for child in node.children:
            walk(child, in_type_checking)

    walk(root_node)

    for m in re.finditer(r"\b(?:Route|WebSocketRoute|Mount)\(\s*['\"]([^'\"]+)['\"]", source_text):
        routes.append({"method": "ROUTE", "path": m.group(1)})

    has_db_client_import = False
    db_import_details: List[Dict[str, Any]] = []
    for imp in imports:
        if imp.get("type_only"):
            continue
        mod_low = imp["module"].lower()
        syms = imp.get("symbols", [])
        syms_low = {s.lower() for s in syms}
        root_pkg = mod_low.lstrip(".").split(".")[0]
        if root_pkg in PY_ORM_MODULES or any(mod_low.endswith(sfx) for sfx in (".db", "core.db", "database")):
            has_db_client_import = True
            db_usage.append("PostgreSQL")
            db_import_details.append({"line": imp.get("line", 1), "symbol": syms[0] if syms else root_pkg, "module": imp["module"]})
        elif ("session" in syms_low or "engine" in syms_low or "sessiondep" in syms_low) and any(
            k in mod_low for k in ("db", "deps", "database", "sql")
        ):
            has_db_client_import = True
            db_usage.append("PostgreSQL")
            db_import_details.append({"line": imp.get("line", 1), "symbol": syms[0] if syms else "Session", "module": imp["module"]})
        if root_pkg in ("redis", "aioredis"):
            db_usage.append("Redis")
        if root_pkg in ("celery", "rq", "dramatiq", "huey", "arq"):
            queue_usage.append("Task Queue")

    return {
        "imports": imports,
        "exports": list(dict.fromkeys(exports)),
        "functions": list(dict.fromkeys(functions)),
        "classes": list(dict.fromkeys(classes)),
        "symbol_lines": symbol_lines,
        "chunks": chunks,
        "routes": routes,
        "db_models": db_models,
        "db_usage": list(dict.fromkeys(db_usage)),
        "has_db_client_import": has_db_client_import,
        "db_import_details": db_import_details,
        "queue_usage": list(dict.fromkeys(queue_usage)),
    }


def parse_ts_js_ast(root_node, source_bytes: bytes, source_text: str, rel_path: str) -> Dict[str, Any]:
    imports: List[Dict[str, Any]] = []
    exports: List[str] = []
    functions: List[str] = []
    classes: List[str] = []
    symbol_lines: Dict[str, int] = {}
    reexports: List[Dict[str, Any]] = []
    chunks: List[Dict[str, Any]] = []
    routes: List[Dict[str, str]] = []
    db_models: List[Dict[str, Any]] = []
    db_usage: List[str] = []
    queue_usage: List[str] = []

    is_dts = rel_path.endswith(".d.ts")

    def walk(node):
        ntype = node.type
        line_no = node.start_point[0] + 1
        if ntype == "import_statement":
            text = _node_text(node, source_bytes).strip()
            is_stmt_type_only = is_dts or bool(re.match(r"^import\s+type\b", text))
            source_node = node.child_by_field_name("source")
            mod = _node_text(source_node, source_bytes).strip("'\"") if source_node else ""
            if not mod:
                m = re.search(r"from\s+['\"]([^'\"]+)['\"]", text)
                if m:
                    mod = m.group(1)

            value_syms: List[str] = []
            type_syms: List[str] = []
            for m_sym in re.findall(r"\{([^}]+)\}", text):
                for part in m_sym.split(","):
                    raw_part = part.strip()
                    if not raw_part:
                        continue
                    is_sym_type = is_stmt_type_only or raw_part.startswith("type ")
                    clean = re.sub(r"^type\s+", "", raw_part).split(" as ")[0].strip()
                    if not clean:
                        continue
                    if is_sym_type:
                        type_syms.append(clean)
                    else:
                        value_syms.append(clean)

            if not value_syms and not type_syms and mod:
                def_m = re.search(r"import\s+(?:type\s+)?([a-zA-Z0-9_$]+)\s+from", text)
                if def_m:
                    if is_stmt_type_only:
                        type_syms.append(def_m.group(1))
                    else:
                        value_syms.append(def_m.group(1))

            if mod:
                all_syms = value_syms or type_syms or [mod.split("/")[-1]]
                imports.append({
                    "module": mod,
                    "symbols": all_syms,
                    "value_symbols": value_syms,
                    "line": line_no,
                    "type_only": is_stmt_type_only or (not value_syms and bool(type_syms)),
                    "raw": text,
                })

        elif ntype == "export_statement":
            text = _node_text(node, source_bytes)
            is_stmt_type_only = is_dts or bool(re.match(r"^export\s+type\b", text.strip()))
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
                reexports.append({"module": mod, "symbols": syms, "line": line_no})
                imports.append({
                    "module": mod,
                    "symbols": syms or [mod.split("/")[-1]],
                    "value_symbols": [] if is_stmt_type_only else syms,
                    "line": line_no,
                    "type_only": is_stmt_type_only,
                    "raw": text,
                })
            for m in re.finditer(r"export\s+(?:default\s+)?(?:async\s+)?(?:function|const|let|var|class|interface|type)\s+([a-zA-Z0-9_$]+)", text):
                sym = m.group(1)
                exports.append(sym)
                symbol_lines.setdefault(sym, line_no)
            for m_named in re.findall(r"export\s*\{([^}]+)\}", text):
                if not mod:
                    for part in m_named.split(","):
                        clean = part.strip().split(" as ")[-1].replace("type ", "").strip()
                        if clean:
                            exports.append(clean)
                            symbol_lines.setdefault(clean, line_no)

        elif ntype in ("function_declaration", "method_definition", "generator_function_declaration"):
            name_node = node.child_by_field_name("name")
            if name_node:
                fn_name = _node_text(name_node, source_bytes)
                if fn_name and fn_name not in ("constructor",):
                    functions.append(fn_name)
                    symbol_lines.setdefault(fn_name, line_no)
                    chunks.append({
                        "file_path": rel_path,
                        "symbol_name": fn_name,
                        "chunk_type": "function",
                        "start_line": line_no,
                        "end_line": node.end_point[0] + 1,
                        "content": _node_text(node, source_bytes)[:4000],
                    })

        elif ntype == "variable_declarator":
            name_node = node.child_by_field_name("name")
            val_node = node.child_by_field_name("value")
            if name_node:
                var_name = _node_text(name_node, source_bytes)
                if re.match(r"^[a-zA-Z_$][a-zA-Z0-9_$]*$", var_name):
                    symbol_lines.setdefault(var_name, line_no)
                    if val_node and val_node.type in ("arrow_function", "function_expression", "call_expression"):
                        functions.append(var_name)
                        if val_node.type in ("arrow_function", "function_expression"):
                            chunks.append({
                                "file_path": rel_path,
                                "symbol_name": var_name,
                                "chunk_type": "function",
                                "start_line": line_no,
                                "end_line": node.end_point[0] + 1,
                                "content": _node_text(node, source_bytes)[:4000],
                            })

        elif ntype in ("type_alias_declaration", "interface_declaration", "enum_declaration"):
            name_node = node.child_by_field_name("name")
            if name_node:
                t_name = _node_text(name_node, source_bytes)
                symbol_lines.setdefault(t_name, line_no)

        elif ntype == "class_declaration":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source_bytes)
                classes.append(cls_name)
                symbol_lines.setdefault(cls_name, line_no)
                chunks.append({
                    "file_path": rel_path,
                    "symbol_name": cls_name,
                    "chunk_type": "class",
                    "start_line": line_no,
                    "end_line": node.end_point[0] + 1,
                    "content": _node_text(node, source_bytes)[:4000],
                })

        for child in node.children:
            walk(child)

    walk(root_node)

    for m in re.finditer(r"\b(?:app|router)\.(get|post|put|delete|patch)\(\s*['\"`]([^'\"`]+)['\"`]", source_text):
        routes.append({"method": m.group(1).upper(), "path": m.group(2)})
    for m in re.finditer(r"export\s+async\s+function\s+(GET|POST|PUT|DELETE|PATCH)\b", source_text):
        routes.append({"method": m.group(1), "path": f"/{rel_path}"})
    if "/routes/" in rel_path or "/pages/" in rel_path or "/app/" in rel_path:
        if rel_path.endswith((".tsx", ".jsx", ".ts")) and Path(rel_path).stem in ("page", "route", "layout"):
            routes.append({"method": "ROUTE", "path": f"/{Path(rel_path).parent}"})

    for m in re.finditer(r"(?:pgTable|mysqlTable|sqliteTable)\(\s*['\"]([^'\"]+)['\"]", source_text):
        tname = m.group(1)
        line_no = source_text[: m.start()].count("\n") + 1
        symbol_lines.setdefault(tname, line_no)
        symbol_lines.setdefault(tname.title(), line_no)
        db_models.append({"name": tname, "class_name": tname.title(), "line": line_no, "fields": ["id · uuid · PK", "created_at · timestamp"]})

    has_db_client_import = False
    db_import_details: List[Dict[str, Any]] = []
    for imp in imports:
        if imp.get("type_only"):
            continue
        mod_low = imp["module"].lower()
        val_syms = imp.get("value_symbols", imp.get("symbols", []))
        val_syms_low = {s.lower() for s in val_syms}
        if mod_low == "@prisma/client":
            if "prismaclient" in val_syms_low or "prisma" in val_syms_low:
                has_db_client_import = True
                db_usage.append("PostgreSQL")
                db_import_details.append({"line": imp.get("line", 1), "symbol": "PrismaClient", "module": imp["module"]})
        elif any(mod_low == orm or mod_low.startswith(orm + "/") for orm in TS_ORM_MODULES):
            has_db_client_import = True
            db_usage.append("PostgreSQL")
            db_import_details.append({"line": imp.get("line", 1), "symbol": val_syms[0] if val_syms else "db", "module": imp["module"]})
        elif any(
            mod_low.endswith(sfx) or f"{sfx}/" in mod_low
            for sfx in ("/db", "/prisma", "/database", "lib/db", "server/db")
        ) and ("db" in val_syms_low or "prisma" in val_syms_low or "pool" in val_syms_low or "client" in val_syms_low):
            has_db_client_import = True
            db_usage.append("PostgreSQL")
            sym = next((s for s in val_syms if s.lower() in ("db", "prisma", "pool", "client")), val_syms[0] if val_syms else "db")
            db_import_details.append({"line": imp.get("line", 1), "symbol": sym, "module": imp["module"]})
        if mod_low in ("ioredis", "redis", "@upstash/redis"):
            db_usage.append("Redis")
        if mod_low in ("bullmq", "inngest", "@upstash/qstash", "amqplib"):
            queue_usage.append("Task Queue")

    return {
        "imports": imports,
        "exports": list(dict.fromkeys(exports)),
        "functions": list(dict.fromkeys(functions)),
        "classes": list(dict.fromkeys(classes)),
        "symbol_lines": symbol_lines,
        "reexports": reexports,
        "chunks": chunks,
        "routes": routes,
        "db_models": db_models,
        "db_usage": list(dict.fromkeys(db_usage)),
        "has_db_client_import": has_db_client_import,
        "db_import_details": db_import_details,
        "queue_usage": list(dict.fromkeys(queue_usage)),
    }


def parse_prisma_schema(source_text: str) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    models: List[Dict[str, Any]] = []
    symbol_lines: Dict[str, int] = {}
    for m in re.finditer(r"model\s+([A-Za-z0-9_]+)\s*\{([^}]+)\}", source_text):
        cls_name = m.group(1)
        body = m.group(2)
        line_no = source_text[: m.start()].count("\n") + 1
        symbol_lines[cls_name] = line_no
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
                "line": line_no,
                "fields": fields[:6],
            })
    return models, symbol_lines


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
        prisma_models, prisma_sym_lines = parse_prisma_schema(text) if ext == ".prisma" else ([], {})
        is_db_schema = bool(prisma_models) or ext == ".sql"
        db_import_details = (
            [{"line": m["line"], "symbol": m["class_name"], "module": rel_path} for m in prisma_models]
            if prisma_models
            else []
        )
        return {
            "path": rel_path,
            "size": size,
            "language": lang_name,
            "content": text[:100_000] if size < 250_000 else text[:50_000],
            "functions_count": len(prisma_models),
            "imports": [],
            "exports": [m["class_name"] for m in prisma_models],
            "functions": [],
            "classes": [m["class_name"] for m in prisma_models],
            "symbol_lines": prisma_sym_lines,
            "reexports": [],
            "chunks": [],
            "routes": [],
            "db_models": prisma_models,
            "db_usage": ["PostgreSQL"] if is_db_schema else [],
            "has_db_client_import": is_db_schema,
            "db_import_details": db_import_details,
            "queue_usage": [],
        }
