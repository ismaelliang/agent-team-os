#!/usr/bin/env bash
# RUN BY HUMAN ONLY (L0): pushes the G0 branch, opens the PR, sends the Feishu panel.
# The agent prepares this script but does not execute platform writes.
set -euo pipefail

PRODUCT=/home/lyc/ai-usage/qt-snapshot-recorder
TEAM=/home/lyc/ai-usage/agent-team
GH=/home/lyc/.local/bin/gh
REPO=ismaelliang/qt-snapshot-recorder

cd "$PRODUCT"
echo "== push gate/T-002-g0 =="
git push -u origin gate/T-002-g0

echo "== create PR (or show existing) =="
if "$GH" pr view gate/T-002-g0 --repo "$REPO" >/dev/null 2>&1; then
  "$GH" pr view gate/T-002-g0 --repo "$REPO" --web
else
  "$GH" pr create \
    --repo "$REPO" \
    --base develop \
    --head gate/T-002-g0 \
    --title "G0: T-002 requirement confirmation (retroactive)" \
    --body-file docs/process/T-002/G0-pr-body.md
fi

echo "== Feishu pending-approval panel (@Nat) =="
cd "$TEAM"
python3 scripts/gate_panel.py --repo "$REPO" --feishu

cat <<'EOF'

G0 待你审批：
  1. 在 GitHub 上 review docs/process/T-002/G0-requirements.md
  2. 重点看 D1–D3
  3. merge = G0 审批事实（merged_by + merge_commit_sha）
  4. merge 后回一句，继续 G1 设计卡
EOF
