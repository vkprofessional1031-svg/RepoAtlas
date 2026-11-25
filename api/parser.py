import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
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
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".md": "Markdown",
    ".html": "HTML",
    ".css": "CSS",
    ".sh": "Shell",
    ".dockerfile": "Docker",
}


def should_skip_path(rel_parts: tuple[str, ...], filename: str) -> bool:
    for part in rel_parts:
        if part in SKIP_DIRS or (part.startswith(".") and part not in {".env.example", ".github"}):
            if part in SKIP_DIRS or part == ".git":
                return True
    if filename.lower() in SKIP_FILES or filename.endswith(".min.js") or filename.endswith(".map"):
        return True
    return False


def _node_text(node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def parse_python_ast(root_node, source_bytes: bytes, source_text: str) -> Dict[str, Any]:
    imports: List[Dict[str, Any]] = []
    exports: List[str] = []
    functions: List[str] = []
    classes: List[str] = []
    routes: List[Dict[str, str]] = []
    db_models: List[Dict[str, Any]] = []
    db_usage: List[str] = []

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

        elif ntype == "class_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source_bytes)
                classes.append(cls_name)
                if not cls_name.startswith("_"):
                    exports.append(cls_name)
                # Check if SQLModel or SQLAlchemy model
                cls_text = _node_text(node, source_bytes)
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
                    m = re.search(r"@(?:app|router|api_router|bp|blueprint)\.(get|post|put|delete|patch|route|api_route)\(\s*['\"]([^'\"]*)['\"]", dec_text, re.IGNORECASE)
                    if m:
                        method = m.group(1).upper()
                        path_str = m.group(2)
                        routes.append({"method": method, "path": path_str})

        for child in node.children:
            walk(child)

    walk(root_node)

    # Detect DB usage keywords
    lower_src = source_text.lower()
    if any(k in lower_src for k in ("sqlalchemy", "sqlmodel", "session.exec", "session.query", "select(", "create_engine", "asyncsession")):
        db_usage.append("SQLAlchemy/SQLModel")
    if "prisma" in lower_src:
        db_usage.append("Prisma")
    if re.search(r"\b(select|insert\s+into|update|delete\s+from|create\s+table)\b", lower_src):
        db_usage.append("SQL")
    if "redis" in lower_src:
        db_usage.append("Redis")

    return {
        "imports": imports,
        "exports": list(dict.fromkeys(exports)),
        "functions": list(dict.fromkeys(functions)),
        "classes": list(dict.fromkeys(classes)),
        "routes": routes,
        "db_models": db_models,
        "db_usage": list(dict.fromkeys(db_usage)),
    }


def parse_ts_js_ast(root_node, source_bytes: bytes, source_text: str, rel_path: str) -> Dict[str, Any]:
    imports: List[Dict[str, Any]] = []
    exports: List[str] = []
    functions: List[str] = []
    classes: List[str] = []
    routes: List[Dict[str, str]] = []
    db_models: List[Dict[str, Any]] = []
    db_usage: List[str] = []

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

        elif ntype in ("function_declaration", "method_definition", "generator_function_declaration"):
            name_node = node.child_by_field_name("name")
            if name_node:
                fn_name = _node_text(name_node, source_bytes)
                if fn_name and fn_name not in ("constructor",):
                    functions.append(fn_name)

        elif ntype == "variable_declarator":
            name_node = node.child_by_field_name("name")
            val_node = node.child_by_field_name("value")
            if name_node and val_node and val_node.type in ("arrow_function", "function_expression", "call_expression"):
                fn_name = _node_text(name_node, source_bytes)
                if re.match(r"^[a-zA-Z_$][a-zA-Z0-9_$]*$", fn_name):
                    functions.append(fn_name)

        elif ntype == "class_declaration":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source_bytes)
                classes.append(cls_name)

        elif ntype == "export_statement":
            text = _node_text(node, source_bytes)
            for m in re.finditer(r"export\s+(?:default\s+)?(?:async\s+)?(?:function|const|let|var|class|interface|type)\s+([a-zA-Z0-9_$]+)", text):
                exports.append(m.group(1))

        for child in node.children:
            walk(child)

    walk(root_node)

    # Detect Express / Next / API client routes
    for m in re.finditer(r"\b(?:app|router)\.(get|post|put|delete|patch)\(\s*['\"`]([^'\"`]+)['\"`]", source_text):
        routes.append({"method": m.group(1).upper(), "path": m.group(2)})
    for m in re.finditer(r"url\s*:\s*['\"`](/api/[^'\"`]+)['\"`]", source_text):
        routes.append({"method": "API", "path": m.group(1)})
    if "/routes/" in rel_path or "/pages/" in rel_path or "/app/" in rel_path:
        if rel_path.endswith((".tsx", ".jsx")):
            route_name = Path(rel_path).stem
            if route_name not in ("main", "App", "vite-env", "utils"):
                routes.append({"method": "PAGE", "path": f"/{route_name}"})

    lower_src = source_text.lower()
    if "prisma" in lower_src:
        db_usage.append("Prisma")
    if "drizzle" in lower_src or "typeorm" in lower_src or "sequelize" in lower_src:
        db_usage.append("ORM")
    if "redis" in lower_src or "ioredis" in lower_src:
        db_usage.append("Redis")

    return {
        "imports": imports,
        "exports": list(dict.fromkeys(exports)),
        "functions": list(dict.fromkeys(functions)),
        "classes": list(dict.fromkeys(classes)),
        "routes": routes,
        "db_models": db_models,
        "db_usage": list(dict.fromkeys(db_usage)),
    }


def parse_file(file_path: Path, rel_path: str) -> Dict[str, Any]:
    ext = file_path.suffix.lower()
    try:
        raw_bytes = file_path.read_bytes()
    except Exception:
        return {}

    # Skip binary files
    if b"\x00" in raw_bytes[:4096]:
        return {}

    text = raw_bytes.decode("utf-8", errors="replace")
    size = len(raw_bytes)

    if ext in CODE_EXTENSIONS:
        lang_name, ts_lang = CODE_EXTENSIONS[ext]
        parser = Parser(ts_lang)
        tree = parser.parse(raw_bytes)
        if ext == ".py":
            ast_info = parse_python_ast(tree.root_node, raw_bytes, text)
        else:
            ast_info = parse_ts_js_ast(tree.root_node, raw_bytes, text, rel_path)
        return {
            "path": rel_path,
            "size": size,
            "language": lang_name,
            "content": text[:100_000],  # cap stored content per file at 100KB
            "functions_count": len(ast_info["functions"]) + len(ast_info["classes"]),
            **ast_info,
        }
    else:
        lang_name = OTHER_KNOWN_EXTENSIONS.get(ext, "Text")
        if file_path.name.lower().startswith("dockerfile"):
            lang_name = "Docker"
        return {
            "path": rel_path,
            "size": size,
            "language": lang_name,
            "content": text[:100_000] if size < 250_000 else text[:50_000],
            "functions_count": 0,
            "imports": [],
            "exports": [],
            "functions": [],
            "classes": [],
            "routes": [],
            "db_models": [],
            "db_usage": [],
        }
