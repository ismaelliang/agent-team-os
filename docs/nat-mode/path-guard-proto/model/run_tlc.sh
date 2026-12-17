#!/usr/bin/env bash
set -euo pipefail

MODEL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -d "$HOME/.nvm/versions/node/v22.24.0/bin" ]]; then
  export PATH="$HOME/.nvm/versions/node/v22.24.0/bin:$PATH"
fi
export TLA2TOOLS="${TLA2TOOLS:-$HOME/.cache/statechart-tools/tla2tools.jar}"
export JAVA="${JAVA:-$(find "$HOME/.cache/statechart-tools" -path '*/bin/java' -type f | head -1)}"
STATECHART="${STATECHART:-$HOME/.claude/plugins/cache/cursor-plugins/pstack/0.15.51/skills/statechart/scripts/statechart}"
OUT_BASE="$MODEL_DIR/../../../..//runs/path-guard-proto/tlc"
rm -rf "$OUT_BASE"
mkdir -p "$OUT_BASE"

run_cfg() {
  local name="$1"
  local cfg="$MODEL_DIR/${name}.cfg"
  local log="$OUT_BASE/${name}.out"
  printf '\n=== %s ===\n' "$name"
  set +e
  (cd "$MODEL_DIR" && "$JAVA" -XX:+UseParallelGC -cp "$TLA2TOOLS" tlc2.TLC -workers 1 -cleanup -metadir "$OUT_BASE/meta-$name" -config "$cfg" PathGuard.tla) > "$log" 2>&1
  local rc=$?
  set -e
  if [[ "$rc" -eq 0 ]]; then
    grep -E "Model checking completed|states generated" "$log" || true
    printf 'STATUS: PASS (exit 0)\n'
  else
    grep -E "Error: Invariant|Error: Deadlock|State [0-9]+:|states generated" "$log" | head -n 25 || true
    printf 'STATUS: VIOLATION FOUND (exit %d)\n' "$rc"
  fi
}

for name in PathGuard BrokenNoBranchProt BrokenNoRuleset BrokenUntrustedCI BrokenNoRequiredCheck BrokenNoDismissStale; do
  run_cfg "$name"
done

if [[ -x "$STATECHART" ]]; then
  printf '\n=== Generating statechart for PathGuard (clean) ===\n'
  "$STATECHART" "$MODEL_DIR/PathGuard.tla" --config "$MODEL_DIR/PathGuard.cfg" --view "$MODEL_DIR/view.mjs" --out "$MODEL_DIR/out-clean" || true
  printf '\n=== Generating statechart for BrokenNoDismissStale ===\n'
  "$STATECHART" "$MODEL_DIR/PathGuard.tla" --config "$MODEL_DIR/BrokenNoDismissStale.cfg" --view "$MODEL_DIR/view.mjs" --out "$MODEL_DIR/out-broken-stale" || true
fi
