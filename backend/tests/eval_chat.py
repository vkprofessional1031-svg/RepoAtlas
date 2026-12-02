"""Live regression eval for Ask Atlas on shadcn-ui/taxonomy.

Needs the full stack running (docker compose, uvicorn, rq worker, Ollama).
Run from the project root:

    api/.venv/bin/python -m backend.tests.eval_chat               # indexes taxonomy, then tests
    api/.venv/bin/python -m backend.tests.eval_chat --repo-id ID  # reuse an indexed repo

Prints PASS/FAIL per check and exits non-zero if anything fails.
"""
import argparse
import json
import sys
import time

import httpx

API = "http://localhost:8000"
REPO_URL = "https://github.com/shadcn-ui/taxonomy"

CASES = [
    {
        "question": "Explain the login flow",
        "must_cite": ["lib/auth.ts"],
        "must_mention": ["authOptions"],
        # Fact: login reaches the database (any wording of it).
        "must_mention_any": [["db", "database", "Prisma", "PostgreSQL"]],
        "must_list_nodes": [],
        "flow": True,
    },
    {
        "question": "What depends on the database?",
        "must_cite": [],
        "must_mention": [],
        "must_list_nodes": ["app", "app_api", "lib", "prisma"],
        "flow": False,
    },
    {
        "question": "Where are Stripe subscriptions handled?",
        "must_cite": [
            "app/api/users/stripe/route.ts",
            "app/api/webhooks/stripe/route.ts",
            "lib/subscription.ts",
        ],
        # Fact: the route creates a Stripe Checkout session (any wording of it).
        "must_mention_any": [["checkout.sessions.create", "checkout session", "Checkout session"]],
        "must_mention": [],
        "must_list_nodes": [],
        "flow": False,
    },
]


def index_repo(client: httpx.Client) -> str:
    r = client.post(f"{API}/repos", json={"url": REPO_URL})
    r.raise_for_status()
    repo_id = r.json()["repo_id"]
    print(f"Indexing {REPO_URL} (repo_id={repo_id})…")
    s: dict = {}
    last_msg = None
    for _ in range(300):
        s = client.get(f"{API}/repos/{repo_id}/status").json()
        msg = f"  {s.get('stage')} {s.get('progress')}% · {s.get('message')}"
        if msg != last_msg:
            print(msg)
            last_msg = msg
        if s["stage"] == "done":
            return repo_id
        if s["stage"] == "error":
            raise SystemExit(f"Indexing failed: {s}")
        time.sleep(2)
    raise SystemExit(
        f"Indexing timed out after 10 minutes. Last status: {s}\n"
        "Check that the RQ worker terminal is running and shows the job being processed."
    )


def ask(client: httpx.Client, repo_id: str, question: str) -> dict:
    done: dict = {}
    with client.stream("POST", f"{API}/repos/{repo_id}/chat", json={"message": question, "history": []}, timeout=300) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            evt = json.loads(line[6:])
            if evt.get("type") == "done":
                done = evt
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-id")
    args = ap.parse_args()
    failures = 0
    file_cache: dict = {}

    def check(ok: bool, label: str) -> None:
        nonlocal failures
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            failures += 1

    with httpx.Client(timeout=60) as client:
        repo_id = args.repo_id or index_repo(client)
        print(f"repo_id={repo_id}")
        graph = client.get(f"{API}/repos/{repo_id}/graph").json()
        names = {n["id"]: n.get("name", n["id"]) for n in graph.get("nodes", [])}

        def file_lines(path: str):
            if path not in file_cache:
                r = client.get(f"{API}/repos/{repo_id}/file", params={"path": path})
                file_cache[path] = r.json()["content"].splitlines() if r.status_code == 200 else None
            return file_cache[path]

        for case in CASES:
            print(f"\nQ: {case['question']}")
            res = ask(client, repo_id, case["question"])
            text = res.get("text", "")
            cits = res.get("citations", [])
            cited_files = {c["file"] for c in cits}
            node_ids = [c.get("node_id") for c in cits]

            for f in case["must_cite"]:
                check(f in cited_files, f"cites {f}")
            for word in case["must_mention"]:
                check(word in text, f"mentions `{word}`")
            for options in case.get("must_mention_any", []):
                check(any(o.lower() in text.lower() for o in options), f"mentions one of {options}")
            for nid in case["must_list_nodes"]:
                listed = (
                    nid in node_ids
                    or f"`{nid}`" in text
                    or f"({nid})" in text
                    or (nid in names and names[nid].lower() in text.lower())
                )
                check(listed, f"lists component {nid} ({names.get(nid, '?')})")

            for c in cits:
                lines = file_lines(c["file"])
                ok = lines is not None and 1 <= c["start_line"] <= c["end_line"] <= len(lines)
                check(ok, f"citation {c['file']}:{c['start_line']}-{c['end_line']} points to real lines")

            trail = res.get("node_ids") or []
            if case["flow"]:
                check(len(trail) >= 2, f"flow trail present {trail}")
                mentioned = set(node_ids)
                low = text.lower()
                for nid in trail:
                    ok = nid in mentioned or nid.lower() in low or (nid.endswith("_db") and any(w in low for w in ("database", "db", "prisma", "postgres")))
                    check(ok, f"trail node {nid} is mentioned in the answer")
            else:
                check(trail == [], "no flow trail for non-flow question")

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except httpx.ConnectError:
        sys.exit(
            "Could not reach the API at http://localhost:8000.\n"
            "Start it in its own terminal first:\n"
            "  api/.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"
        )
