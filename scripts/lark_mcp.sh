#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$ROOT/.env"
  set +a
fi

: "${LARK_APP_ID:?LARK_APP_ID missing (put it in agent-team/.env)}"
: "${LARK_APP_SECRET:?LARK_APP_SECRET missing (put it in agent-team/.env)}"

exec lark-mcp mcp \
  -a "$LARK_APP_ID" \
  -s "$LARK_APP_SECRET" \
  --oauth \
  --scope "im:message im:message:send_as_bot im:chat:readonly im:message:readonly" \
  "$@"
