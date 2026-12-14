# GitHub 工作流实践记录

## Live repo

- 产品 repo：https://github.com/ismaelliang/qt-snapshot-recorder （private）
- 分支：`main` / `develop` / `feat/T-002` / `release/2026.12` / `chore/backmerge-v0.1.0`
- PR #1：`feat/T-002` → `develop`，已合并（merge commit `d6c758a`）
- PR #2：`release/2026.12` → `main`，已合并（`d1e0f1b`），tag `v0.1.0`
- PR #3：`chore/backmerge-v0.1.0` → `develop`，回灌发布提交
- Release：https://github.com/ismaelliang/qt-snapshot-recorder/releases/tag/v0.1.0

## 分支模型

| 分支 | 用途 | 门禁 |
|---|---|---|
| `main` | 生产/发布历史 | CI + agent review + 人类发布审批 |
| `develop` | 集成分支 | CI + agent review + 人类合并 |
| `feat/<task>` | 单个可验证变更 | PR → develop |
| `release/<YYYY.MM>` | 发布稳定化 | PR → main，打 tag |
| `hotfix/<incident>` | 生产紧急修复 | PR → main + 回灌 develop |

## 三层门禁

1. **CI（`ci.yml`）**：干净环境 `pip install -e .[test]` → 28 tests → CLI 契约。
2. **Agent 分身（`agent-review.yml`）**：GitHub Actions 的确定性评审，检查 commit 规范、`src/` 是否带测试、PR 体积、Test evidence、secret 扫描；在 PR 留评论 + label。**不是 approval**。
3. **人类负责人**：本地 reviewer agent（LLM）已做过语义评审；最终由人在 PR 上完成合并/发布审批。责任挂在人身上。

### Review vs Approve

- 本地 reviewer agent（LLM）做语义评审（不需要 GitHub 身份）。
- GitHub Actions `agent-review` 只发评论/label（`github-actions[bot]`，不是 approval）。
- 平台 review/approve 需要身份；当前单账号不能自批，所以不点 approve，人 merge 是审批事实。
- 当前弱规则：被授权的 agent（默认 developer）可 push/开 PR/评论；merge/approve/tag 由人在 GitHub 网页完成；群只发 @ + PR 链接。
- 需要 agent approve 小 feat 时：author 与 reviewer 必须是不同身份（两个 GitHub App/bot）。
- 详见 `IDENTITY_AND_EXECUTION.md`。

## 已实践的方法

- Git worktree 隔离（developer 在 `.worktrees/T-002`，不碰主检出）
- Conventional Commits + 1–1.5k 行/commit
- PR 模板（Summary / Changes / Test evidence / Risk & rollback / Checklist）
- CODEOWNERS
- release 分支 + tag + GitHub Release
- 发布后 back-merge `main` → `develop`
- CI + agent review 双门禁
- 证据包（`docs/reports/GATE-T-002.md`、`docs/evidence/T-002/`、review 文件）
- 上下文编译器（`teamctl brief`）+ 角色 profile
- 本地 reviewer agent 先 block（M1/M2）→ developer 修复 → 复审 pass-with-issues → gatekeeper PASS

## PR 通知自动化

- Workflow：`.github/workflows/pr-notify.yml`
- 触发：`pull_request` opened / synchronize / ready_for_review；等待 `ci`/`agent-review` 完成后补发一次“checks 完成”。
- 内容：@审批人 + PR 链接 + head SHA + checks 状态；**不包含 merge 命令**。
- 审批：在 GitHub 网页 review/merge；`merged_by` 是事实。
- Secrets：`LARK_APP_ID` / `LARK_APP_SECRET` / `FEISHU_CHAT_ID` / `FEISHU_ME_OPEN_ID`，存 GitHub Secrets。

## 平台限制（务必知道）

### 1. 私有 repo + GitHub Free：没有 branch protection / rulesets

- API 返回：`Upgrade to GitHub Pro or make this repository public to enable this feature.` (403)
- 当前 CI / agent review **会真实运行并显示在 PR 上**，但 GitHub 不会强制阻止绕过；靠流程和人工检查。
- 解决方案：
  1. 建一个 **public sandbox repo** 专门练分支保护（推荐；真实产品 repo 保持 private）
  2. 把当前 repo 改 public（代码公开，免费可用 branch protection）
  3. 升级 GitHub Pro/Team（私有 repo 可用保护）
  4. 保持 advisory 门禁（当前状态）

### 2. 单 GitHub 账号：无法“agent 批准、人类批准”双身份

- GitHub 不允许作者批准自己的 PR。
- 当前：agent 分身只发评论 + label（`agent-review:pass`），人类合并即最终审批。
- 公司一般不给 bot 单独开 Git 用户账号：用 GitHub App（不是用户账号）或 service account；GitLab 用 Project/Group Access Token / CI_JOB_TOKEN。
- 要 agent 在平台 approve：reviewer 需要与 author 不同的独立身份（第二个 App/bot）；是否计入 required reviews 取决于仓库设置。
- 弱规则下群只做通知：PR opened/synchronize/checks 完成时 `pr-notify` workflow 发 @ + 链接；merge 由人在 GitHub 点。
- 当前项目：不建 App；被授权的 agent（默认 developer）用本机凭证 push/开 PR（平台 actor 可能是用户）；人 review/merge；`merged_by=ismaelliang` 是审批事实。

## 下一步可选

- 选 branch protection 方案（public sandbox / public repo / Pro / advisory）
- 需要时用 GitHub App 做 reviewer 身份（不用单独 Git 用户账号），落地“agent approve 小 feat、人类 approve 关键 PR”
- 把本地 LLM reviewer 接成 GitHub Action（用 DeepSeek API），做语义评审而不只是确定性检查
- 演练 hotfix 流程
- 把 team repo 也推到 GitHub（private），让团队 OS 可远程协作
