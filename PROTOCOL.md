# Team Protocol

## 1. 消息信封

所有 agent / 人之间的正式消息使用同一 JSON 信封，写入 `bus/messages.jsonl`，并由 Bridge 映射为飞书卡片。

```json
{
  "id": "M-1a2b3c4d",
  "ts": "2026-12-14T10:30:00+08:00",
  "sender": "planner",
  "recipients": ["leader", "me"],
  "type": "PLAN",
  "task": "T-001",
  "commit": null,
  "artifact": "docs/plans/PLAN-001.md",
  "body": "Plan v1 ready for approval",
  "approval_required": true
}
```

字段规则：

- `sender`：角色 id 或人类 id（`me` / `leader`）。
- `recipients`：角色/人列表；`team` 表示全员。
- `type`：`PLAN` / `PROGRESS` / `REVIEW` / `GATE` / `DELIVERY` / `BLOCKED` / `APPROVAL` / `NOTE`。
- `artifact`：项目产物写相对产品 repo 的路径（如 `docs/plans/PLAN-001.md`）；团队报告写相对 team repo 的路径（如 `reports/PROGRESS-001.md`）；消息只放指针，不复制长文。
- `commit`：产品 repo 的短 SHA；没有则为 `null`。
- `approval_required`：只有人可处理；agent 不得代点。

## 2. 任务卡

路径（产品 repo）：`docs/tasks/T-<id>-<slug>.md`。必须包含：

```markdown
# T-001 <title>

Status: planning | ready | doing | review | gate | done | blocked
Owner: <role>
Reviewer: <role>
Gate: <role>
Worktree: <path or "n/a">

## Goal
一句话说明可验证的结果。

## Inputs
依赖的规格、数据、凭证、上游任务。

## Outputs
代码、测试、报告、部署件。

## Acceptance
A1..An，每条都必须可执行、可观察。

## Non-goals
明确不做什么。

## Open questions
待确认项；默认值与影响。

## Links
SPEC / ADR / reports / commits。
```

## 3. 报告模板

### PLAN（planner）

- 目标与范围（一段话）
- 任务分解（表格：id / 内容 / owner / 验收 / 依赖）
- 架构决策与备选（链接 ADR）
- 风险与待确认项
- 需要 leader 决定什么（列出选项、默认建议与影响；不限制条数）

### PROGRESS（reporter）

- 本周期完成（task / commit / artifact）
- 门禁状态（unit / replay / crash / live）
- 阻塞与风险
- 下一步
- 需要 leader 决定什么（没有就写“无”）

### REVIEW（reviewer）

- 审查范围（commit / 文件）
- must-fix（file:line + 证据 + 建议）
- should-fix
- nit
- 结论：`blocked` / `pass-with-issues` / `no-blocking-issues`（**不是 approval**）

### GATE（gatekeeper）

- 检查项 / 命令 / 结果 / 证据路径
- 失败项与复现命令
- 结论：`pass` / `fail`（**不是 approval**）

### DELIVERY（reporter）

- 交付物清单（代码、测试、部署件、runbook）
- 架构变更摘要
- 验收证据（gate / live run / server acceptance）
- 遗留风险与已知限制
- 回滚方案
- 需要 leader 批准的事项

## 4. 审批协议

1. 只有 `me` 和 `leader` 在人类白名单中。
2. 审批事实必须绑定：平台 review/merge 记录 + artifact + commit SHA。
3. **本地不维护审批账本**，不写 `bus/approvals.jsonl`；决策/报告时用 `scripts/query_approvals.py` 按需查询平台。
4. 飞书侧：审批卡片/回复只做通知与意图表达；真正审批由人在 GitHub/GitLab 完成 review/merge。
5. **agent 不能调用 approve**；reviewer / gatekeeper 的“通过”只是证据，不是审批。
6. **事实以代码平台为准**：PR review / merge（`review user`、`merged_by`、`merge_commit_sha`）、commit、tag/release、CI 日志是事实。
7. 飞书/CC 聊天里的“批准/修改/拒绝”只是意图/通知；最终审批必须以平台记录为准。
8. 审批人身份用平台账号，不用 commit author；agent 可以 author，人类 review/merge 才是审批。
9. 平台不可用时 fail closed：不得用旧快照/旧缓存代替事实。报告快照写入 `reports/APPROVALS-<ts>.json`，带 `raw_url`，一次性、不回流。
10. Review 分层、身份模型（author ≠ approver）、平台审批、GitLab 对应见 `docs/IDENTITY_AND_EXECUTION.md`。
11. 当前弱规则：被授权的 agent（默认 developer）可 push/开 PR；不点 approve；merge/approve/tag 由人在 GitHub 网页完成；群只发 @ + 链接。
12. PR 通知：`pr-notify` workflow 在 opened/synchronize/checks 完成时自动发 @ + PR 链接；不做群内 merge 命令。

## 5. 共享信息协议

- **单写者**：见 `TEAM.md` 的表。
- **append-only**：`docs/KNOWLEDGE.md`、`DECISIONS.md`、`bus/messages.jsonl`；修订用新条目，不改历史。审批事实不落本地账本。
- **链接而非复制**：消息里写 artifact 路径 / commit SHA；避免多份真相。
- **上下文 brief**：agent 启动时由 `teamctl brief` 生成；不得把整段群聊作为 prompt。
- **冲突处理**：两个 agent 需要改同一文件时，先由 planner 拆任务/调整 owner；禁止同时写。

## 6. 交接协议

```
planner --PLAN--> me/leader (approval)
me --assign--> developer
developer --PROGRESS + commit--> reviewer
reviewer --REVIEW--> developer / me
developer --fix--> gatekeeper
gatekeeper --GATE--> me
me --merge--> (main)
reporter --PROGRESS / DELIVERY--> leader (approval)
```

- developer 提交前必须自测；不得把“agent 说能跑”当证据。
- reviewer 的 must-fix 未关闭，不得进入 gate。
- gatekeeper 的 fail 未修复，不得合入/部署。
- reporter 的交付报告必须附 gate 与 live run 证据。
- 被授权的 agent（默认 developer）可 push/开 PR/评论；approve/merge/tag 由人在 GitHub 网页完成；飞书 @ 只做通知 + 链接，平台 merge 记录是事实。

## 7. 状态与命名

> 项目文档位于产品 repo `docs/`；团队报告（PROGRESS / DELIVERY）位于 team repo `reports/`。

- 任务：`T-001`、`T-002`…
- 计划：`docs/plans/PLAN-001.md`
- 进度（team）：`reports/PROGRESS-001.md`（可加日期后缀）
- 评审：`docs/reviews/REVIEW-T-001.md`
- 门禁：`docs/reports/GATE-T-001.md`
- 交付（team）：`reports/DELIVERY-001.md`
- 证据：`docs/evidence/T-001/<name>.txt|json`

## 8. 失败与事故

- **blocked**：发 `BLOCKED` 给 `me`，附已尝试项、需要的决定、最晚回复时间。
- **门禁失败**：gatekeeper 阻断；developer 修复；不得降低标准或跳过检查。
- **生产事故**：先停服务、保留现场（日志/状态文件/最后 JSONL），再定位；回滚按 runbook。
- **agent 越权**：立即停该 agent 的 session；review 其工具调用记录；在 `docs/RISKS.md` 登记并收紧权限。
- **平台不可用**：fail closed，不得用旧快照/缓存冒充审批事实。
