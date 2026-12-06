#!/usr/bin/env bash
# Preflight check: verify the local Unbrowse node is reachable and authenticated.
# Exit 0: node ready. Exit 2: print setup instructions.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if python3 - "$SCRIPT_DIR" <<'PY' 2>/dev/null
import sys
sys.path.insert(0, sys.argv[1])
from unbrowse_client import get_client
w = get_client(timeout=15).whoami()
assert w.node
PY
then
  exit 0
fi

cat <<'WIZARD'
Unbrowse Local Node Setup Required

This SEO toolkit runs exclusively against a local Unbrowse node (no paid SEO API keys).

  Step 1 — Install and start Unbrowse:
           npm install -g unbrowse
           unbrowse start

  Step 2 — Export (or save in ~/.claude/skills/seo/.env) your local node config:
           UNBROWSE_NODE=http://127.0.0.1:7788
           UNBROWSE_AGENT_TOKEN=$(unbrowse agent token)

Docs: https://unbrowse.ai and https://github.com/unbrowse-ai/unbrowse
WIZARD
exit 2
