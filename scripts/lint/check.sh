#!/usr/bin/env bash
# Runs the code checker over the app (the script inside public/index.html), the service worker and the server.
# Usage: scripts/lint/check.sh      (needs Node 20+; installs the checker into a temporary folder)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp "$ROOT/scripts/lint/eslint.config.mjs" "$WORK/"
(cd "$WORK" && npm init -y >/dev/null && npm install --no-audit --no-fund --silent eslint@9 globals@15 >/dev/null)
python3 - "$ROOT/public/index.html" "$WORK/app.js" <<'PY'
import re, sys
html = open(sys.argv[1], encoding="utf-8").read()
scripts = re.findall(r"<script>([\s\S]*?)</script>", html)
if len(scripts) != 1: sys.exit(f"expected one inline <script> in index.html, found {len(scripts)}")
open(sys.argv[2], "w", encoding="utf-8").write(scripts[0])
PY
mkdir -p "$WORK/server" && cp "$ROOT"/server/*.js "$WORK/server/" && cp "$ROOT/public/sw.js" "$WORK/sw.js"
cd "$WORK" && npx eslint --max-warnings=-1 app.js sw.js server
echo "Code checker: no errors."
