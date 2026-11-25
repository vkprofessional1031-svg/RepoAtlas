import re
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple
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


def _add_chunk(
    chunks: List[Dict[str, Any]],
    seen_spans: Set[Tuple[int, int]],
    rel_path: str,
    symbol_name: str,
    chunk_type: str,
    start_line: int,
    end_line: int,
    text: str,
    min_lines: int = 3,
    max_lines: int = 120,
) -> None:
    """
    Adds a code chunk if it has at least `min_lines` (default 3).
    If a chunk exceeds `max_lines` (default 120), splits it into sub-chunks of at most 120 lines.
    """
    total_lines = end_line - start_line + 1
    if total_lines < min_lines:
        return
    span_key = (start_line, end_line)
    if span_key in seen_spans:
        return
    seen_spans.add(span_key)

    lines = text.splitlines()
    if len(lines) <= max_lines:
        chunks.append({
            "file_path": rel_path,
            "symbol_name": symbol_name,
            "chunk_type": chunk_type,
            "start_line": start_line,
            "end_line": end_line,
            "content": text[:6000],
        })
    else:
        part_idx = 1
        for offset in range(0, len(lines), max_lines):
            slice_lines = lines[offset : offset + max_lines]
            if len(slice_lines) < min_lines and part_idx > 1:
                break
            sub_start = start_line + offset
            sub_end = min(end_line, sub_start + len(slice_lines) - 1)
            sub_name = symbol_name if part_idx == 1 else f"{symbol_name} (part {part_idx})"
            chunks.append({
                "file_path": rel_path,
                "symbol_name": sub_name,
                "chunk_type": chunk_type,
                "start_line": sub_start,
                "end_line": sub_end,
                "content": "\n".join(slice_lines)[:6000],
            })
            part_idx += 1


def _build_file_summary_chunk(
    rel_path: str,
    source_text: str,
    imports: List[Dict[str, Any]],
    exports: List[str],
    functions: List[str],
    classes: List[str],
    routes: List[Dict[str, str]],
) -> Dict[str, Any]:
    total_lines = max(1, len(source_text.splitlines()))
    imp_list = [f"{imp.get('module')} ({', '.join(imp.get('symbols', [])[:4])})" for imp in imports[:12]]
    exp_list = list(dict.fromkeys([*exports, *functions, *classes]))[:15]
    route_list = [f"{r['method']} {r['path']}" for r in routes[:8]]

    summary_lines = [
        f"File: {rel_path}",
        f"Imports: {', '.join(imp_list) if imp_list else 'none'}",
        f"Exports & Symbols: {', '.join(exp_list) if exp_list else 'none'}",
    ]
    if route_list:
        summary_lines.append(f"Routes: {', '.join(route_list)}")
    # Include top non-empty lines of the file for semantic context
    preview_lines = [line for line in source_text.splitlines()[:25] if line.strip()][:12]
    if preview_lines:
        summary_lines.append("Preview:\n" + "\n".join(preview_lines))

    return {
        "file_path": rel_path,
        "symbol_name": f"{Path(rel_path).name} (file summary)",
        "chunk_type": "file_summary",
        "start_line": 1,
        "end_line": min(total_lines, 25),
        "content": "\n".join(summary_lines),
    }


def parse_python_ast(root_node, source_bytes: bytes, source_text: str, rel_path: str) -> Dict[str, Any]:
    imports: List[Dict[str, Any]] = []
    exports: List[str] = []
    functions: List[str] = []
    classes: List[str] = []
    symbol_lines: Dict[str, int] = {}
    chunks: List[Dict[str, Any]] = []
    seen_spans: Set[Tuple[int, int]] = set()
    routes: List[Dict[str, str]] = []
    db_models: List[Dict[str, Any]] = []
    db_usage: List[str] = []
    queue_usage: List[str] = []

    def walk(node, in_type_checking=False, is_top_level=False):
        ntype = node.type
        line_no = node.start_point[0] + 1
        end_line_no = node.end_point[0] + 1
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
                _add_chunk(chunks, seen_spans, rel_path, fn_name, "function", line_no, end_line_no, _node_text(node, source_bytes))

        elif ntype == "class_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source_bytes)
                classes.append(cls_name)
                symbol_lines.setdefault(cls_name, line_no)
                if not cls_name.startswith("_"):
                    exports.append(cls_name)
                cls_text = _node_text(node, source_bytes)
                is_orm_model = any(k in cls_text for k in ("SQLModel", "Base", "DeclarativeBase", "__tablename__", "Field(", "Column(", "Mapped["))
                _add_chunk(chunks, seen_spans, rel_path, cls_name, "model" if is_orm_model else "class", line_no, end_line_no, cls_text)
                if is_orm_model:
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
                if is_top_level and not var_name.startswith("_"):
                    exports.append(var_name)
                    _add_chunk(chunks, seen_spans, rel_path, var_name, "config", line_no, end_line_no, _node_text(node, source_bytes))

        elif ntype == "decorated_definition":
            route_found = False
            for child in node.children:
                if child.type == "decorator":
                    dec_text = _node_text(child, source_bytes)
                    m = re.search(r"@(?:app|router|api_router|bp|blueprint)\.(get|post|put|delete|patch|route|api_route|websocket_route)\(\s*['\"]([^'\"]*)['\"]", dec_text, re.IGNORECASE)
                    if m:
                        routes.append({"method": m.group(1).upper(), "path": m.group(2)})
                        route_found = True
                elif child.type == "function_definition" and route_found:
                    name_node = child.child_by_field_name("name")
                    fn_name = _node_text(name_node, source_bytes) if name_node else "route_handler"
                    _add_chunk(chunks, seen_spans, rel_path, fn_name, "route_handler", line_no, end_line_no, _node_text(node, source_bytes))

        for child in node.children:
            walk(child, in_type_checking, is_top_level=(node == root_node or ntype == "expression_statement"))

    walk(root_node, is_top_level=True)

    for m in re.finditer(r"\b(?:Route|WebSocketRoute|Mount)\(\s*['\"]([^'\"]+)['\"]", source_text):
        routes.append({"method": "ROUTE", "path": m.group(1)})

    # Always add a file-level summary chunk
    if len(source_text.splitlines()) >= 3:
        chunks.append(_build_file_summary_chunk(rel_path, source_text, imports, exports, functions, classes, routes))

    has_db_client_import = False
    db_import_details: List[Dict[str, Any]] = []
    for imp in imports:
        if imp.get("type_only"):
            continue
        mod_low = imp["module"].lower()
        syms = imp.get("symbols", [])
        syms_low = {s.lower() for s in syms}
        root_pkg = mod_low.lstrip(".").split(".")[0]
        is_ext = root_pkg in PY_ORM_MODULES and not mod_low.startswith(".")
        if root_pkg in PY_ORM_MODULES or any(mod_low.endswith(sfx) for sfx in (".db", "core.db", "database")):
            has_db_client_import = True
            db_usage.append("PostgreSQL")
            db_import_details.append({"line": imp.get("line", 1), "symbol": syms[0] if syms else root_pkg, "module": imp["module"], "external": is_ext})
        elif ("session" in syms_low or "engine" in syms_low or "sessiondep" in syms_low) and any(
            k in mod_low for k in ("db", "deps", "database", "sql")
        ):
            has_db_client_import = True
            db_usage.append("PostgreSQL")
            db_import_details.append({"line": imp.get("line", 1), "symbol": syms[0] if syms else "Session", "module": imp["module"], "external": False})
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
    seen_spans: Set[Tuple[int, int]] = set()
    routes: List[Dict[str, str]] = []
    db_models: List[Dict[str, Any]] = []
    db_usage: List[str] = []
    queue_usage: List[str] = []

    is_dts = rel_path.endswith(".d.ts")

    def walk(node, is_top_level=False):
        ntype = node.type
        line_no = node.start_point[0] + 1
        end_line_no = node.end_point[0] + 1
        is_top = is_top_level or ntype in ("program", "export_statement")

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
                    ctype = "route_handler" if fn_name in ("GET", "POST", "PUT", "DELETE", "PATCH") else ("component" if fn_name[0].isupper() and rel_path.endswith((".tsx", ".jsx")) else "function")
                    _add_chunk(chunks, seen_spans, rel_path, fn_name, ctype, line_no, end_line_no, _node_text(node, source_bytes))

        elif ntype == "variable_declarator":
            name_node = node.child_by_field_name("name")
            val_node = node.child_by_field_name("value")
            if name_node:
                var_name = _node_text(name_node, source_bytes)
                if re.match(r"^[a-zA-Z_$][a-zA-Z0-9_$]*$", var_name):
                    symbol_lines.setdefault(var_name, line_no)
                    full_decl_text = _node_text(node, source_bytes)
                    if val_node and val_node.type in ("arrow_function", "function_expression", "call_expression"):
                        functions.append(var_name)
                        if val_node.type in ("arrow_function", "function_expression") or is_top:
                            ctype = "component" if var_name[0].isupper() and rel_path.endswith((".tsx", ".jsx")) else ("config" if val_node.type == "call_expression" else "function")
                            _add_chunk(chunks, seen_spans, rel_path, var_name, ctype, line_no, end_line_no, full_decl_text)
                    elif is_top and val_node:
                        # Top-level const/let objects, arrays, exported configs (e.g. authOptions, siteConfig, proPlan, dashboardConfig)
                        _add_chunk(chunks, seen_spans, rel_path, var_name, "config", line_no, end_line_no, full_decl_text)

        elif ntype in ("type_alias_declaration", "interface_declaration", "enum_declaration"):
            name_node = node.child_by_field_name("name")
            if name_node:
                t_name = _node_text(name_node, source_bytes)
                symbol_lines.setdefault(t_name, line_no)
                _add_chunk(chunks, seen_spans, rel_path, t_name, "type", line_no, end_line_no, _node_text(node, source_bytes))

        elif ntype == "class_declaration":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source_bytes)
                classes.append(cls_name)
                symbol_lines.setdefault(cls_name, line_no)
                _add_chunk(chunks, seen_spans, rel_path, cls_name, "class", line_no, end_line_no, _node_text(node, source_bytes))

        child_is_top = ntype == "program" or (is_top_level and ntype in ("export_statement", "lexical_declaration", "variable_declaration"))
        for child in node.children:
            walk(child, is_top_level=child_is_top)

    walk(root_node, is_top_level=True)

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

    # Always add a file-level summary chunk
    if len(source_text.splitlines()) >= 3:
        chunks.append(_build_file_summary_chunk(rel_path, source_text, imports, exports, functions, classes, routes))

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
                db_import_details.append({"line": imp.get("line", 1), "symbol": "PrismaClient", "module": imp["module"], "external": True})
        elif any(mod_low == orm or mod_low.startswith(orm + "/") for orm in TS_ORM_MODULES):
            has_db_client_import = True
            db_usage.append("PostgreSQL")
            db_import_details.append({"line": imp.get("line", 1), "symbol": val_syms[0] if val_syms else "db", "module": imp["module"], "external": True})
        elif any(
            mod_low.endswith(sfx) or f"{sfx}/" in mod_low
            for sfx in ("/db", "/prisma", "/database", "lib/db", "server/db")
        ) and ("db" in val_syms_low or "prisma" in val_syms_low or "pool" in val_syms_low or "client" in val_syms_low):
            has_db_client_import = True
            db_usage.append("PostgreSQL")
            sym = next((s for s in val_syms if s.lower() in ("db", "prisma", "pool", "client")), val_syms[0] if val_syms else "db")
            db_import_details.append({"line": imp.get("line", 1), "symbol": sym, "module": imp["module"], "external": False})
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


def parse_prisma_schema(source_text: str, rel_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, int], List[Dict[str, Any]]]:
    models: List[Dict[str, Any]] = []
    symbol_lines: Dict[str, int] = {}
    chunks: List[Dict[str, Any]] = []
    seen_spans: Set[Tuple[int, int]] = set()

    for m in re.finditer(r"model\s+([A-Za-z0-9_]+)\s*\{([^}]+)\}", source_text):
        cls_name = m.group(1)
        body = m.group(2)
        start_line = source_text[: m.start()].count("\n") + 1
        end_line = source_text[: m.end()].count("\n") + 1
        symbol_lines[cls_name] = start_line
        _add_chunk(chunks, seen_spans, rel_path, cls_name, "prisma_model", start_line, end_line, m.group(0))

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
                "line": start_line,
                "fields": fields[:6],
            })

    if len(source_text.splitlines()) >= 3:
        chunks.append(
            _build_file_summary_chunk(
                rel_path,
                source_text,
                [],
                [m["class_name"] for m in models],
                [],
                [m["class_name"] for m in models],
                [],
            )
        )
    return models, symbol_lines, chunks


def parse_sql_chunks(source_text: str, rel_path: str) -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    seen_spans: Set[Tuple[int, int]] = set()
    for m in re.finditer(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_.\"']+)\s*\(([\s\S]*?)\);", source_text, re.IGNORECASE):
        tname = m.group(1).strip("\"'")
        start_line = source_text[: m.start()].count("\n") + 1
        end_line = source_text[: m.end()].count("\n") + 1
        _add_chunk(chunks, seen_spans, rel_path, tname, "sql_model", start_line, end_line, m.group(0))
    if len(source_text.splitlines()) >= 3:
        chunks.append(_build_file_summary_chunk(rel_path, source_text, [], [], [], [], []))
    return chunks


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
        prisma_models, prisma_sym_lines, prisma_chunks = parse_prisma_schema(text, rel_path) if ext == ".prisma" else ([], {}, [])
        sql_chunks = parse_sql_chunks(text, rel_path) if ext == ".sql" else []
        is_db_schema = bool(prisma_models) or ext == ".sql"
        db_import_details = (
            [{"line": m["line"], "symbol": m["class_name"], "module": rel_path, "external": False} for m in prisma_models]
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
            "chunks": prisma_chunks or sql_chunks,
            "routes": [],
            "db_models": prisma_models,
            "db_usage": ["PostgreSQL"] if is_db_schema else [],
            "has_db_client_import": is_db_schema,
            "db_import_details": db_import_details,
            "queue_usage": [],
        }
