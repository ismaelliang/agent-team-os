# 团队拓扑

## 人

| 角色 | 人 | 职责 | 决策权 |
|---|---|---|---|
| `me` | 你 | owner / developer：与 agent 协作、评审、合入、最终责任 | 批准合入、技术取舍、对外承诺 |
| `leader` | 你的 leader | 只接收与批准：计划、里程碑、feat 级提交、交付报告 | 批准计划、范围变更、里程碑、交付 |

leader 不读代码、不做具体实现；reporter 负责把信息压缩成一屏可决策的卡片。

## Agent 员工

| id | 职责 | 主要产物 | 明确不能做 |
|---|---|---|---|
| `planner` | 需求澄清、架构、计划、任务拆分 | `docs/SPEC.md`、ADR、`tasks/*.md`、`reports/PLAN-*` | 不写业务代码、不点通过、不合并 |
| `developer` | 在独立 worktree 实现一个可验证变更 | 代码、测试、PR、`reports/PROGRESS-*` | 不改团队协议、不合并、不点通过 |
| `reviewer` | 独立评审 diff 与契约 | `reviews/REVIEW-*`、问题清单 | 不修代码、不点通过、不替 gate 做自动化检查 |
| `gatekeeper` | 单测/回放/崩溃恢复/部署验收 | `reports/GATE-*`、`evidence/*` | 不实现功能、不做语义裁定、不点通过 |
| `reporter` | 对 leader 汇报、维护 BOARD | `reports/PROGRESS-*`、`reports/DELIVERY-*`、飞书卡片 | 不写代码、不裁定、不批准 |
| `merge-bot`（ops） | 受控 merge 执行器：只执行人类 @ 的 merge 命令 | PR 审计评论、`reports/MERGE-*` | 不写业务代码、不评审、不自行 merge |

## Agent 权限矩阵（当前弱规则）

| Agent | 可写范围 | commit | push | 开 PR | 评论/label | approve | merge | tag |
|---|---|---|---|---|---|---|---|---|
| planner | SPEC/ADR/tasks/PLAN | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| developer | src/tests/config/PROGRESS | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| reviewer | reviews | ✅ | ✅（仅 reviews） | ✅（仅 reviews） | ✅ | ❌ | ❌ | ❌ |
| gatekeeper | GATE/evidence | ✅ | ✅（仅证据） | ✅（仅证据） | ✅ | ❌ | ❌ | ❌ |
| reporter | BOARD/PROGRESS/DELIVERY | ✅ | ✅（仅报告） | ✅（仅报告） | ✅（含飞书） | ❌ | ❌ | ❌ |
| merge-bot | PR/checks | ❌ | ❌ | ❌ | ✅（审计评论） | ❌ | ✅（仅人类 @ 命令） | ❌ |
| me / leader | — | — | — | — | — | ✅ | ✅ | ✅ |

- **弱规则**：不启用完整 Action Broker：用 merge-bot 作为简化执行器；不做硬权限隔离。agent 用本机凭证 push/PR，平台 actor 可能是人。
- **硬规则**：approve/merge/tag 只有人或 merge-bot 可做；作者不能自批。
- 每个 agent 只能改自己的可写范围；reviewer/gatekeeper 不改代码。

### Merge Bot 流程（简化）

1. 人在群里 @merge-bot：`merge <owner>/<repo>#<pr> [confirm <head_sha_prefix>]`
2. bot 校验：发送者 open_id、PR open/head SHA、checks/gate、confirm SHA；失败 fail closed。
3. 通过后 merge（pinned to head SHA）+ PR 审计评论 + 群里回复。
4. `@` 是意图；GitHub merge 记录是审批事实。
- merge-bot 可以是独立 ops bot，也可以复用 reviewer bot；建议独立，保持评审与执行分离。
- bot 名称可以是 `@agent-team-bridge` 或专用 `@merge-bot`；上面用角色名。

## 一张图

```
飞书群 / 话题
  ├─ @planner-bot    -> planner    -> SPEC / ADR / 任务卡 / 计划卡
  ├─ @dev-bot        -> developer  -> worktree + commits + 自测
  ├─ @review-bot     -> reviewer   -> 只提问题（must/should/nit）
  ├─ @gate-bot       -> gatekeeper -> 门禁证据 / pass-fail / 发布验收
  └─ @reporter-bot   -> reporter   -> 计划/进度/交付卡 + 审批追踪
          │
          ▼
  Bridge Daemon（服务器，systemd 常驻）
    ├─ 路由：群/话题/@mention -> agent profile
    ├─ 会话：SQLite 记录 thread <-> session_id
    ├─ 队列：一个 worktree 同时只跑一个任务
    ├─ 执行：按需拉起 `claude -p`，可 --resume
    └─ 回传：stream-json -> 飞书卡片
          │
          ▼
  共享事实
    ├─ 产品 repo：代码 + 测试 + PR/merge（平台事实）
    ├─ team repo：CHARTER / PROTOCOL / BOARD / KNOWLEDGE / REPORTS
    └─ agent 私有 MEMORY：个人笔记，不是决策依据
```

## Bot、CLI、Server 的边界

- **Bot**：飞书侧身份入口（app_id、头像、群成员）。不执行代码。
- **CLI**：真正的执行进程。由 Bridge 按任务/会话拉起，任务结束即退出；需要续聊时用 `--session-id` / `--resume`。
- **Bridge**：唯一需要 7×24 的进程。systemd 守护；重启后从会话库恢复。
- **Server**：Bridge 放在一直在线的服务器；产品 repo、worktree、conda 环境在同一台机器。交易凭证与 agent 环境隔离，agent 不拿实盘下单权限。
- **不要**为每个 bot 常开一个 CLI：状态、并发、升级都难管。一个 bot 也可以路由多个角色；一个角色也可以有多个 bot（例如 planner 与 reporter 分开）。

## 平台执行与身份

- 审批事实：GitHub/GitLab 的 PR review/merge、commit、tag/release、CI。
- 本地 bus/飞书只是协调/通知；不维护审批账本。
- 当前弱规则：agent 可 push/开 PR/评论；approve/merge/tag 由人或 merge-bot 执行。
- 身份模型（单账号、App、双 App、service account）与 GitLab 对应：`docs/IDENTITY_AND_EXECUTION.md`。

## 共同信息怎么做到“共享但不污染”

1. **真相层级**（见 `README.md`）：代码+测试 > team 文档 > 飞书消息 > 私有记忆。
2. **单写者**：
   - `BOARD.md`：reporter / 生成脚本；
   - `KNOWLEDGE.md`：planner；
   - `DECISIONS.md`：planner；
   - `reports/PLAN-*`：planner；`PROGRESS-*` / `DELIVERY-*`：reporter；`REVIEW-*`：reviewer；`GATE-*`：gatekeeper；
   - 产品代码：developer。
3. **上下文编译器**：`teamctl.py brief --role X --task T-001` 只组装该角色需要的最小上下文，不把整个群聊塞进 prompt。
4. **消息即指针**：飞书消息只放结论 + 链接 + SHA + 证据路径，不复制长文档。
5. **私有记忆**：每个 agent 的 `MEMORY.md` 只写自己的经验；共享知识必须经 planner 审核后进 `KNOWLEDGE.md`。

## 角色差异怎么落地

| 维度 | 做法 |
|---|---|
| 身份 | `agents/<role>/IDENTITY.md`；独立飞书 bot；独立 git author |
| 行为 | `SOUL.md` + `AGENTS.md` |
| 权限 | `profile.yaml` 的 `allowed_tools` / `permission_mode`；生产环境再加 OS 用户或容器 |
| 工作区 | developer 用独立 worktree；reviewer/gatekeeper 只读主检出或只读副本 |
| 记忆 | `agents/<role>/MEMORY.md`；共享知识只读 |
| 汇报线 | `profile.yaml` 的 `reports_to`；RACI 在 `CHARTER.md` |
| 审批 | `can_approve: false` 全员；只有 `me` / `leader` 能批准；push/PR 可 agent，approve/merge/tag 走人或 merge-bot |
