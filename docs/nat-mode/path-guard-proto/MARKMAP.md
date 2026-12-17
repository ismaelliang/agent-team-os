# PathGuard 原型实操记录（CODEOWNERS + GitHub App + TLA+）

> 日期：2026-12-17  
> 仓库：[ismaelliang/agent-team-os](https://github.com/ismaelliang/agent-team-os)（已切 PUBLIC）  
> 状态：一次性可复现演示；正式纳入 `CHARTER.md` / `GATES.md` / `PROTOCOL.md` 仍需走 ADR/PR 由人批准。  
> 用途：用 Markmap 展开看结构；叶子节点是文件路径、PR 链接、命令或图片路径。

## 一页结论

- **目标**：让 `verifier bot` 能提交 `verification/tests`，同时不让 `dev bot` 改这些路径；即使 GitHub 权限不是文件级，也能硬拦住。
- **原理**：草稿分支随便写；想进 `main` 必须过五道防线（BranchProt / Ruleset / TrustedCI / RequiredCheck / DismissStale）。
- **证据**：本地沙箱 `demo.sh` 7/7；TLA+ TLC 6 份配置（全开 PASS，关任一道 FAIL）；真实 GitHub 推送 4/4；真实 PR #15/#16/#17 绿/红/红。
- **人还要做的**：合入 #15（可选）；#16/#17 故意失败，可关可留作演示。

## 问题与原理

### 问题

- GitHub App / PAT 权限不是文件级：给了 `Contents: write` 就能改任意路径。
- 单账号下切两个 PAT 也没用：平台身份仍是同一个人。
- 需要：`verifier` 写测试；`dev` 写实现；`dev` 改测试或门禁文件时，合不进 `main`。

### 核心原理（无文件级写锁）

```text
草稿分支（feat/* / verify/*）
  └─ 无文件级写锁：dev 本地甚至能改 verification/ 并 push 到自己的 feat/*
合入与推送关卡（真正拦截点）
  1. BranchProt     禁 bot 直推 main
  2. Ruleset        禁 dev 混推 verify/*（防蹭 verifier 身份）
  3. TrustedCI      CI 从 main 读 path_guard.py / policy / CODEOWNERS；App 无 Workflows 权限
  4. RequiredCheck  合入必须 check-paths = Pass
  5. DismissStale   新 push 废止旧 Approve / 旧检查
安全不变量
  - NoDevTamperedTestInMain
  - NoTamperedGuardInMain
```

### 为什么必须两个 GitHub App

- PAT / SSH key 身份绑在真人账号上，平台分不出 `dev` vs `verifier`。
- GitHub App 在账号下创建，但平台 actor 是独立 `[bot]`。
- `CODEOWNERS` 只能写真人 / org team，不能直接写 `app[bot]`；审批人仍是 `@ismaelliang`。
- App 权限只开到仓库级（`Contents` / `Pull requests`），**路径级靠 CI 脚本**。

## 做了什么（按时间线）

### 本地可运行原型（不碰 GitHub）

- 写了 `path_guard.py`：按 actor / 分支检查 diff 路径 + 解析 `CODEOWNERS`。
- 写了 `policy.json`、`CODEOWNERS`、`pre-commit`、`path-guard.yml`、`demo.sh`。
- 跑通 `bash docs/nat-mode/path-guard-proto/demo.sh`：7 组场景（本地 hook、`--no-verify`、直推 main、混推 verify、改 workflow、篡改脚本、假分支名、反向隔离、L0 分支模式）。

### TLA+ 形式化证明

- 写了 `PathGuard.tla`：7 变量、13 动作、2 条安全不变量、5 个可翻转防线常量。
- 写了 6 份 `.cfg`：全开 + 各关一道。
- TLC：全开 **PASS**（34 distinct states）；关任一道都找到最短攻击路径。
- 用 statechart + pele 生成了 SVG / Mermaid 图（见下方「TLA 图片在哪」）。

### 真实 GitHub 落地

- 把 `agent-team-os` 切成 **PUBLIC**（私有 Free 开不了 branch protection）。
- 扫过跟踪文件与历史：未发现 `.env` / `.pem` / `ghp_` / `sk-` 等密钥（`shots/` 飞书截图一并公开）。
- 用 Manifest helper（`manifest_setup.py` + 本机 Chrome）创建并安装两个 App：
  - `ismaelliang-dev-agent`（App ID `6264429`）
  - `ismaelliang-verifier-agent`（App ID `6264442`）
- 私钥落到 gitignored 的 `creds/*.pem`（`chmod 600`）。
- 开引导 PR [#14](https://github.com/ismaelliang/agent-team-os/pull/14) 并合入 `main`：落地 `scripts/path_guard.py`、`.github/path-guard-policy.json`、`.github/CODEOWNERS`、`.github/workflows/path-guard.yml`。
- 配置 `main` 分支保护 + `verify/*` Ruleset。
- 推送级实测 4/4；PR 级实测 #15 绿、#16/#17 红。

## 怎么做（可复现步骤）

### A. 本地沙箱（不碰 GitHub）

```bash
bash docs/nat-mode/path-guard-proto/demo.sh
# 临时仓库在 runs/path-guard-proto/（已被 .gitignore）
```

### B. 重跑 TLA+ / 出图

```bash
# 需要 Node 22+（本机可用 ~/.nvm/versions/node/v22.24.0/bin）
bash docs/nat-mode/path-guard-proto/model/run_tlc.sh
# 再用 pele 把 chart.mmd 渲成 SVG（若 run_tlc 未自动渲）：
# NODE=~/.nvm/versions/node/v22.24.0/bin/node
# REF=~/.claude/plugins/cache/cursor-plugins/pstack/0.15.51/skills/statechart/references/render.md
# $NODE ~/.cache/statechart-tools/pele/render.mjs "$REF" docs/nat-mode/path-guard-proto/model/out-clean/chart.mmd
```

### C. 真实 GitHub（已完成；复现参考）

1. 仓库改 PUBLIC；创建两个 GitHub App（或跑 `python3 docs/nat-mode/path-guard-proto/manifest_setup.py` 打开 `http://127.0.0.1:8765/`）。
2. 私钥放到 `creds/dev-agent.pem`、`creds/verifier-agent.pem`；元数据 `creds/*.json`。
3. 验证身份（不打印 token）：
   ```bash
   python3 docs/nat-mode/path-guard-proto/github_app_token.py \
     --app-id 6264429 --pem creds/dev-agent.pem \
     --repo ismaelliang/agent-team-os whoami
   ```
4. 合入引导 PR #14 后，配置：
   - `main`：禁直推；required check=`check-paths`；Require Code Owner reviews；Dismiss stale approvals
   - Ruleset `protect-verify-branches`：`refs/heads/verify/*` 仅 Admin + verifier App 可 bypass
5. 推送级 / PR 级回归：
   ```bash
   bash docs/nat-mode/path-guard-proto/run_live_push_tests.sh
   bash docs/nat-mode/path-guard-proto/run_live_pr_tests.sh
   ```

## 代码放哪了

### 方法笔记（本仓库 docs，草案，未要求合入流程）

- `docs/nat-mode/path-guard-proto/`
  - `README.md` — 原型目录说明
  - `path_guard.py` — 路径策略检查器源
  - `policy.json` — 角色/分支 allow/deny（原型默认用通用 bot 名）
  - `CODEOWNERS` — 路径 → `@ismaelliang`
  - `pre-commit` — 本地 hook 模板
  - `path-guard.yml` — Actions 模板（从 base 读受信任副本）
  - `demo.sh` — 本地 7 场景沙箱
  - `github_app_token.py` — 用 App ID + PEM 签 1h installation token
  - `manifest_setup.py` — 本机 Manifest 一键创建 App
  - `run_live_push_tests.sh` — 真实推送级 4 测
  - `run_live_pr_tests.sh` — 真实 PR 级 3 测
  - `model/` — TLA+ 源、cfg、view、输出图（见下一章）

### 已合入 main 的正式门禁文件（PR #14）

- `scripts/path_guard.py`
- `.github/path-guard-policy.json`（真实 bot login：`ismaelliang-dev-agent[bot]` / `ismaelliang-verifier-agent[bot]`）
- `.github/CODEOWNERS`
- `.github/workflows/path-guard.yml`

### 密钥与临时产物（勿提交）

- `creds/dev-agent.pem` / `creds/verifier-agent.pem`（`chmod 600`，已 gitignore）
- `creds/dev-agent.json` / `creds/verifier-agent.json`（非密钥元数据：id/slug）
- `runs/path-guard-proto/` — 本地沙箱 bare repo
- `runs/live-github-test/` — 推送级实测临时 clone
- `runs/live-github-pr-test/` — PR 级实测临时 clone
- `runs/path-guard-proto/tlc/` — 早期 TLC raw 输出
- `worktrees/path-guard-setup/` — 引导 PR 用 worktree

## TLA 图片在哪

> 打开方式：用浏览器直接开 `.svg`；或看同目录 `chart.mmd` / `report.md`。  
> 重跑：`bash docs/nat-mode/path-guard-proto/model/run_tlc.sh`（需 Node 22+）。

### 干净模型（五道防线全开 → PASS）

- SVG：`docs/nat-mode/path-guard-proto/model/out-clean/chart.svg`
- Mermaid：`docs/nat-mode/path-guard-proto/model/out-clean/chart.mmd`
- 报告：`docs/nat-mode/path-guard-proto/model/out-clean/report.md`
- TLC：34 states / 98 steps；图 14 states / 34 arrows
- 不变量成立：`TypeOK`、`NoDevTamperedTestInMain`、`NoTamperedGuardInMain`、`NoDeadlock`

### 坏变体：关掉 Ruleset（dev 混推 verify/*）

- SVG：`docs/nat-mode/path-guard-proto/model/out-broken-ruleset/chart.svg`
- Mermaid：`docs/nat-mode/path-guard-proto/model/out-broken-ruleset/chart.mmd`
- 报告：`docs/nat-mode/path-guard-proto/model/out-broken-ruleset/report.md`
- 最短 5 步：`dev 混推 verify/* → 开 verify PR → CI 绿 → 人 Approve → 合入 → 💥 main 测试被篡改`

### 坏变体：关掉 DismissStale（绿灯后偷推）

- SVG：`docs/nat-mode/path-guard-proto/model/out-broken-stale/chart.svg`
- Mermaid：`docs/nat-mode/path-guard-proto/model/out-broken-stale/chart.mmd`
- 报告：`docs/nat-mode/path-guard-proto/model/out-broken-stale/report.md`
- 最短 6 步：`推 src → 开 PR → CI 绿 → 偷改 verification/（旧绿未废）→ Approve → 合入 → 💥`

### 坏变体：关掉 TrustedCI（CI 信任 PR 里的脚本）

- SVG：`docs/nat-mode/path-guard-proto/model/out-broken-ci/chart.svg`
- Mermaid：`docs/nat-mode/path-guard-proto/model/out-broken-ci/chart.mmd`
- 报告：`docs/nat-mode/path-guard-proto/model/out-broken-ci/report.md`
- 最短 5 步：`篡改门禁脚本 → 开 PR → CI 绿 → Approve → 合入 → 💥 main 门禁被篡改`

### 模型源与其它坏配置（有 tlc.out，可再渲 SVG）

- 源：`docs/nat-mode/path-guard-proto/model/PathGuard.tla`
- 视图：`docs/nat-mode/path-guard-proto/model/view.mjs`
- 干净 cfg：`docs/nat-mode/path-guard-proto/model/PathGuard.cfg`
- 坏 cfg：
  - `BrokenNoBranchProt.cfg`（1 步直推 main）
  - `BrokenNoRuleset.cfg`
  - `BrokenUntrustedCI.cfg`
  - `BrokenNoRequiredCheck.cfg`（4 步：无 required check 也能合）
  - `BrokenNoDismissStale.cfg`

### 对照：既有 nat-mode 流程 TLA 图

- 干净：`docs/nat-mode/workflow-model/out-clean/chart.svg`
- 坏变体：`docs/nat-mode/workflow-model/out-broken/chart.svg`

## 真实 GitHub 实测结果

### 推送级（`run_live_push_tests.sh`，4/4）

- `dev` 直推 `main` → `GH006 Protected branch`
- `dev` 推 `verify/dev-hijack` → `GH013 Repository rule violations`
- `dev` 推 `.github/workflows/evil.yml` → `refusing ... without workflows permission`
- `verifier` 推 `verify/smoke` → 允许（Ruleset bypass）

### PR 级（`run_live_pr_tests.sh`）

- [#15](https://github.com/ismaelliang/agent-team-os/pull/15) `ismaelliang-verifier-agent[bot]` 加 `verification/demo_check.py` → `check-paths` **SUCCESS**；自动请求 `@ismaelliang`；`mergeable_state=blocked`（等审批）
- [#16](https://github.com/ismaelliang/agent-team-os/pull/16) `ismaelliang-dev-agent[bot]` 改 `verification/` → `check-paths` **FAILURE**（deny `verification/**`）；Merge 锁死
- [#17](https://github.com/ismaelliang/agent-team-os/pull/17) `ismaelliang-dev-agent[bot]` 篡改 `scripts/path_guard.py` → `check-paths` **FAILURE**（读 `main` 副本仍拦）；Merge 锁死
- 引导 PR [#14](https://github.com/ismaelliang/agent-team-os/pull/14) 已合入 `main`

### 平台对象速查

- 仓库：https://github.com/ismaelliang/agent-team-os
- Ruleset：https://github.com/ismaelliang/agent-team-os/rules/29792144
- Dev App：https://github.com/apps/ismaelliang-dev-agent
- Verifier App：https://github.com/apps/ismaelliang-verifier-agent

## Markmap 打开方式

- 本文件：`docs/nat-mode/path-guard-proto/MARKMAP.md`
- 用本仓库已有 markmap viewer / 任意 Markmap 插件打开上述路径即可。
- 看图时建议同时开：
  - `docs/nat-mode/path-guard-proto/model/out-clean/chart.svg`
  - `docs/nat-mode/path-guard-proto/model/out-broken-stale/chart.svg`（最直观的「绿灯后偷推」攻击）

## 已知边界 / 后续

- 私钥只给外部脚本换短期 token，不要把 `.pem` 交给 agent 会话。
- 私有 Free 仓库没有 branch protection；本演示依赖 PUBLIC。
- `CODEOWNERS` 不能写 `app[bot]`；审批仍是人。
- 本地 `pre-commit` 可被 `--no-verify` 绕过；远端 CI + Ruleset 才是硬防线。
- 若要把本方案写进正式团队协议，需另开 ADR/PR，由人批准后再改 `CHARTER.md` / `GATES.md` / `PROTOCOL.md`。
