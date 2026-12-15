# Agent Team OS

> 总计划/代号索引：`INDEX.md`；查代号：`python scripts/lookup_id.py <ID>`。

这是“AI 员工团队”的操作系统，不是产品代码。产品仓在 `../qt-snapshot-recorder`。

> 项目级文档（tasks / plans / KNOWLEDGE / RISKS / GATE / REVIEW / evidence / daily·weekly·monthly reports）位于产品 repo `docs/`；本 repo 只保留团队协议、角色档案、团队报告（PROGRESS / DELIVERY）。下文 `docs/...` 均指产品 repo 的路径。

## 解决的问题

1. 群里放 bot，不等于每个 bot 常开一个 CLI。这里是 **一个 Bridge + 按任务拉起 CLI** 的团队运行层。
2. 多个 agent 需要共享同一套事实，又不能互相污染。这里用 **真相层级 + 单写者 + 上下文编译器**。
3. 每个 agent 像员工一样有角色、权限、记忆、汇报线。这里用 **profile + RACI + 工具白名单 + 独立 worktree**。
4. leader 不做具体事，只接收计划、进度、feat 提交、交付报告。这里用 **reporter + 审批卡 + 证据包**。

## Human-Agent 协作流程（角色、权限、触发与人的参与）

> 这是团队协作的**操作地图**：事实以 `agents/*/profile.yaml`、`scripts/run_agent.py`、`GATES.md`、`PROTOCOL.md` 与 GitHub 平台记录为准。本文档是接近权威的参考；角色/流程变更走 PR 并人工审批。

### 角色与当前权限（来自 `agents/<role>/profile.yaml`）

| Agent | 职责 | workdir | 当前 `allowed_tools` 要点 | 当前限制 / `denied_tools` | can_approve / can_merge |
|---|---|---|---|---|---|
| **planner** | 需求澄清、SPEC/ADR、任务拆分、计划 | `../qt-snapshot-recorder` | Read/Grep/Glob/Write/Edit；只读 git log/diff/status；python/pytest | 禁 git push、rm、sudo | false / false |
| **developer** | 独立 worktree 实现、自测、commit/PR | `../qt-snapshot-recorder` | Read/Grep/Glob/Write/Edit；git、gh pr create/view/checks；pytest、python、ruff | 禁 gh pr merge、sudo、ssh | false / false |
| **reviewer** | 独立审查 diff/契约/验收，提问题 | `../qt-snapshot-recorder` | Read/Grep/Glob/Write（Write 无路径限制，规范约定只写 REVIEW）；只读 git diff/log/status | 禁 Edit、git push、pytest、sudo；当前 `acceptEdits` 权限较宽（计划在 PLAN-REVIEW-001 硬化） | false / false |
| **gatekeeper** | 干净环境验收、GATE 报告、证据 | `../qt-snapshot-recorder` | Read/Grep/Glob/Write（规范约定写 GATE/evidence）；pytest、python、只读 git、docker/systemctl/ssh | 禁 Edit、git push、rm | false / false |
| **reporter** | BOARD、进度/交付/日报/周报、飞书汇报 | `agent-team` | Read/Grep/Glob/Write（规范约定写 BOARD/报告）；只读 git；teamctl/feishu_notify/feishu_file/gate_panel/query_approvals/collect_report_facts/linkify_ids | 禁 Edit、git push、gh pr merge、sudo、pytest | false / false |
| **me / leader** | 目标、审批、裁定、最终责任 | — | GitHub/CLI/IM | — | **✅ 仅人可 approve / merge / tag** |

> 当前是**弱规则**：`run_agent.py` 目前只把 `allowed_tools` 转成 `--allowedTools`，`denied_tools` 尚未转成 `--disallowedTools`；硬权限硬化、`--readonly`、orchestrator 只读角色是 `PLAN-BRIDGE-001` / `PLAN-REVIEW-001` 的待实现内容。

### 协作流程图（Excalidraw）

![Human-Agent 协作流程图](docs/diagrams/human-agent-workflow.png)

- 可编辑源文件：[docs/diagrams/human-agent-workflow.excalidraw](docs/diagrams/human-agent-workflow.excalidraw)
- 渲染 PNG：[docs/diagrams/human-agent-workflow.png](docs/diagrams/human-agent-workflow.png)
- 图例：橙 = 人的入口；紫 = Agent 执行；黄 = 人审批 Gate；浅蓝 = 产物 / 平台；深色 = 事实证据。
- 使用 Excalidraw skill 生成；PNG 仅用于 GitHub/飞书预览，修改请编辑 `.excalidraw` 后重新渲染。

### 项目状态视图：动态 Markmap（不是 repo 里的固定文档）

> 人最常做的动作就是“现在项目里有哪些任务？各自到哪一步了？在整个项目里处于什么位置？”。这类问题给 **人/leader** 看的输出应该是可展开的思维导图，而不是大表格或长文；表格适合 agent 消费，思维导图适合人脑一眼抓住结构。

**视图定位**：Markmap 是一份**派生视图**，不提交到 repo 作为同步文档；事实始终来自：

- 代码 / 单测 / `GATE` / `REVIEW` / evidence；
- GitHub PR / merge / checks / release / commit；
- 产品 `docs/` 的任务卡、PLAN、SPEC、INDEX、RISKS、KNOWLEDGE（状态与冲突会显式标注）。

**视图回答三个问题**：

1. **有哪些任务**：从任务卡 / INDEX / PLAN 派生（如 T-001、T-002；meta 项目则从 `docs/plans/` 与 PR 派生）。
2. **各自生命周期在哪一步**：`planning → ready → doing → review → gate → done`，异常 `blocked`；状态以任务卡 + 平台事实叠加计算，冲突标 `⚠️（以平台为准）`。
3. **任务在项目中的位置**：项目定位 → 里程碑/目标 → 任务 → slice/模块 → 验收/证据/PR；节点带链接，点击下钻 docs / PR / code / tests。

**示例结构（每层约 10 行，Markmap 中可折叠展开）**：

```text
agent-team-os / qt-snapshot-recorder
├─ 项目定位：au 500ms 全字段行情录制器 · 部署服务器 · 时间可审计
├─ T-001 · 生命周期：planning（G1 待批）
│  ├─ 位置：主交付 → PLAN-001 → S1–S5
│  ├─ 现状：S1–S5 未开始；阻塞 T-001/D1–D3（日历源 / NTP 护栏 / 换月验收）
│  └─ 证据：任务卡 · SPEC · ADR · PLAN · 平台无业务 PR
├─ T-002 · 生命周期：done（v0.1.0 已发布）
│  ├─ 位置：流程演示模块（不是 T-001 交付）
│  ├─ 现状：G1/G2 补审未做；残余 R-S1/R-S4/R-S5
│  └─ 证据：PR #1/#2 · GATE-T-002 · REVIEW r2
└─ 需要人决定：PLAN-001 + D1–D3
```

**生成管线（设计）**：

```text
GitHub API + git + docs/任务卡/PLAN/INDEX + tests/GATE/REVIEW
        │  script: project_view.py（确定性）
        ▼
view model JSON（节点 id / 状态 / 生命周期 / 位置 / 来源链接 / as_of HEAD）
        │  render
        ├─ Markmap Markdown + offline HTML → runs/views/<project>-<ts>.md|html（gitignored，不提交为固定文档）
        └─ 10 行纯文本视图 → 飞书 @bot 回复 / 日报摘要
```

- **入口**：CLI（`project_view.py --project qt-snapshot-recorder --open`）；飞书 `@bot` 问“项目现状/任务地图/进度”（接入 orchestrator 后走 view tool）；日报/周报和给 leader 的汇报复用同一视图 + 10 行摘要。
- **人机契约**：每层 ≤ 10 行；每行=`ID · 短语 · 生命周期/状态 · 来源链接`；默认只给顶层，展开/点击才下一层；不把长表格/长文当默认回答。
- **不变量**：视图不反向成为事实源；不新增需要手工维护的固定 map 文档；链路/状态由代码、单测、PR/merge 和 docs 状态计算；视图渲染失败/平台不可用时 fail-closed 报错，不编造状态。
- **待实现切片**（需按流程先补 PLAN/ADR 并人审批）：
  1. S1 view model builder（facts + tasks + lifecycle + 项目位置）；
  2. S2 Markmap Markdown / offline HTML 渲染 + 10 行文本渲染；
  3. S3 CLI / 飞书 @bot / 日报与 leader 汇报接入；
  4. S4 测试与验收（任务生命周期/层级/链接有效性/快照时间/无固定 map 文件入库）。

### 触发方式（截至 2026-12-15 的实际实现）

| 入口 / 方式 | 实际行为 |
|---|---|
| **显式调用某角色** | `python scripts/run_agent.py --role <role> --task <id> --live --instruction "..."`；`--workdir` 可指向任务 worktree。由人或上层脚本显式启动，**没有自主的 agent-to-agent 调度** |
| **planner 设计** | 目前必须显式 `--role planner`（或主会话代为组织）；`@agent-team-bridge` 还不会把消息路由给 planner |
| **Feishu @bot** | 当前 `feishu_bridge.py` 关键词路由：现状/进度/报告类 → `query_project_status.py` → reporter；`/help` → 静态帮助；`merge/approve/合并` → 策略说明；其余多数文本兜底 → reporter。**只有 1 个飞书 bot `agent-team-bridge`**，profile 里的 `planner-bot/dev-bot/...` 尚未接入路由 |
| **GitHub PR / CI** | 产品 repo 已有 `ci.yml`、确定性 `agent-review.yml`（脚本检查，非 LLM reviewer）、`pr-notify.yml`（飞书 @ + 链接）；team repo 的 CI/agent-review/pr-notify 仍是 `PLAN-BRIDGE-001` S3 设计，尚未实现 |
| **报告/日报** | `scripts/run_report.py` 手动触发 collector + reporter + 飞书文件；`query_project_status.py` 供 @bot 状态查询；systemd timer 仅模板未安装；@bot 触发正式日报/周报未接 |
| **Agent 间交接** | 目前靠人/脚本显式调用下一角色与 PR/文件产物；`PLAN-BRIDGE-001` 实现后才会加入只读 orchestrator 自然语言路由（设计已合并，未实现） |

### 人的参与入口与行为

| 人的入口 | 人会做的行为 |
|---|---|
| **Agent CLI（Claude Code / Codex）** | 发起任务/指定角色；回答 planner 的待定问题；审阅方案草稿并多轮反馈；批准/拒绝方案意图；让 developer 实现、让 reviewer 审查、让 gatekeeper 验收；查看日志与测试。**这里的文字讨论不是审批事实** |
| **GitHub / GitLab 网页** | 看 PR Files changed / checks / review 评论；行内评论 / Request changes / 提出修改；**merge PR（G0/G1/G2 的审批事实）**；打 tag / 创建 release（G3）；配置 Secrets、处理 Actions；查看平台 merge/review 记录 |
| **飞书 IM** | @bot 询问项目现状/进度、接收 PR/报告通知（@ + 链接）、表达待决定意图、催办；当前仅能触发 reporter 状态查询，不能 @planner/developer 自动派发；**群内不执行 merge，回复不算审批事实** |

### Human 在哪些节点必须介入（强审核）

| 节点 | 人做什么 | 平台事实 |
|---|---|---|
| **G0 目标与范围** | leader/me 确认任务卡 Goal / Non-goals / Acceptance；无验收标准不进入设计 | 文档 PR merge 记录 |
| **G1 方案设计** | me 审技术方案，leader 批范围/计划/D1–D3；可多轮调整 SPEC/ADR/PLAN（Draft PR） | 文档 PR merge 记录；未批准不得写业务代码 |
| **G2 代码与证据** | 关键 PR 由 me 审；小 feat 可由 agent reviewer 提意见，但**合并按钮必须人点**；人看架构、验收证据、残余风险，不必读每个 nit | GitHub PR review/merge + checks |
| **G3 发布** | me/leader 批准 release PR + 部署证据后才能 tag / 部署 | tag/release + merge 记录 |
| **异常节点** | blocked >30min、范围/验收变化、契约/时间语义歧义、事故/回滚由对应人裁定/批准 | issue/PR 评论 + 最终 merge |

### 常见循环：reviewer ↔ developer 要迭代几轮？

没有固定轮数，按 **must-fix 是否关闭**收敛：

1. developer 在独立 worktree/分支完成实现，自测后 commit/push 开 PR；
2. reviewer 以独立上下文读任务卡/验收/SPEC/ADR/diff/测试，输出 REVIEW（`blocked` / `pass-with-issues` / `no-blocking-issues`；**不是 approval**）；
3. 有 must-fix → 打回 developer 修复 → 新 commit → reviewer 复审（如 T-002：r1 `blocked`（M1/M2）→ 修复 → r2 `pass-with-issues`）；
4. must-fix 关闭后 → gatekeeper 在干净环境跑验收/GATE（pass/fail，**不是 approval**）→ 人 review/merge；
5. 设计歧义打回 planner + 人裁定；架构/不可逆风险直接由人决定；nit 留给 developer，不阻塞人。

## 目录

| 路径 | 作用 |
|---|---|
| `TEAM.md` | 团队拓扑：人、agent、bot、Bridge、CLI 的关系 |
| `CHARTER.md` | 使命、原则、RACI、决策权、升级规则 |
| `PROTOCOL.md` | 消息信封、任务卡、报告模板、审批与交接协议 |
| `GATES.md` | 人工门禁 G0–G3、问题路由、角色权限、流程修改方法 |
| `BOARD.md` | 唯一的任务状态板（单写者） |
| `../qt-snapshot-recorder/docs/KNOWLEDGE.md` | 经确认的共享知识（append-only，产品 repo） |
| `DECISIONS.md` | ADR 索引 |
| `../qt-snapshot-recorder/docs/RISKS.md` | 风险登记册（产品 repo） |
| `agents/` | 5 个角色档案与私有记忆 |
| `../qt-snapshot-recorder/docs/tasks/` | 任务卡（产品 repo） |
| `reports/` | 团队报告：PROGRESS / DELIVERY / APPROVALS 快照（项目 PLAN/GATE/REVIEW/evidence 在 `../qt-snapshot-recorder/docs/`） |
| `scripts/teamctl.py` | 本地团队总线与上下文编译器 |
| `bridge/` | 飞书 Bridge 设计、transport 与部署件 |
| `bus/` | 运行时消息与审批日志（gitignored） |

## 快速开始

```bash
# 1) 看团队拓扑与协议
sed -n '1,200p' TEAM.md
sed -n '1,240p' PROTOCOL.md

# 2) 看任务卡
cat ../qt-snapshot-recorder/docs/tasks/T-001-au-recorder.md

# 3) 编译某个角色的上下文（不调用模型，只组装 brief）
/home/lyc/miniconda3/envs/qt2026/bin/python scripts/teamctl.py brief --role planner --task T-001

# 4) 本地发一条计划消息，模拟 leader 审批
/home/lyc/miniconda3/envs/qt2026/bin/python scripts/teamctl.py post   --from planner --to leader,me --type PLAN --task T-001   --artifact docs/plans/PLAN-001.md --body "Plan v1 ready for approval" --approval

/home/lyc/miniconda3/envs/qt2026/bin/python scripts/teamctl.py pending
```

## 真相层级

1. **产品 repo 的代码与测试**：唯一可执行真相。
2. **产品 repo `docs/` 的项目文档 + team repo 的协议/角色/团队报告**：共享上下文与审计记录。
3. **飞书群消息**：事件流、通知、审批入口，不是真相。
4. **agent 私有记忆**：个人笔记，不得作为决策依据。

## 硬性红线

1. 不提交密钥、凭证、真实账号。
2. 没有验收证据，不得宣称完成。
3. agent 不得自批；最终点通过必须是人。
4. 一个任务一个 owner、一个 worktree；共享文件单写者。
5. 缺配置、缺数据、契约不符必须报错，不得静默回退。
