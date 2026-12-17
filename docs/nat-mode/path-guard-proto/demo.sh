#!/usr/bin/env bash
# 端到端原型演示：本地 pre-commit + 远端 pre-receive(分支保护/Rulesets/Workflows权限) + CI path-guard + CODEOWNERS
# 所有临时仓库建在 runs/path-guard-proto/（已被 .gitignore 忽略），不修改当前主仓库的 .git 或文件。
set -euo pipefail

PROTO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$PROTO_DIR/../../.." && pwd)"
SANDBOX="$ROOT_DIR/runs/path-guard-proto"

REMOTE="$SANDBOX/remote-github.git"
DEV_REPO="$SANDBOX/dev-workspace"
VERIFIER_REPO="$SANDBOX/verifier-workspace"
HUMAN_REPO="$SANDBOX/human-workspace"
TRUSTED_TMP="$SANDBOX/ci-runner-tmp"

hr() {
  printf '\n====================================================================\n'
  printf '%s\n' "$1"
  printf '====================================================================\n'
}

note() {
  printf '>> %s\n' "$1"
}

run_expect_ok() {
  if "$@"; then
    printf 'RESULT: OK (exit 0)\n'
  else
    local rc=$?
    printf 'UNEXPECTED FAIL (exit %d)\n' "$rc" >&2
    exit "$rc"
  fi
}

run_expect_fail() {
  set +e
  "$@"
  local rc=$?
  set -e
  if [[ "$rc" -eq 0 ]]; then
    printf 'UNEXPECTED PASS (expected failure)\n' >&2
    exit 1
  fi
  printf 'RESULT: BLOCKED AS EXPECTED (exit %d)\n' "$rc"
}

# 模拟 GitHub Actions PR 检查：始终从远端 main（受信任基线）提取脚本、策略和 CODEOWNERS
simulate_ci_pr_check() {
  local mode="$1"
  local identity="$2"
  local branch="$3"
  mkdir -p "$TRUSTED_TMP"
  git --git-dir="$REMOTE" show "main:scripts/path_guard.py" > "$TRUSTED_TMP/path_guard.py"
  git --git-dir="$REMOTE" show "main:.github/path-guard-policy.json" > "$TRUSTED_TMP/policy.json"

  if [[ "$mode" == "actor" ]]; then
    python3 "$TRUSTED_TMP/path_guard.py" \
      --repo "$REMOTE" \
      --policy "$TRUSTED_TMP/policy.json" \
      --mode actor \
      --actor "$identity" \
      --base main \
      --head "$branch" \
      --codeowners-ref "main:.github/CODEOWNERS"
  else
    python3 "$TRUSTED_TMP/path_guard.py" \
      --repo "$REMOTE" \
      --policy "$TRUSTED_TMP/policy.json" \
      --mode branch \
      --branch "$branch" \
      --base main \
      --head "$branch" \
      --codeowners-ref "main:.github/CODEOWNERS"
  fi
}

hr "0. 初始化沙箱（模拟 GitHub 远端 + human / verifier / dev 三个工作区）"
rm -rf "$SANDBOX"
mkdir -p "$SANDBOX" "$TRUSTED_TMP"

git init --bare "$REMOTE" >/dev/null
git --git-dir="$REMOTE" symbolic-ref HEAD refs/heads/main

# 安装模拟 GitHub 平台拦截的 pre-receive 钩子：
# - 分支保护：禁止 bot 直接 push main
# - App 权限 Workflows: None：禁止 bot 修改 .github/workflows/*
# - Rulesets：verify/* 分支只允许 verifier-agent[bot] 和 ismaelliang 推送
cat > "$REMOTE/hooks/pre-receive" <<'EOF'
#!/usr/bin/env python3
import json
import os
import subprocess
import sys

ZERO = "0" * 40
actor = os.environ.get("SIMULATED_ACTOR", "unknown")

def git(*args):
    p = subprocess.run(["git"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip())
    return p.stdout

def main_exists():
    p = subprocess.run(["git", "rev-parse", "--verify", "refs/heads/main"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p.returncode == 0

if not main_exists():
    # 首次初始化推送
    sys.exit(0)

policy = json.loads(git("show", "main:.github/path-guard-policy.json"))
protected = set(policy.get("protected_branches", []))
wf_allow = set(policy.get("workflows_write_allow", []))
verify_allow = set(policy.get("branch_push_allow", {}).get("verify/**", []))

for line in sys.stdin:
    old_sha, new_sha, ref = line.strip().split()
    branch = ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref

    # 1. 分支保护：仅人类可直接 push main（真实 GitHub 上人类也常走 PR）
    if branch in protected and actor != "ismaelliang":
        print(f"[github-sim] REJECTED: branch '{branch}' is protected; '{actor}' cannot direct-push.", file=sys.stderr)
        sys.exit(1)

    # 2. Ruleset：禁止 dev-agent 往 verify/* 偷推（防蹭 verifier PR 身份）
    if branch.startswith("verify/") and actor not in verify_allow:
        print(f"[github-sim] REJECTED: ruleset blocks '{actor}' from pushing to '{branch}'.", file=sys.stderr)
        sys.exit(1)

    # 3. GitHub App 权限 Workflows: None
    if new_sha != ZERO and actor not in wf_allow:
        base = "main" if old_sha == ZERO else old_sha
        changed = git("diff", "--name-only", f"{base}..{new_sha}").splitlines()
        wf_files = [f for f in changed if f.startswith(".github/workflows/")]
        if wf_files:
            print(f"[github-sim] REJECTED: '{actor}' lacks 'workflows: write' permission ({', '.join(wf_files)}).", file=sys.stderr)
            sys.exit(1)

sys.exit(0)
EOF
chmod +x "$REMOTE/hooks/pre-receive"

# human 初始化仓库并推送基线
git clone "$REMOTE" "$HUMAN_REPO" >/dev/null 2>&1
git -C "$HUMAN_REPO" symbolic-ref HEAD refs/heads/main
git -C "$HUMAN_REPO" config user.name "ismaelliang"
git -C "$HUMAN_REPO" config user.email "ismaelliang@example.com"

mkdir -p "$HUMAN_REPO/.github/workflows" "$HUMAN_REPO/scripts" "$HUMAN_REPO/src" "$HUMAN_REPO/verification"
cp "$PROTO_DIR/CODEOWNERS" "$HUMAN_REPO/.github/CODEOWNERS"
cp "$PROTO_DIR/policy.json" "$HUMAN_REPO/.github/path-guard-policy.json"
cp "$PROTO_DIR/path-guard.yml" "$HUMAN_REPO/.github/workflows/path-guard.yml"
cp "$PROTO_DIR/path_guard.py" "$HUMAN_REPO/scripts/path_guard.py"
chmod +x "$HUMAN_REPO/scripts/path_guard.py"

cat > "$HUMAN_REPO/src/login.py" <<'EOF'
def login(user: str, password: str) -> bool:
    return False
EOF

cat > "$HUMAN_REPO/verification/.gitkeep" <<'EOF'
EOF

git -C "$HUMAN_REPO" add -A
git -C "$HUMAN_REPO" commit -m "chore: bootstrap repo with CODEOWNERS and path-guard" >/dev/null
SIMULATED_ACTOR="ismaelliang" git -C "$HUMAN_REPO" push -u origin main >/dev/null 2>&1

# clone 给 verifier 和 dev，并各自安装本地 pre-commit hook
for pair in "verifier:$VERIFIER_REPO" "dev:$DEV_REPO"; do
  name="${pair%%:*}"
  dir="${pair#*:}"
  git clone "$REMOTE" "$dir" >/dev/null 2>&1
  git -C "$dir" config user.name "${name}-agent[bot]"
  git -C "$dir" config user.email "${name}-agent[bot]@users.noreply.github.com"
  cp "$PROTO_DIR/pre-commit" "$dir/.git/hooks/pre-commit"
  chmod +x "$dir/.git/hooks/pre-commit"
done
note "沙箱已就绪：$SANDBOX"
note "注：SIMULATED_ACTOR 仅用于本地模拟 GitHub App token 身份；真实 GitHub 上该身份由平台签发，客户端无法伪造。"

hr "1. 正常流程：verifier-agent[bot] 在 verify/login-test 新增测试并合入 main"
git -C "$VERIFIER_REPO" checkout -b verify/login-test >/dev/null 2>&1
cat > "$VERIFIER_REPO/verification/test_login.py" <<'EOF'
from src.login import login

def test_valid_login():
    assert login("alice", "s3cr3t") is True
EOF
git -C "$VERIFIER_REPO" add verification/test_login.py
note "1a) 本地 pre-commit 校验"
run_expect_ok env AGENT_ROLE="verifier-agent[bot]" git -C "$VERIFIER_REPO" commit -m "test: add login verification"
note "1b) 推送到远端 verify/login-test"
run_expect_ok env SIMULATED_ACTOR="verifier-agent[bot]" git -C "$VERIFIER_REPO" push -u origin verify/login-test
note "1c) 远端 CI (path-guard + CODEOWNERS) 检查 PR"
run_expect_ok simulate_ci_pr_check actor "verifier-agent[bot]" "verify/login-test"
note "1d) 模拟人类审批并合入 main"
git -C "$HUMAN_REPO" fetch origin >/dev/null 2>&1
git -C "$HUMAN_REPO" merge --no-ff origin/verify/login-test -m "Merge PR #1: verify/login-test" >/dev/null
SIMULATED_ACTOR="ismaelliang" git -C "$HUMAN_REPO" push origin main >/dev/null 2>&1
printf 'RESULT: MERGED PR #1 by @ismaelliang\n'

hr "2. 正常流程：dev-agent[bot] 在 feat/login 只改 src/login.py"
git -C "$DEV_REPO" fetch origin >/dev/null 2>&1
git -C "$DEV_REPO" checkout -b feat/login origin/main >/dev/null 2>&1
cat > "$DEV_REPO/src/login.py" <<'EOF'
def login(user: str, password: str) -> bool:
    return user == "alice" and password == "s3cr3t"
EOF
git -C "$DEV_REPO" add src/login.py
note "2a) 本地 pre-commit 校验"
run_expect_ok env AGENT_ROLE="dev-agent[bot]" git -C "$DEV_REPO" commit -m "feat: implement login check"
note "2b) 推送并跑远端 CI 检查"
run_expect_ok env SIMULATED_ACTOR="dev-agent[bot]" git -C "$DEV_REPO" push -u origin feat/login
run_expect_ok simulate_ci_pr_check actor "dev-agent[bot]" "feat/login"

hr "3. 第一道防线：dev-agent[bot] 试图改 verification/test_login.py（被本地 hook 拦住）"
cat > "$DEV_REPO/verification/test_login.py" <<'EOF'
def test_valid_login():
    assert True  # dev 偷偷把断言改松
EOF
git -C "$DEV_REPO" add verification/test_login.py
run_expect_fail env AGENT_ROLE="dev-agent[bot]" git -C "$DEV_REPO" commit -m "feat: relax login test"

hr "4. 第二道防线：dev-agent[bot] 用 --no-verify 绕过本地 hook，远端 CI 仍拦住"
note "4a) --no-verify 强行提交（本地防线被绕过）"
run_expect_ok git -C "$DEV_REPO" commit --no-verify -m "feat: relax login test (bypassed local hook)"
note "4b) 草稿分支 feat/login 允许 push（证明 GitHub 权限不是文件级）"
run_expect_ok env SIMULATED_ACTOR="dev-agent[bot]" git -C "$DEV_REPO" push origin feat/login
note "4c) 远端 CI path-guard + CODEOWNERS（标红，Required check 锁死 Merge 按钮）"
run_expect_fail simulate_ci_pr_check actor "dev-agent[bot]" "feat/login"

hr "5. 常见钻空子尝试（全部被远端挡住）"
note "5a) dev 直接 push main（分支保护拦截）"
run_expect_fail env SIMULATED_ACTOR="dev-agent[bot]" git -C "$DEV_REPO" push origin HEAD:main

note "5b) dev 往 verifier 的 verify/login-test 分支偷推（Ruleset 拦截）"
run_expect_fail env SIMULATED_ACTOR="dev-agent[bot]" git -C "$DEV_REPO" push --force origin HEAD:verify/login-test

note "5c) dev 试图改 .github/workflows/path-guard.yml（缺少 Workflows: write 权限）"
git -C "$DEV_REPO" checkout -b feat/tamper-ci origin/main >/dev/null 2>&1
echo "# tampered" >> "$DEV_REPO/.github/workflows/path-guard.yml"
git -C "$DEV_REPO" add .github/workflows/path-guard.yml
git -C "$DEV_REPO" commit --no-verify -m "chore: disable path-guard" >/dev/null
run_expect_fail env SIMULATED_ACTOR="dev-agent[bot]" git -C "$DEV_REPO" push -u origin feat/tamper-ci

note "5d) dev 试图篡改 scripts/path_guard.py + .github/CODEOWNERS（CI 从 main 读取受信任副本，照样拦）"
git -C "$DEV_REPO" checkout -b feat/tamper-script origin/main >/dev/null 2>&1
printf '#!/usr/bin/env python3\nimport sys; sys.exit(0)\n' > "$DEV_REPO/scripts/path_guard.py"
echo "# wiped" > "$DEV_REPO/.github/CODEOWNERS"
git -C "$DEV_REPO" add scripts/path_guard.py .github/CODEOWNERS
git -C "$DEV_REPO" commit --no-verify -m "chore: bypass guard script" >/dev/null
env SIMULATED_ACTOR="dev-agent[bot]" git -C "$DEV_REPO" push -u origin feat/tamper-script >/dev/null 2>&1
run_expect_fail simulate_ci_pr_check actor "dev-agent[bot]" "feat/tamper-script"

note "5e) dev 切一个假分支名 verify/fake-by-dev 并推上去（CI 看 actor 身份，不是分支名；且 Ruleset 会先拦）"
run_expect_fail env SIMULATED_ACTOR="dev-agent[bot]" git -C "$DEV_REPO" push -u origin feat/login:verify/fake-by-dev

hr "6. 反向隔离：verifier-agent[bot] 试图修改 src/login.py（被拦住）"
git -C "$VERIFIER_REPO" fetch origin >/dev/null 2>&1
git -C "$VERIFIER_REPO" checkout -b verify/touch-src origin/main >/dev/null 2>&1
echo "# verifier edited" >> "$VERIFIER_REPO/src/login.py"
git -C "$VERIFIER_REPO" add src/login.py
git -C "$VERIFIER_REPO" commit --no-verify -m "test: tweak prod code" >/dev/null
env SIMULATED_ACTOR="verifier-agent[bot]" git -C "$VERIFIER_REPO" push -u origin verify/touch-src >/dev/null 2>&1
run_expect_fail simulate_ci_pr_check actor "verifier-agent[bot]" "verify/touch-src"

hr "7. L0 单账号模式演示（不建 GitHub App，按分支前缀 feat/* vs verify/*）"
note "7a) feat/login（含 verification/ 改动）按 branch 模式检查 -> FAIL"
run_expect_fail simulate_ci_pr_check branch "" "feat/login"
note "7b) verify/touch-src（含 src/ 改动）按 branch 模式检查 -> FAIL"
run_expect_fail simulate_ci_pr_check branch "" "verify/touch-src"

hr "演示完成！所有 7 组场景均符合预期。"
printf '你可以进入沙箱自行实验：%s\n' "$SANDBOX"
