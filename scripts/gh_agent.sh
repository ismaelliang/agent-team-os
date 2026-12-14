#!/usr/bin/env bash
# Use the local git credential for GitHub CLI without printing the token.
set -euo pipefail

TOKEN="$(python3 - <<'PY'
from pathlib import Path
from urllib.parse import urlparse
import sys
p = Path.home() / ".git-credentials"
if not p.exists():
    sys.exit(1)
u = urlparse(p.read_text(encoding="utf-8").strip())
if not u.password or "github" not in (u.hostname or ""):
    sys.exit(1)
print(u.password)
PY
)"
export GH_TOKEN="$TOKEN"
exec /home/lyc/.local/bin/gh "$@"
