# Human-Agent Gates

> 人把控的不是每一行代码，而是**目标、方案、关键合入、发布**这四个决策点。
> Agent 负责生成、检查、汇总；人负责批准与最终责任。

## 1. 门禁地图

| Gate | 名称 | 审批人 | 产物 | 硬规则 |
|---|---|---|---|---|
| **G0** | 目标与范围 | leader / me | 任务卡 + PLAN 摘要 | 没有验收标准不进入设计 |
| **G1** | 方案设计 | **me（技术）** + leader（范围） | SPEC / ADR / 一屏 DESIGN 卡 | **未批准不得写业务代码** |
| **G2** | 代码与证据 | agent reviewer + gatekeeper；关键 PR 由 me 审 | PR + REVIEW + GATE + evidence | 门禁不过不合并；小 feat 可 agent 审，人合并 |
| **G3** | 发布 | me / leader | release PR + 部署证据 | 未批准不 tag、不部署 |

### 什么算“关键 PR”（必须人审）

满足任一条：

- 改契约/接口/数据 schema/时间语义
- 改安全、权限、凭证、部署
- 跨模块或 > 1.5k 行
- 涉及生产/实盘/不可逆操作
- reviewer 标记 `needs-human: architecture|contract|risk`

其余为 small feat：agent reviewer 可给 `pass`，但**合并按钮仍由人点**。

## 2. 问题路由（reviewer 的问题去哪）

| 问题类型 | 先给谁 | 人是否介入 |
|---|---|---|
| 实现 bug / 测试缺失 / 边界 | developer | 否（reporter 汇总即可） |
| 契约/语义/设计歧义 | planner | 是（me 裁定） |
| 架构取舍 / 不可逆风险 | me | 是 |
| 范围/交付时间变化 | leader | 是 |
| nit / 风格 | developer | 否 |

- reviewer **只提问题，不点通过**。
- reporter 给 leader/me 的是**筛选后的摘要**：blocking、需要人决定、已自动修复，不转发全文。
- 设计问题打回 planner，代码问题打回 developer；两者都不直接改对方的域。

## 3. 飞书提醒与审批

> Review 分层、身份模型、merge-bot（简化 Action Broker）、GitLab 对应见 `docs/IDENTITY_AND_EXECUTION.md`。

### 审批事实层级（code as truth）

1. **事实来源**：GitHub/GitLab 的 PR review / merge 记录（`review user`、`merged_by`、`merge_commit_sha`、时间）、commit、tag/release、CI 日志。
2. **本地不维护审批账本**：`BOARD.md` / `KNOWLEDGE.md` 只做团队上下文，不是审批事实；不做持续同步，不存第二份账本。
3. **按需查询**：决策/报告时用 `scripts/query_approvals.py` 直接读平台；平台不可用时 fail closed，不用旧缓存。
4. **通知/意图**：飞书群消息、CC 聊天里的“批准/修改/拒绝”只是沟通，不是最终事实。
5. 非代码门禁（G0/G1）：SPEC/ADR/任务卡必须提交，批准通过其 PR review/merge 记录；**chat-only 不算审批**。
6. 报告如需快照：`query_approvals.py > reports/APPROVALS-<ts>.json`，带时间戳和 `raw_url`；一次性、不回流、不作为事实。

### 飞书的作用

- 到达 G0/G1/G3 或关键 PR 时，reporter 发**一屏卡片 + 文件**到飞书群，包含：
  - task / gate / 变更摘要 / 证据链接 / PR 链接 / **需要你决定什么**
  - 回复：`批准` / `修改` / `拒绝`
- 飞书回复只表达意图；真正审批由人在 GitHub/GitLab 完成 review/merge。
- PR 合并：卡片给 PR 链接和 checks 状态；人点击 GitHub merge。**agent 不自行合并。**
- 审批事实绑定：`gate + task + artifact + commit SHA + 平台账号 + raw_url`。

### 身份

- 用平台账号（`review.user.login` / `merged_by.login` / GitLab `user.username`）作为审批人，不用 commit author。
- agent 可以是 commit author（`developer-agent`），但**人类 merge/review 才是审批**。
- **author ≠ approver**：同一身份不能批准自己的 PR；agent 要在平台 approve，需要独立 App/bot。当前单账号项目不点 approve，人 merge 是事实。
- 当前弱规则：agent 可 push/开 PR/评论；approve/merge/tag 由人或 merge-bot（简化 Action Broker）执行（见 `docs/IDENTITY_AND_EXECUTION.md`）。
- 需要更强身份时：commit signing、SSO、required reviewers、CODEOWNERS。

### 写操作边界（当前弱规则）

- agent：push / 开 PR / 评论 ✅；approve / merge / tag ❌。
- 人：approve / merge / tag ✅；最终责任在人。
- 当前单账号用本机凭证，属于**流程约束**，不是硬权限隔离；硬隔离需 GitHub App / 分支保护 / Pro，暂不做。
- 逐角色权限矩阵见 `TEAM.md` §“Agent 权限矩阵（当前弱规则）”。

### Merge Bot（简化 Action Broker）

- 人在飞书群 @merge-bot：`merge <owner>/<repo>#<pr> [confirm <head_sha_prefix>]`
- bot 校验：发送者 open_id 白名单、PR open、head SHA、checks/gate、confirm SHA；失败 fail closed。
- 通过后：merge（pinned to head SHA）、PR 审计评论、群里回复结果。
- `@` 是审批意图；GitHub merge 记录（`merged_by` + `merge_commit_sha`）是审批事实。
- reviewer 仍只评审；merge-bot 是执行器，不是 approver。关键 PR 必须带 `confirm <head_sha_prefix>`。
- bot 名称可以是 `@agent-team-bridge` 或专用 `@merge-bot`；上面用角色名。

## 4. 角色、权限、隔离（在哪改）

| 角色 | 能写 | 不能做 | 定义位置 |
|---|---|---|---|
| planner | SPEC/ADR/任务卡/PLAN | 写业务代码、点通过、合并 | `agents/planner/` |
| developer | `src/`、`tests/`、worktree commit | 改团队协议、合并、审批 | `agents/developer/` |
| reviewer | `reviews/` | 改代码、跑 pytest、审批 | `agents/reviewer/` |
| gatekeeper | `reports/GATE-*`、`evidence/` | 改代码、改验收标准、审批 | `agents/gatekeeper/` |
| reporter | `BOARD.md`、`reports/PROGRESS-*`、飞书卡片 | 写代码、审批 | `agents/reporter/` |
| me | 最终合并/发布/裁定 | — | 人 |
| leader | 批目标/范围/发布 | 不审实现细节 | 人 |

- 权限：`profile.yaml` 的 `allowed_tools` / `permission_mode`，runner 转成 `--allowedTools`。
- 隔离：一个任务一个 worktree；生产环境再加独立 OS 用户/容器、只读凭证、独立 git 身份。
- 修改角色：改 `agents/<role>/{profile.yaml,IDENTITY,SOUL,AGENTS,TOOLS,USER}`；下一次 `teamctl brief` 自动生效。
- 当前弱规则：agent 可 push/开 PR/评论；approve/merge/tag 只能由人或 merge-bot（简化 Action Broker）执行。

## 5. 流程怎么改（meta）

流程本身就是版本化代码：

| 想改什么 | 改哪里 | 怎么验证 |
|---|---|---|
| 增加一个人工审核节点 | 本文件 + `PROTOCOL.md` + reporter 卡片模板 | 跑一个任务，确认卡在节点 |
| 改 reviewer 的检查方法 | `agents/reviewer/AGENTS.md` + `TOOLS.md` + `reviews` 模板 | 下一轮 REVIEW 是否覆盖新项 |
| 改某个 agent 权限 | `agents/<role>/profile.yaml` 的 `allowed_tools` | runner dry-run 看 `--allowedTools` |
| 改问题路由 | 本文件 §2 + `PROTOCOL.md` 交接表 | 构造一类问题看它去哪 |
| 改审批人 | 本文件门禁表 + `CHARTER.md` RACI | `query_approvals.py` / 平台 review/merge |
| 改 review 分层 / 是否要 GitHub approve | 本文件 §3 + `PROTOCOL.md` §4 + `docs/IDENTITY_AND_EXECUTION.md` | 跑一个 PR 看 check/review/merge |
| 改 merge-bot / 代执行 / 凭证 | `docs/IDENTITY_AND_EXECUTION.md` + merge-bot 配置 | 用测试 PR 验证 head SHA 绑定 / fail closed |
| 改流程本身 | 提一个 `docs/adr/process-*.md`，人批准后 commit | git 可回滚 |

原则：**流程变更=代码变更**，走 PR/commit，人批准；agent 只能提议，不能自己改门禁。

## 6. 人怎么把控目标

1. 任务卡写死 **goal / non-goals / acceptance**，由人确认（G0）。
2. 设计卡（G1）必须先说清：架构、技术选型、接口/契约、备选、风险、验证方式。
3. 每个 slice 只做验收标准内的事；范围变更必须回到 G0。
4. 人只看 **架构 + 每次验证结果 + 遗留风险**；代码细节由 agent reviewer/gatekeeper 过滤。
5. 证据包：PLAN/SPEC/ADR/REVIEW/GATE/DELIVERY + commit SHA + 命令输出。
