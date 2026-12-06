#!/usr/bin/env python3
"""Standing regression check: dataforseo-claude uses Unbrowse exclusively (zero DataForSEO code/creds/calls)."""
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
errors = []

if os.path.exists(os.path.join(ROOT, "seo", "scripts", "dataforseo_client.py")):
    errors.append("Legacy seo/scripts/dataforseo_client.py still exists")

if not os.path.isfile(os.path.join(ROOT, "seo", "scripts", "unbrowse_client.py")):
    errors.append("Missing seo/scripts/unbrowse_client.py")

if not os.path.isfile(os.path.join(ROOT, "seo", "scripts", "unbrowse", "client.py")):
    errors.append("Missing vendored official unbrowse Python SDK at seo/scripts/unbrowse/client.py")

# Proprietary DataForSEO-only backlinks script must not call api.dataforseo.com
FORBIDDEN = re.compile(
    r"(api\.dataforseo\.com|DATAFORSEO_LOGIN|DATAFORSEO_PASSWORD|dataforseo_client|DataForSEOError|l\.dataforseo\.com|app\.dataforseo\.com|dataforseo_labs|keywords_data/google_ads)",
    re.IGNORECASE,
)

for dp, dirnames, fns in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in (".git", ".contracts", ".contract-runs", "__pycache__", ".venv", "unbrowse")]
    for fn in fns:
        if not fn.endswith((".py", ".sh", ".md", ".example")):
            continue
        fp = os.path.join(dp, fn)
        rel = os.path.relpath(fp, ROOT)
        txt = open(fp, encoding="utf-8", errors="replace").read()
        for m in FORBIDDEN.finditer(txt):
            line = txt.count("\n", 0, m.start()) + 1
            errors.append(f"Forbidden DataForSEO ref '{m.group(0)}' at {rel}:{line}")

# Syntax check every Python script
import py_compile
scripts_dir = os.path.join(ROOT, "seo", "scripts")
for fn in sorted(os.listdir(scripts_dir)):
    if fn.endswith(".py"):
        try:
            py_compile.compile(os.path.join(scripts_dir, fn), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"Syntax error in seo/scripts/{fn}: {exc}")

# Governance files
if not os.path.isfile(os.path.join(ROOT, ".github", "workflows", "main-source-guard.yml")):
    errors.append("Missing .github/workflows/main-source-guard.yml")
agents_md = os.path.join(ROOT, "AGENTS.md")
if not os.path.isfile(agents_md) or "Branching rules (mandatory)" not in open(agents_md, encoding="utf-8").read():
    errors.append("Missing mandatory branching rules in AGENTS.md")

if errors:
    print(f"FAIL: {len(errors)} violation(s):")
    for e in errors[:30]:
        print(f"  - {e}")
    sys.exit(1)

print("PASS: dataforseo-claude is strictly Unbrowse-only (0 DataForSEO refs, vendored SDK present, syntax valid, governance present)")
