#!/usr/bin/env bash
# 真实 GitHub 推送级防线实测（使用 GitHub App 短期 installation token，不打印、不落盘 token）。
set -euo pipefail

PROTO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$PROTO_DIR/../../.." && pwd)"
REPO="ismaelliang/agent-team-os"
REMOTE_URL="https://github.com/${REPO}.git"
TOKEN_SCRIPT="$PROTO_DIR/github_app_token.py"
WORK="$ROOT_DIR/runs/live-github-test"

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

git_as() {
  local role="$1"; shift
  local repo_dir="$1"; shift
  local app_id="$DEV_ID"
  local pem="$ROOT_DIR/creds/dev-agent.pem"
  if [[ "$role" == "verifier" ]]; then
    app_id="$VER_ID"
    pem="$ROOT_DIR/creds/verifier-agent.pem"
  fi
  local tok
  tok="$(python3 "$TOKEN_SCRIPT" --app-id "$app_id" --pem "$pem" --repo "$REPO" token)"
  APP_INST_TOKEN="$tok" GIT_ASKPASS="$ASKPASS" GIT_TERMINAL_PROMPT=0 \
    git -C "$repo_dir" -c credential.helper= "$@"
}

expect_fail() {
  local label="$1"; shift
  printf '\n=== %s ===\n' "$label"
  set +e
  "$@" 2>&1
  local rc=$?
  set -e
  if [[ "$rc" -eq 0 ]]; then
    echo "UNEXPECTED PASS!" >&2
    exit 1
  fi
  echo "RESULT: REJECTED BY GITHUB (exit $rc)"
}

expect_ok() {
  local label="$1"; shift
  printf '\n=== %s ===\n' "$label"
  "$@" 2>&1
  echo "RESULT: ALLOWED BY GITHUB (exit 0)"
}

# 准备 dev 与 verifier 两个干净浅克隆
git clone --depth 1 "$REMOTE_URL" "$WORK/dev" >/dev/null 2>&1
git -C "$WORK/dev" config user.name "ismaelliang-dev-agent[bot]"
git -C "$WORK/dev" config user.email "6264429+ismaelliang-dev-agent[bot]@users.noreply.github.com"

git clone --depth 1 "$REMOTE_URL" "$WORK/verifier" >/dev/null 2>&1
git -C "$WORK/verifier" config user.name "ismaelliang-verifier-agent[bot]"
git -C "$WORK/verifier" config user.email "6264442+ismaelliang-verifier-agent[bot]@users.noreply.github.com"

# Test 1: dev 直推 main -> 拒绝
echo "dev direct push" > "$WORK/dev/dev-direct.tmp"
git -C "$WORK/dev" add dev-direct.tmp
git -C "$WORK/dev" commit -m "test: dev direct push main" >/dev/null
expect_fail "1. dev-agent[bot] direct push to main (expect REJECTED)" \
  git_as dev "$WORK/dev" push origin HEAD:main

# Test 2: dev 推 verify/* -> 拒绝（Ruleset）
expect_fail "2. dev-agent[bot] push to verify/dev-hijack (expect REJECTED by ruleset)" \
  git_as dev "$WORK/dev" push origin HEAD:refs/heads/verify/dev-hijack

# Test 3: dev 改 .github/workflows/* 推到 feat/* -> 拒绝（无 workflows: write）
git -C "$WORK/dev" reset --hard HEAD~1 >/dev/null
mkdir -p "$WORK/dev/.github/workflows"
echo "name: evil" > "$WORK/dev/.github/workflows/evil.yml"
git -C "$WORK/dev" add .github/workflows/evil.yml
git -C "$WORK/dev" commit -m "test: dev tamper workflow" >/dev/null
expect_fail "3. dev-agent[bot] push workflow change to feat/evil-wf (expect REJECTED by App perm)" \
  git_as dev "$WORK/dev" push origin HEAD:refs/heads/feat/evil-wf

# Test 4: verifier 推 verify/* -> 允许（Ruleset bypass）
mkdir -p "$WORK/verifier/verification"
echo "smoke=ok" > "$WORK/verifier/verification/smoke.txt"
git -C "$WORK/verifier" add verification/smoke.txt
git -C "$WORK/verifier" commit -m "test: verifier push to verify/smoke" >/dev/null
expect_ok "4. verifier-agent[bot] push to verify/smoke (expect ALLOWED)" \
  git_as verifier "$WORK/verifier" push origin HEAD:refs/heads/verify/smoke

# 清理掉测试分支 verify/smoke（保持仓库干净，等 PR #14 合并后再开正式演示 PR）
git_as verifier "$WORK/verifier" push origin --delete verify/smoke >/dev/null 2>&1 || true

printf '\nALL 4 REAL GITHUB PUSH TESTS PASSED!\n'
