"""Offline tests for Onboarding Mode (no database or LLM needed).

Run:  python -m pytest api/tests/test_onboarding_unit.py -q
"""
import backend.onboarding as ob

COMPS = [
    {"id": "dashboard", "name": "Dashboard API", "label": "API", "type": "api", "path": "/dashboard", "files": 3, "key_files": [{"path": "dashboard/api.py"}]},
    {"id": "orch", "name": "Orchestrator", "label": "SERVICE", "type": "service", "path": "/orchestrator", "files": 2, "key_files": [{"path": "orchestrator/graph.py"}]},
    {"id": "agents", "name": "Agents", "label": "SERVICE", "type": "service", "path": "/agents", "files": 9, "key_files": []},
    {"id": "utils", "name": "Utils", "label": "LIBRARY", "type": "library", "path": "/utils", "files": 2, "key_files": []},
    {"id": "eval", "name": "Eval", "label": "SERVICE", "type": "service", "path": "/eval", "files": 3, "key_files": []},
    {"id": "ext_llm", "name": "LLM API (Groq)", "label": "AI MODEL", "type": "service", "path": None, "inferred": True, "files": 1, "evidence": ["agents/coder.py"]},
]
EDGES = [
    {"source": "dashboard", "target": "orch", "symbols": ["run_pipeline"], "evidence": [
        {"source_file": "dashboard/api.py", "symbol": "run_pipeline", "target_file": "orchestrator/graph.py", "target_line": 30}]},
    {"source": "eval", "target": "orch", "symbols": ["run_pipeline"], "evidence": []},
    {"source": "orch", "target": "agents", "symbols": ["run_planner", "run_coder"], "evidence": [
        {"source_file": "orchestrator/graph.py", "symbol": "run_planner", "target_file": "agents/planner.py", "target_line": 3},
        {"source_file": "orchestrator/graph.py", "symbol": "run_coder", "target_file": "agents/coder.py", "target_line": 3}]},
    {"source": "orch", "target": "utils", "symbols": ["helper"], "evidence": [
        {"source_file": "orchestrator/graph.py", "symbol": "helper", "target_file": "utils/x.py", "target_line": 1}]},
    {"source": "agents", "target": "ext_llm", "symbols": ["groq"], "evidence": [{"source_file": "agents/coder.py", "symbol": "groq", "external": True}]},
]
FILES = {
    "README.md": "# Bug Surface\n\nAn agent that fixes bugs in a repository by planning, coding and testing in a sandbox.\n\n## Running it locally\n\n```bash\npip install -r requirements.txt\n# add your Groq API key to .env\npython -m scripts.demo\n```\n\n## Results\n",
    "orchestrator/graph.py": "def run_pipeline():\n    run_planner()\n    run_coder()\n    helper()\n",
    "dashboard/api.py": "from orchestrator.graph import run_pipeline\n",
    "agents/coder.py": "import groq\n# the planner and sandbox\n",
}


def test_tour_starts_at_entry_then_hub_and_ends_with_external():
    order = ob.tour_order(COMPS, EDGES)
    assert order[0] == "dashboard"
    assert order[1] == "orch"
    assert order[-1] == "ext_llm"
    assert order.index("utils") > order.index("eval")  # shared helpers come after core parts


def test_readme_setup_keeps_comment_lines_inside_code_blocks():
    steps = ob._readme_setup(FILES["README.md"])
    assert [s["command"] for s in steps] == ["pip install -r requirements.txt", "", "python -m scripts.demo"]
    assert "Groq API key" in steps[1]["why"]


def test_setup_falls_back_to_detected_files():
    steps = ob.setup_steps({"package.json": '{"scripts": {"dev": "vite"}}', ".env.example": "X=1"})
    cmds = [s["command"] for s in steps]
    assert cmds == ["cp .env.example .env", "npm install", "npm run dev"]


def test_read_first_has_readme_and_hub_file():
    picks = [p["path"] for p in ob.read_first(ob.tour_order(COMPS, EDGES), {c["id"]: c for c in COMPS}, EDGES, FILES)]
    assert picks[:2] == ["README.md", "orchestrator/graph.py"]


def test_llm_output_is_validated(monkeypatch):
    fake = {
        "overview": "Fixes bugs automatically.",
        "stops": [{"id": "dashboard", "title": "Where requests arrive", "explanation": "Starts a run.", "look_at": "not/a/real/file.py"}],
        "glossary": [{"term": "sandbox", "meaning": "Isolated place to run tests."}, {"term": "Quantum Router", "meaning": "Invented."}],
    }
    monkeypatch.setattr(ob, "_llm_json", lambda system, user: fake)
    out = ob.build_onboarding("bs", COMPS, EDGES, FILES)
    first = out["tour"][0]
    assert first["title"] == "Where requests arrive"
    assert first["files"][0] == "dashboard/api.py"  # invented file path is ignored
    assert [g["term"] for g in out["glossary"]] == ["sandbox"]  # invented term is dropped
    assert out["overview"] == "Fixes bugs automatically."


def test_fallback_without_llm():
    out = ob.build_onboarding("bs", COMPS, EDGES, FILES, use_llm=False)
    assert out["tour"] and all(t["explanation"] for t in out["tour"])
    assert out["overview"].startswith("An agent that fixes bugs")
