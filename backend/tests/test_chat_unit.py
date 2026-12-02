"""Offline unit tests for chat citation parsing, guarding, retrieval diversity and flow trails.

Run from the project root:  python -m pytest api/tests/test_chat_unit.py -q
No database, Redis or Ollama needed.
"""
from types import SimpleNamespace as NS

from backend.chat import compute_flow_node_ids, numbered_excerpt, dependents_section, extract_citations_from_answer, select_diverse


def chunk(path, start, end, comp, ctype="function", sym="x"):
    return NS(file_path=path, start_line=start, end_line=end, component_id=comp, chunk_type=ctype, symbol_name=sym)


COMPONENTS = [
    NS(node_id="app", name="App Frontend", node_type="frontend", path="/app", member_files=[], evidence=[]),
    NS(node_id="components", name="Components Frontend", node_type="frontend", path="/components", member_files=[], evidence=[]),
    NS(node_id="app_api", name="App API", node_type="api", path="/app/api", member_files=[], evidence=[]),
    NS(node_id="lib", name="Lib Service", node_type="service", path="/lib", member_files=[], evidence=[]),
    NS(node_id="postgres_db", name="PostgreSQL", node_type="database", path=None, member_files=[], evidence=[]),
]
EDGES = [
    NS(source="app", target="components", evidence=[]),
    NS(source="components", target="lib", evidence=[]),
    NS(source="lib", target="postgres_db", evidence=[
        {"source_file": "lib/auth.ts", "source_line": 9, "target_file": "lib/db.ts", "target_line": 18, "symbol": "db"},
    ]),
    NS(source="app_api", target="postgres_db", evidence=[]),
]

WEBHOOK = chunk("app/api/webhooks/stripe/route.ts", 9, 71, "app_api", "route_handler", "POST")
LOGIN = chunk("app/(auth)/login/page.tsx", 14, 51, "app", "component", "LoginPage")
POSTS = chunk("app/api/posts/[postId]/route.ts", 1, 40, "app_api")
AUTH = chunk("lib/auth.ts", 13, 85, "lib", "config", "authOptions")
RETRIEVED = [(WEBHOOK, 0.7), (LOGIN, 0.7), (POSTS, 0.6), (AUTH, 0.6)]


def cites(text):
    return extract_citations_from_answer(text, RETRIEVED, EDGES, COMPONENTS)


def test_exact_range_is_kept_not_extended_to_chunk_end():
    c = cites("Verifies the signature [app/api/webhooks/stripe/route.ts:16-23].")
    assert c[0]["start_line"] == 16 and c[0]["end_line"] == 23


def test_single_line_citation():
    c = cites("Uses db [lib/auth.ts:15].")
    assert (c[0]["start_line"], c[0]["end_line"]) == (15, 15)


def test_nextjs_dynamic_and_group_segments_preserved():
    c = cites("See [app/api/posts/[postId]/route.ts:5] and [app/(auth)/login/page.tsx:20-30].")
    files = [x["file"] for x in c]
    assert "app/api/posts/[postId]/route.ts" in files
    assert "app/(auth)/login/page.tsx" in files


def test_citation_outside_context_is_dropped():
    c = cites("Real: [lib/auth.ts:20]. Invented: [lib/auth.ts:300] and [lib/secret.ts:4].")
    assert [(x["file"], x["start_line"]) for x in c] == [("lib/auth.ts", 20)]


def test_edge_evidence_lines_are_valid_citations():
    c = cites("db is defined at [lib/db.ts:18].")
    assert c[0]["file"] == "lib/db.ts" and c[0]["node_id"] == "lib"


def test_overlapping_range_is_clamped_to_shown_chunk():
    c = cites("[lib/auth.ts:80-95]")
    assert (c[0]["start_line"], c[0]["end_line"]) == (80, 85)


def test_unknown_file_never_maps_to_database_node():
    c = cites("[lib/auth.ts:20]")
    assert c[0]["node_id"] == "lib"


def test_flow_trail_only_uses_components_the_answer_mentions():
    answer = "Login page [app/(auth)/login/page.tsx:14-51] renders the form in the Components Frontend."
    cits = cites(answer)
    trail = compute_flow_node_ids("Explain the login flow", answer, cits, COMPONENTS, EDGES)
    assert trail == ["app", "components"]
    assert "postgres_db" not in trail


def test_flow_trail_follows_real_edges_to_database_when_answer_mentions_it():
    answer = (
        "Page [app/(auth)/login/page.tsx:14-51] -> Components Frontend -> authOptions [lib/auth.ts:13-85] "
        "which uses the Prisma db client [lib/db.ts:18] to query PostgreSQL."
    )
    trail = compute_flow_node_ids("Explain the login flow", answer, cites(answer), COMPONENTS, EDGES)
    assert trail == ["app", "components", "lib", "postgres_db"]


def test_non_flow_question_has_no_trail():
    answer = "[lib/auth.ts:20] App Frontend"
    assert compute_flow_node_ids("What depends on the database?", answer, cites(answer), COMPONENTS, EDGES) == []


def test_select_diverse_dedupes_limits_per_file_and_skips_contained():
    big = chunk("a.ts", 1, 100, "x")
    inner = chunk("a.ts", 10, 20, "x")
    dup = chunk("a.ts", 1, 100, "x")
    others = [chunk("a.ts", 200 + i * 10, 205 + i * 10, "x") for i in range(4)]
    b = chunk("b.ts", 1, 10, "y")
    ranked = [(big, 0.9), (inner, 0.89), (dup, 0.88)] + [(o, 0.8) for o in others] + [(b, 0.7)]
    out = [c for c, _ in select_diverse(ranked, 12)]
    ids = [id(c) for c in out]
    assert id(inner) not in ids and id(dup) not in ids
    assert sum(1 for c in out if c.file_path == "a.ts") == 3
    assert id(b) in ids


def test_dependents_section_lists_every_component_with_edge_into_database():
    sec = dependents_section("What depends on the database?", COMPONENTS, EDGES)
    assert "(lib)" in sec and "(app_api)" in sec and "2 components" in sec


def test_dependents_section_empty_for_other_questions():
    assert dependents_section("Explain the login flow", COMPONENTS, EDGES) == ""


def test_symbol_mentioned_without_citation_gets_grounded():
    c = cites("The flow uses `authOptions` from the login page [app/(auth)/login/page.tsx:20].")
    assert ("lib/auth.ts", 13, 85) in [(x["file"], x["start_line"], x["end_line"]) for x in c]


def test_numbered_excerpt_keeps_matching_lines_from_long_chunks():
    content = "\n".join([f"line {i}" for i in range(100)] + ["stripe.checkout.sessions.create({})"] + [f"tail {i}" for i in range(50)])
    out = numbered_excerpt(content, 12, {"checkout"}, 600)
    assert "112| stripe.checkout.sessions.create" in out
    assert out.startswith("12| line 0")
