# Facts Sources

## 权威事实（facts）

| 区块 | 来源 | 关键字段 |
|---|---|---|
| merged PRs | GitHub `GET /repos/{repo}/pulls?state=closed` + `/pulls/{n}` | `number`, `title`, `merged_at`, `merged_by.login`, `merge_commit_sha`, `base.ref`, `head.ref`, additions/deletions |
| open PRs | GitHub `GET /repos/{repo}/pulls?state=open` | `number`, `title`, `head.sha`, `base.ref`, `labels`, reviews, check-runs |
| reviews | GitHub `GET /repos/{repo}/pulls/{n}/reviews` | `user.login`, `state`, `submitted_at`, `html_url` |
| checks | GitHub `GET /repos/{repo}/commits/{sha}/check-runs` | `name`, `status`, `conclusion`, `html_url` |
| releases | GitHub `GET /repos/{repo}/releases` | `tag_name`, `name`, `created_at`, `html_url` |
| commits | GitHub `GET /repos/{repo}/commits?sha={branch}&since=&until=` | `sha`, message, author, date |
| team PRs | 同上，作用于 `team_repo` | merged/open PRs |
| local git | `git -C <product_dir> log --since --until` | `sha`, author, date, subject |
| tasks | `tasks/*.md` | title, Status, Owner, Reviewer, Gate |
| gates/reviews | `reports/GATE-*.md`, `reviews/REVIEW-*.md`, `reports/PLAN-*.md` | path, mtime, heading |

## 上下文（context，不是审批事实）

| 区块 | 来源 | 说明 |
|---|---|---|
| feishu_context | Feishu `GET /im/v1/messages`（chat） | 期间群消息；只做讨论/阻塞上下文；截断正文 |
| runs | `runs/*.json` | agent 运行记录：role/task/elapsed/cost/result 摘要/session_id |
| bus_context | `bus/messages.jsonl` | 本地协调消息；旧流程数据；不作为审批事实 |

## 项目目标

- 产品 repo：`docs/SPEC.md`、`docs/adr/`、`docs/process/`（来自 `projects.yaml` 的 `goal_files`）。
- team repo：`CHARTER.md`、`BOARD.md`、`reports/PLAN-*`、`tasks/*.md`。
- 里程碑映射：任务卡/PLAN 的 slice/里程碑 ↔ GitHub merged PR/commit/gate 证据。

## 边界

- 审批事实只认 GitHub review/merge；飞书/聊天/agent 说的“批准”不算。
- 报告是派生快照，不回写事实；平台不可用 fail closed。
- 不复制长日志/整段群聊；只放摘要 + 链接/SHA。
- 不在群里发 merge 命令；群只发 @ + 链接/文件。
