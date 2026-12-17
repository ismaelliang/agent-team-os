# path-guard + CODEOWNERS 原型演示

> 状态：一次性可运行原型（草案），未修改当前仓库的 `.git` 或 `.github/`。

演示如何用 **两层拦截** 实现“GitHub 权限不是文件级，但依然阻止 `dev-agent` 改 `verification/`”：
1. **本地 `pre-commit` hook**：commit 前即时提醒（可被 `--no-verify` 绕过）。
2. **远端平台 + CI**：`branch protection` + `Rulesets` + `Workflows: None` + `path_guard.py`（从 `main` 读取受信任副本）+ `CODEOWNERS`（要求 owner 审批）。

## 文件说明

| 文件 | 用途 | 正式启用时放哪 |
|---|---|---|
| `path_guard.py` | 路径策略检查 + `CODEOWNERS` 命中解析（纯 Python 3 stdlib） | `scripts/path_guard.py` |
| `policy.json` | 角色/分支的 allow/deny 规则与受保护分支配置 | `.github/path-guard-policy.json` |
| `CODEOWNERS` | 路径 → 人类审批人映射 | `.github/CODEOWNERS` |
| `pre-commit` | 本地 Git 钩子模板 | `.git/hooks/pre-commit` |
| `path-guard.yml` | GitHub Actions 模板（支持双 App `actor` 模式与 L0 `branch` 模式） | `.github/workflows/path-guard.yml` |
| `demo.sh` | 端到端沙箱演示脚本（在 `runs/path-guard-proto/` 创建临时 bare repo） | 仅演示 |

## 运行方式

```bash
bash docs/nat-mode/path-guard-proto/demo.sh
```

## 演示涵盖的场景

1. `verifier-agent[bot]` 提 `verify/login-test` 加 `verification/test_login.py` → 放行，触发 `CODEOWNERS` 需 `@ismaelliang` 审批，合入 `main`。
2. `dev-agent[bot]` 提 `feat/login` 只改 `src/login.py` → 放行。
3. `dev-agent[bot]` 改 `verification/test_login.py` → 本地 `pre-commit` 直接拦截。
4. `dev-agent[bot]` 用 `--no-verify` 绕过本地 hook 并 push → 草稿分支允许 push，但远端 CI `path-guard` 标红 + `CODEOWNERS` 标记需审批。
5. 钻空子测试：直接 push `main`、往 `verify/*` 偷推、改 `.github/workflows/`、篡改 `scripts/path_guard.py` 与 `CODEOWNERS`、冒充 `verify/` 分支名 → 全部拦截。
6. `verifier-agent[bot]` 反过来改 `src/login.py` → 拦截。
7. L0 单账号模式（`--mode branch`）→ 按 `feat/*` / `verify/*` 同样能跑。

## 本地模拟 vs 真实 GitHub 差异

- `demo.sh` 用环境变量 `SIMULATED_ACTOR` 模拟 GitHub App token 身份，用 bare repo 的 `pre-receive` 模拟分支保护 / Rulesets / `Workflows: None`。
- 真实 GitHub 上：身份由 App installation token 决定（客户端不可伪造）；CI 在 GitHub Actions 上执行；私有仓库需 GitHub Pro/Team（或改 public）才能将 `path-guard` 与 `CODEOWNERS` 设为强制阻断合入。
