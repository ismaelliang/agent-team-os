# 身份、Review 与平台执行

> 事实在 Git/GitHub/GitLab：PR review / merge、commit、tag/release、CI 日志。
> 本地不维护审批账本，不做持续同步；当前弱规则：被授权的 agent（默认 developer）可 push/开 PR/评论，approve/merge/tag 由人。

## 1. Review 分层

| 层 | 谁做 | 需要平台写权限 | 产物 / 事实 |
|---|---|---|---|
| 本地 reviewer agent（LLM） | 独立 session 读 diff/commit | 否 | `docs/reviews/REVIEW-*.md`（语义评审，不是 approval） |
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
- 当前项目：不建 App；被授权的 agent（默认 developer）用本机凭证 push/开 PR（平台 actor 可能是用户）；人 review/merge；`merged_by=ismaelliang` 是审批事实；本地 reviewer + Actions 评论。

## 3. 人类审阅与合并

- review/merge 在 GitHub/GitLab 网页完成；群只发 @ + PR 链接。
- 被授权的 agent（默认 developer）可 push/开 PR/评论；不 approve/merge/tag。
- `merged_by` / review 记录是审批事实；单账号不点 approve，人 merge 是事实。
- 需要 agent approve 小 feat 时，再单独引入 reviewer App/身份；当前不做。
- PR 通知由 `pr-notify` workflow 发 @ + 链接，不做群内 merge 命令。

## 4. GitLab 对应

| GitHub | GitLab |
|---|---|
| PR | Merge Request (MR) |
| GitHub Actions | GitLab CI/CD（`.gitlab-ci.yml`） |
| PAT / GitHub App | PAT / Project/Group Access Token / CI_JOB_TOKEN |
| `merged_by` | `merge_user` / MR approvals |
| branch protection | protected branches + approval rules |
| 人类 review/merge | `merge_user` / MR approvals |

## 5. 平台限制

- 私有 Free repo 的 branch protection/rulesets 不可用（403）；CI/agent-review 会跑但不强制。
- 单账号不能自批；人 merge 是当前审批事实。
- 要强制 review/双身份：public / Pro + App/bot。

## 6. 本地不维护审批账本

- 审批事实查询：`scripts/query_approvals.py` 按需读平台；平台不可用 fail closed。
- 报告快照：`reports/APPROVALS-<ts>.json` 一次性、不回流、不作为事实。
- 不做持续同步、不做第二份账本。
