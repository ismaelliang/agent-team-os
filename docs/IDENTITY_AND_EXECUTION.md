# 身份、Review 与平台执行

> 事实在 Git/GitHub/GitLab：PR review / merge、commit、tag/release、CI 日志。
> 本地不维护审批账本，不做持续同步；当前弱规则：agent 可 push/开 PR/评论，approve/merge/tag 由人。

## 1. Review 分层

| 层 | 谁做 | 需要平台写权限 | 产物 / 事实 |
|---|---|---|---|
| 本地 reviewer agent（LLM） | 独立 session 读 diff/commit | 否 | `reviews/REVIEW-*.md`（语义评审，不是 approval） |
| 平台 review / approve | 人 / reviewer App | 是 | PR review 记录（平台事实） |
| GitHub Actions `agent-review` | 确定性脚本 | `GITHUB_TOKEN`（`github-actions[bot]`） | 评论 + label（门禁，不是 approval） |
| 人类 merge | me / leader | 是 | `merged_by` + `merge_commit_sha`（事实） |

- 小 feat：本地 reviewer + CI + agent-review 作为门禁，人 merge。
- 关键 PR：人类 review/approve 后再 merge。
- “review”不等于“必须在 GitHub 点 Approve”；本地语义评审 + 平台合并事实同样成立。
- agent 要在 GitHub 上 approve：需要独立身份；是否计入 required reviews 取决于仓库/组织设置。

## 2. 身份模型（author ≠ approver）

| 模型 | Author | Reviewer | Approver / Merge | 需要 GitHub App |
|---|---|---|---|---|
| L0（当前单账号） | `developer-agent`（commit/push/PR；平台 actor 取决于凭证） | 本地 reviewer + Actions 评论 | 人 review/merge | 0 |
| 一个 App + 人 | developer App | 本地 reviewer + Actions bot | 人 | 1 |
| 两个 App | developer App | reviewer App | 小 feat：reviewer App；关键：人 | 2 |
| Service Account | service account | 人 / 本地 | 人 | 0（看政策） |

- 同一身份不能批准自己的 PR；agent 要 approve，reviewer 必须和 author 不同身份。
- 公司一般不给 bot 单独开 Git 用户账号：用 GitHub App（不是用户账号）或 service account；GitLab 用 Project/Group Access Token / CI_JOB_TOKEN。
- GitHub App 权限建议：Contents / Pull requests / Issues 按需写；Metadata / Actions 只读；不给 Administration。
- 凭证类型：
  - PAT / OAuth token：人的身份；长期凭证；只放 vault / broker，不进 agent。
  - GitHub App installation token：身份是持久的 `app[bot]`；token 有效期约 1 小时，broker 用 App 私钥按需刷新；推荐自动化身份。
  - GitHub Actions `GITHUB_TOKEN`：`github-actions[bot]`；workflow 内自动注入；按 `permissions` 限量。
  - GitLab：Project/Group Access Token（项目 bot 身份）、CI_JOB_TOKEN（pipeline 内）。
- 当前项目：不建 App；agent 用本机凭证 push/开 PR（平台 actor 可能是用户）；人 review/merge；`merged_by=ismaelliang` 是审批事实；本地 reviewer + Actions 评论。

## 3. Action Broker（可选的代执行机制）

**定义**：可选服务/CLI，持有高权限凭证，代理 agent 执行 merge/approve/tag 等人工授权动作；当前弱规则不启用，push/PR 由 agent 直接执行。

**原则**：

- 弱规则下 agent 用本机凭证（技术上可 merge，但流程禁止）；若启用 broker，broker 的 token 不进 prompt、日志、agent 环境。
- 请求必须结构化：action + repo + PR + `expected_head_sha` + gate + 请求人。
- broker 校验：请求人白名单（飞书 user_id / 人类账号）、PR 当前 head SHA 与卡片一致、CI / agent-review 绿、gate 匹配、动作白名单、幂等。
- 失败 fail closed；不猜、不重试写操作。
- 审计：PR 评论“app/agent 代 @user 执行，Feishu msg …”或 delegation 日志；平台事实仍是 `merged_by` / review。
- 身份选择：
  - 要平台记录“人”：broker 用人的 fine-grained PAT（需公司政策允许），或人自己 merge。
  - 公司不给 bot 账号：用 GitHub App（`app[bot]`）或 service account；平台记录 bot。
  - CI 内：`GITHUB_TOKEN`。
- 当前未实现；当前项目人手动 merge，不需要 broker；agent 可 push/开 PR。

## 4. GitLab 对应

| GitHub | GitLab |
|---|---|
| PR | Merge Request (MR) |
| GitHub Actions | GitLab CI/CD（`.gitlab-ci.yml`） |
| PAT / GitHub App | PAT / Project/Group Access Token / CI_JOB_TOKEN |
| `merged_by` | `merge_user` / MR approvals |
| branch protection | protected branches + approval rules |
| Action Broker | 同一 broker，换 GitLab API adapter |

## 5. 平台限制

- 私有 Free repo 的 branch protection/rulesets 不可用（403）；CI/agent-review 会跑但不强制。
- 单账号不能自批；人 merge 是当前审批事实。
- 要强制 review/双身份：public / Pro + App/bot。

## 6. 本地不维护审批账本

- 审批事实查询：`scripts/query_approvals.py` 按需读平台；平台不可用 fail closed。
- 报告快照：`reports/APPROVALS-<ts>.json` 一次性、不回流、不作为事实。
- 不做持续同步、不做第二份账本。
