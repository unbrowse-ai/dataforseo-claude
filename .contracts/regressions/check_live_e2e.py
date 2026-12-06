#!/usr/bin/env python3
"""Live E2E regression check for dataforseo-claude against local unbrowse-node (127.0.0.1:7788)."""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRIPTS = os.path.join(ROOT, "seo", "scripts")
PY = shutil.which("python3.12") or sys.executable


def get_token():
    tok = (os.environ.get("UNBROWSE_AGENT_TOKEN") or "").strip()
    if tok:
        return tok
    if shutil.which("unbrowse-node"):
        p = subprocess.run(["unbrowse-node", "agent", "token"], text=True, capture_output=True)
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.strip()
    return ""


def run_json(cmd, env):
    p = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=180)
    if p.returncode != 0:
        print(f"FAIL: {' '.join(cmd)} exited {p.returncode}\nstderr: {p.stderr[-1000:]}\nstdout: {p.stdout[-400:]}")
        sys.exit(1)
    return json.loads(p.stdout)


def main():
    tok = get_token()
    if not tok:
        print("FAIL: UNBROWSE_AGENT_TOKEN unavailable")
        sys.exit(1)
    env = os.environ.copy()
    env.setdefault("UNBROWSE_NODE", "http://127.0.0.1:7788")
    env["UNBROWSE_AGENT_TOKEN"] = tok

    # 1. preflight.sh passes against live node
    pf = subprocess.run(["bash", os.path.join(SCRIPTS, "preflight.sh")], env=env, text=True, capture_output=True, timeout=30)
    if pf.returncode != 0:
        print(f"FAIL: preflight.sh exited {pf.returncode}: {pf.stdout} {pf.stderr}")
        sys.exit(1)

    # 2. serp_check.py serp returns real live organic results
    serp = run_json([PY, os.path.join(SCRIPTS, "serp_check.py"), "serp", "--keyword", "rust programming language"], env)
    items = serp.get("items") or []
    if len(items) < 3:
        print(f"FAIL: expected >=3 SERP items, got {len(items)}: {serp}")
        sys.exit(1)

    # 3. serp_check.py rank locates rust-lang.org
    rank = run_json([PY, os.path.join(SCRIPTS, "serp_check.py"), "rank", "--domain", "rust-lang.org", "--keywords", "rust programming language"], env)
    r0 = (rank.get("rankings") or [{}])[0]
    if not r0.get("position"):
        print(f"FAIL: expected rust-lang.org ranking position, got {rank}")
        sys.exit(1)

    # 4. keyword_research.py suggestions returns real live autocomplete/SERP suggestions
    sugg = run_json([PY, os.path.join(SCRIPTS, "keyword_research.py"), "suggestions", "rust programming"], env)
    s_items = sugg.get("items") or []
    if len(s_items) < 2:
        print(f"FAIL: expected >=2 keyword suggestions, got {len(s_items)}: {sugg}")
        sys.exit(1)

    # 5. on_page_audit.py page audits rust-lang.org through Unbrowse
    page = run_json([PY, os.path.join(SCRIPTS, "on_page_audit.py"), "page", "--url", "https://www.rust-lang.org"], env)
    if not page.get("title") or (page.get("word_count") or 0) < 50:
        print(f"FAIL: expected real page title & content from on_page_audit, got {page}")
        sys.exit(1)

    print(
        f"PASS: dataforseo-claude live E2E verified "
        f"(serp={len(items)} items, rust-lang.org pos={r0['position']}, "
        f"suggestions={len(s_items)}, on_page title={page['title']!r})"
    )


if __name__ == "__main__":
    main()
