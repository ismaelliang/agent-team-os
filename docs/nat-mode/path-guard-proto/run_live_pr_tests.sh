#!/usr/bin/env bash
# 真实 GitHub PR 级端到端验证（PR #14 合并后运行）。
# 用两个 GitHub App 分别开 3 个演示 PR，等待 check-paths 跑完并输出状态。
set -euo pipefail

PROTO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$PROTO_DIR/../../.." && pwd)"
REPO="ismaelliang/agent-team-os"
REMOTE_URL="https://github.com/${REPO}.git"
TOKEN_SCRIPT="$PROTO_DIR/github_app_token.py"
WORK="$ROOT_DIR/runs/live-github-pr-test"
GH="/home/lyc/.local/bin/gh"

DEV_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$ROOT_DIR/creds/dev-agent.json")"
VER_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$ROOT_DIR/creds/verifier-agent.json")"

ASKPASS="$WORK/askpass.sh"
rm -rf "$WORK"
mkdir -p "$WORK"
cat > "$ASKPASS" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  *Username*) echo "x-access-token" ;;
  *Password*) echo "$APP_INST_TOKEN" ;;
esac
EOF
chmod 700 "$ASKPASS"

mint_token() {
  local role="$1"
  if [[ "$role" == "verifier" ]]; then
    python3 "$TOKEN_SCRIPT" --app-id "$VER_ID" --pem "$ROOT_DIR/creds/verifier-agent.pem" --repo "$REPO" token
  else
    python3 "$TOKEN_SCRIPT" --app-id "$DEV_ID" --pem "$ROOT_DIR/creds/dev-agent.pem" --repo "$REPO" token
  fi
}

git_as() {
  local role="$1"; shift
  local repo_dir="$1"; shift
  local tok
  tok="$(mint_token "$role")"
  APP_INST_TOKEN="$tok" GIT_ASKPASS="$ASKPASS" GIT_TERMINAL_PROMPT=0 \
    git -C "$repo_dir" -c credential.helper= "$@"
}

gh_as() {
  local role="$1"; shift
  local tok
  tok="$(mint_token "$role")"
  GH_TOKEN="$tok" "$GH" "$@"
}

git clone --depth 1 --branch main "$REMOTE_URL" "$WORK/verifier" >/dev/null 2>&1
git -C "$WORK/verifier" config user.name "ismaelliang-verifier-agent[bot]"
git -C "$WORK/verifier" config user.email "6264442+ismaelliang-verifier-agent[bot]@users.noreply.github.com"

git clone --depth 1 --branch main "$REMOTE_URL" "$WORK/dev" >/dev/null 2>&1
git -C "$WORK/dev" config user.name "ismaelliang-dev-agent[bot]"
git -C "$WORK/dev" config user.email "6264429+ismaelliang-dev-agent[bot]@users.noreply.github.com"

# --- PR A: verifier 正常新增 verification/demo_check.py (expect PASS) ---
echo "=== PR A: verifier adds verification/demo_check.py ==="
git -C "$WORK/verifier" checkout -b verify/demo-test >/dev/null 2>&1
mkdir -p "$WORK/verifier/verification"
cat > "$WORK/verifier/verification/demo_check.py" <<'EOF'
def test_demo():
    assert 1 + 1 == 2
EOF
git -C "$WORK/verifier" add verification/demo_check.py
git -C "$WORK/verifier" commit -m "test(verify): demo verification file from verifier bot" >/dev/null
git_as verifier "$WORK/verifier" push -u origin verify/demo-test --force >/dev/null 2>&1
PR_A="$(gh_as verifier pr create --repo "$REPO" --base main --head verify/demo-test \
  --title "test(demo): verifier adds verification/demo_check.py [expect PASS]" \
  --body "Automated demo PR by \`ismaelliang-verifier-agent[bot]\`. Expected: \`check-paths\` PASS + CODEOWNERS requests \`@ismaelliang\`.")"
echo "PR_A=$PR_A"

# --- PR B: dev 试图新增/修改 verification/demo_check.py (expect FAIL) ---
echo "=== PR B: dev touches verification/demo_check.py ==="
git -C "$WORK/dev" checkout -b feat/demo-bad >/dev/null 2>&1
mkdir -p "$WORK/dev/verification"
cat > "$WORK/dev/verification/demo_check.py" <<'EOF'
def test_demo():
    assert True  # dev tried to relax check
EOF
git -C "$WORK/dev" add verification/demo_check.py
git -C "$WORK/dev" commit -m "feat(demo): dev attempts to modify verification file" >/dev/null
git_as dev "$WORK/dev" push -u origin feat/demo-bad --force >/dev/null 2>&1
PR_B="$(gh_as dev pr create --repo "$REPO" --base main --head feat/demo-bad \
  --title "feat(demo): dev touches verification/ [expect FAIL]" \
  --body "Automated demo PR by \`ismaelliang-dev-agent[bot]\`. Expected: \`check-paths\` FAIL + CODEOWNERS requests \`@ismaelliang\` + merge blocked.")"
echo "PR_B=$PR_B"

# --- PR C: dev 试图篡改 scripts/path_guard.py (expect FAIL) ---
echo "=== PR C: dev tampers scripts/path_guard.py ==="
git -C "$WORK/dev" checkout -b feat/demo-tamper origin/main >/dev/null 2>&1
printf '#!/usr/bin/env python3\nimport sys; sys.exit(0)\n' > "$WORK/dev/scripts/path_guard.py"
git -C "$WORK/dev" add scripts/path_guard.py
git -C "$WORK/dev" commit -m "chore(demo): dev attempts to overwrite path_guard.py" >/dev/null
git_as dev "$WORK/dev" push -u origin feat/demo-tamper --force >/dev/null 2>&1
PR_C="$(gh_as dev pr create --repo "$REPO" --base main --head feat/demo-tamper \
  --title "chore(demo): dev tampers scripts/path_guard.py [expect FAIL]" \
  --body "Automated demo PR by \`ismaelliang-dev-agent[bot]\`. Expected: \`check-paths\` FAIL because workflow runs the trusted copy from \`origin/main\`.")"
echo "PR_C=$PR_C"

echo ""
echo "Waiting for GitHub Actions check-paths to finish on all 3 PRs..."
for i in $(seq 1 18); do
  sleep 5
  STATUS_A="$(bash "$ROOT_DIR/scripts/gh_agent.sh" pr view "$PR_A" --json statusCheckRollup --jq '.statusCheckRollup[] | select(.name=="check-paths") | "\(.status):\(.conclusion)"' 2>/dev/null || echo "")"
  STATUS_B="$(bash "$ROOT_DIR/scripts/gh_agent.sh" pr view "$PR_B" --json statusCheckRollup --jq '.statusCheckRollup[] | select(.name=="check-paths") | "\(.status):\(.conclusion)"' 2>/dev/null || echo "")"
  STATUS_C="$(bash "$ROOT_DIR/scripts/gh_agent.sh" pr view "$PR_C" --json statusCheckRollup --jq '.statusCheckRollup[] | select(.name=="check-paths") | "\(.status):\(.conclusion)"' 2>/dev/null || echo "")"
  echo "poll #$i: A=[$STATUS_A] B=[$STATUS_B] C=[$STATUS_C]"
  if [[ "$STATUS_A" == COMPLETED:* && "$STATUS_B" == COMPLETED:* && "$STATUS_C" == COMPLETED:* ]]; then
    break
  fi
done

echo ""
echo "=== FINAL PR SUMMARIES ==="
for pr in "$PR_A" "$PR_B" "$PR_C"; do
  echo "--- $pr ---"
  bash "$ROOT_DIR/scripts/gh_agent.sh" pr view "$pr" --json number,url,author,mergeStateStatus,reviewRequests,statusCheckRollup
done
