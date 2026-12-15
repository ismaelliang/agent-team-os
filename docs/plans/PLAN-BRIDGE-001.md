# PLAN-BRIDGE-001 薄 Transport + Orchestrator Agent 与 Team Repo 工程门禁

Status: proposed（待人批准）
Approved-in: TBD
Date: 2026-12-15
Owner: planner
Reviewer: reviewer
Gate: gatekeeper
Deciders: leader（范围/计划）、me（技术取舍）
Branch: `docs/bridge-orchestrator-plan`
Links: `docs/adr/ADR-BRIDGE-001-thin-transport-orchestrator.md`、`scripts/feishu_bridge.py`、`scripts/query_project_status.py`、`scripts/run_agent.py`、`baseline: a268a43`

## 1. 目标与非目标

### 目标

1. 保留 `scripts/feishu_bridge.py` 作为 **transport / 基础设施层**：只负责飞书事件接收、鉴权、白名单、@mention、去重、队列、会话/消息关联、调用 agent、回复渲染；不再承载业务语义路由。
2. 用 **“极少数确定性快路径 + orchestrator agent”** 取代 `route_intent()` 的关键词语义路由：
   - 仅保留 `/help`、`/status`、显式 merge/approve/tag/release 策略拒绝（含明确祈使句兜底）；
   - 其余自然语言交给由 CC CLI 拉起的只读 `orchestrator` 角色：读协议/文档、按需调用确定性工具（collector、query_approvals、lookup_id 等），输出结构化决定：直接回答或转交 reporter；
   - 确定性 collector/脚本仍是 agent 可调用的工具，不再作为所有消息的前置门槛。
3. 明确权限分级：问答/查询只读；修改代码/文档/流程必须走 developer + 独立 worktree/分支 + 测试 + PR；approve/merge/tag 只能由人在 GitHub 网页完成。
4. 补齐 team repo 工程门禁：GitHub Actions 的 `ci`、`agent-review`（确定性评论 + label，非 approval）、`pr-notify`（飞书 @ + 链接，无 merge 命令，使用 GitHub Secrets）。

### 非目标（本次不做）

- 多轮续聊（`--resume` / `--session-id`）与 thread/session 持久化；v1 只做单条消息问答/查询与审计关联。
- 流式卡片、交互卡片、卡片按钮审批。
- 从聊天入口直接修改代码/文档/流程，或自动 push/commit/开 PR；v1 不自动派发 developer（见 §8 D1）。
- 新建飞书 bot/App、GitHub App、双身份 GitHub approve；审批事实仍是人在 GitHub 的 review/merge。
- 用 LLM 替换 `agent-review` 的确定性检查。
- 修改产品 repo `../qt-snapshot-recorder` 的代码或 T-001 范围。
- 任何 agent approve / merge / tag；本地审批账本（继续禁止，按需查 `query_approvals.py`）。

## 2. 现状与问题（以代码/测试为事实）

### 2.1 已有且应保留的能力

| 能力 | 位置 | 现状 |
|---|---|---|
| 飞书自建应用 token / 发消息 / 列消息 | `scripts/feishu_bridge.py:93-163` | `FeishuClient`，依赖 `requests` |
| WS 长连接事件接收（默认） | `scripts/feishu_bridge.py:378-415,503-548` | `event_to_message` + `lark-oapi` WS；`--transport poll` 为 REST 轮询 fallback |
| 白名单 / @mention / 群过滤 | `scripts/feishu_bridge.py:189-205,267-289,463-466` | `FEISHU_ME_OPEN_ID` / `FEISHU_ALLOWED_USERS`、`sender_type=user`、`id_type=open_id`、必须 @bot、忽略其它群 |
| 持久化去重 | `scripts/feishu_bridge.py:418-448` | WS 用 `runs/bridge/ws_seen.json`（limit 500）；poll 用 `runs/bridge/state.json` 游标 |
| 事件快速入队 + 串行 worker | `scripts/feishu_bridge.py:451-500` | `queue.Queue(maxsize=100)`；handler 立即返回，worker 串行处理 |
| 日志与运行记录 | `runs/bridge/bridge.log`、`runs/*.json` | JSON lines；`run_agent.py` 每次运行写 `runs/<ts>-<role>-<task>.json` |
| 角色上下文编译与 runner | `scripts/teamctl.py:156-197`、`scripts/run_agent.py:113-150` | `teamctl brief --role X --task Y` 组装 profile + 角色文档 + CHARTER/PROTOCOL + 任务卡/BOARD/KNOWLEDGE/RISKS；`run_agent.py` 起 `claude -p` |
| 现有测试 | `tests/test_feishu_bridge.py` | 2026-12-15 本地 `python -m pytest tests/test_feishu_bridge.py -q` → **11 passed in 0.23s** |

### 2.2 问题（必须本次解决）

1. **关键词语义路由不可扩展且误判**（`feishu_bridge.py:65-74`、`:207-219`）：
   - 仅四类 intent：help / policy / status / thanks；无法处理协议、设计、PR/审批事实、代码位置、变更请求等意图；
   - 误判示例：“PR #6 合并了吗”含 `合并` → 命中 `POLICY_KEYWORDS`（`:73`）被当成 policy 拒绝；“帮我更新计划”含 `计划` → 命中 `STATUS_KEYWORDS`（`:67`）被当成 status；
   - 未命中关键词的任意自然语言一律 fallback 到 status/reporter（`:219`），其他角色无入口。
2. **确定性 collector 成为所有消息的前置门槛**（`query_project_status.py:135-217`）：
   - 除 help/policy/thanks 外，全部消息先 `collect_status_facts()`（`:150-161`）→ 固定调 `run_agent.py --role reporter`（`:166-179`）→ 返回状态简报；
   - collector/reporter 不适合回答“G1 门禁是什么”“ADR-001 为什么这么选”“PR #6 状态如何”“帮我改一下计划”等问题。
3. **聊天问答没有只读硬约束**：
   - `agents/reporter/profile.yaml`：`permission_mode: acceptEdits`、allowed_tools 含 `Write`、可调用 `teamctl.py` / `feishu_notify.py` 等；
   - `scripts/run_agent.py:134-149` 只把 `allowed_tools` 转成 `--allowedTools`，**忽略 profile 的 `denied_tools`**，也无不带写工具的只读调用方式；
   - 因而现有 IM→reporter 路径实际上给了聊天触发的 agent 写文件/发消息能力（仅靠 instruction 文字约束）。
4. **team repo 缺少工程门禁**：
   - 当前 team repo 无 `.github/` 目录（`ls .github` 不存在）；没有 CI、没有 agent-review、没有 pr-notify；
   - 证据：PR #6 (`a268a43 Merge pull request #6 from ismaelliang/feat/feishu-bridge`) 合并前无 Actions 检查；测试只在本机跑过；
   - 对比产品 repo 已有 `.github/workflows/{ci,agent-review,pr-notify}.yml` 与 `scripts/{agent_review.py,feishu_pr_notify.py}` 可复用模式。

## 3. 目标架构与消息流

```
飞书群 @agent-team-bridge（仅白名单用户 + 群匹配 + @bot + text）
        │
        │  lark-oapi WebSocket 长连接（默认） / REST poll（--transport poll fallback）
        ▼
scripts/feishu_bridge.py  —— 只做 transport / 基础设施
  filter（sender/user/chat/mention/msg_type）→ SeenStore 去重 → queue(maxsize=100) → 串行 worker
        │
        ├─ 显式快路径 fast_path(text)（确定性、无关键词语义）
        │    ├─ /help        → 静态帮助（1 条回复）
        │    ├─ /status      → query_project_status.py（ack + 状态简报）
        │    ├─ /merge | /approve | /tag | /release
        │    │                 或明确祈使句（如“帮我 merge …”）
        │    │               → 固定策略说明：人上 GitHub 操作（1 条回复）
        │    └─ 未命中 → None
        │
        └─ 其余自然语言 → orchestrator_dispatch.dispatch()
             │  通用 ack：“收到，正在处理，稍等…”
             │  拼 instruction → python scripts/run_agent.py --role orchestrator \
             │                     --task IM-ORCH-<stamp>-<mid6> --live --no-post
             ▼
        agents/orchestrator（只读角色，CC CLI 单次运行）
             ├─ Read / Grep / Glob（team repo + 产品 repo docs；--add-dir）
             ├─ Bash(git log / git diff / git status)（只读）
             ├─ Bash(python scripts/orchestrator_tools.py {facts|approvals|lookup})
             └─ 输出严格 JSON 决定
                   ├─ action=reply    → bridge 渲染 @提问人 + 纯文本
                   └─ action=delegate（role=reporter）
                                      → scripts/query_project_status.py（run_agent --readonly）
                                      → bridge 渲染 @提问人 + 状态简报
             │
             ▼
   runs/bridge/bridge.log（审计）+ runs/*-orchestrator-*.json（run_agent 记录）
```

| 层 | 职责 | 不做什么 | 写入范围 |
|---|---|---|---|
| `feishu_bridge.py`（transport） | 飞书事件、鉴权、白名单、@mention、去重、队列、调用 dispatch/确定性链路、回复渲染、日志 | 不解析自然语言语义、不跑 LLM、不改 repo、不发审批 | 仅 `runs/bridge/*`、`runs/status/*`（通过被调脚本） |
| `orchestrator`（agent） | 理解意图、读协议/文档、按需调工具、决定 reply / delegate | 不写文件、不 commit/push/开 PR、不 approve/merge/tag、不编造事实 | 无（只读；工具只写 `runs/status/ORCH-*.facts.json`） |
| 确定性工具（collector / approvals / lookup / status） | 提供可复算事实与状态简报 | 不作为所有消息的前置门槛；不决定语义路由 | `runs/status/*`、`runs/reports/*`（runtime，gitignored） |
| reporter（聊天只读咨询） | 在 delegate 或 `/status` 时按 facts 输出状态简报 | 聊天路径不写文件、不发总线消息 | 无（`--readonly --no-post`） |
| developer（变更流程） | 独立 worktree/分支实现、测试、commit、push、PR | 不 approve/merge/tag；不从聊天入口直接执行修改 | worktree + 分支 |
| 人（me / leader） | approve/merge/tag on GitHub；配置 secrets；最终责任 | — | GitHub 平台（审批事实） |

## 4. 详细设计

### 4.1 Transport：`scripts/feishu_bridge.py`

保留现有 CLI 与 transport 行为：`--transport ws|poll`、`--once`、`--interval`、`--baseline-only`、`--simulate`、`--dry-run`、`--max-polls`；保留白名单、@mention、群过滤、持久化去重、队列 + 串行 worker、6000 字符截断、`runs/bridge/bridge.log`。

**删除**：`STATUS_KEYWORDS`、`HELP_KEYWORDS`、`POLICY_KEYWORDS`、`THANKS_KEYWORDS` 及 `route_intent()` 关键词语义路由与“自然语言 fallback → status/reporter”。替换为最小确定性 `fast_path(text)`：

| 输入示例 | 命中 | 行为 |
|---|---|---|
| `/help`（首 token，大小写不敏感） | help | 回复静态 `HELP_TEXT`（1 条，无 ack） |
| `/status`（首 token） | status | 发 ack“收到，正在汇总项目现状，稍等…” → `query_status()` → @提问人 发送简报 |
| `/merge`、`/approve`、`/tag`、`/release`（首 token） | policy | 回复静态 `POLICY_TEXT`（1 条，无 ack） |
| `帮我 merge 一下 PR #6`（祈使句正则） | policy | 回复静态 `POLICY_TEXT` |
| `PR #6 合并了吗` | `None` | 交 orchestrator（读平台/文档后回答） |
| `汇报项目现状，总体进度` | `None` | 交 orchestrator（reply 或 delegate reporter） |
| `帮我更新计划` | `None` | 交 orchestrator（解释需走 developer PR 流程） |
| `谢谢` | `None` | 交 orchestrator（简短回应） |

祈使句策略兜底正则（仅匹配句首明确指令，避免“PR #6 合并了吗”误判）：

```python
POLICY_COMMANDS = {"/merge", "/approve", "/tag", "/release"}
POLICY_IMPERATIVE_RE = re.compile(
    r"^(?:请|帮我|直接|马上|立刻|给我)?\s*(?:merge|approve|合并|合入|打\s*tag|打标签|发布|release)(?=$|[\s，。！!？?])",
    re.IGNORECASE,
)
```

自然语言流程：

1. 过滤通过后，`fast_path(question)` 返回 `None`；
2. 发通用 ack（“收到，正在处理，稍等…”）；不在 bridge 中做意图判断；
3. 调用 `orchestrator_dispatch.dispatch(question, sender_id=..., message_id=..., project=...)`；
4. 将返回的 `text` 以 `@提问人 + 纯文本` 发送（截断 6000 字符）；日志记录 action/intent/reason/run/elapsed；
5. 失败（解析失败/超时/非法决策）时发送固定 fail-closed 文案（见 §4.4），不降级到关键词路由、不编造回答。

`HELP_TEXT` / `POLICY_TEXT` 更新要点：

- `HELP_TEXT`：自然语言直接问（可读协议/docs、查 PR/审批/代号、项目现状等）；快捷命令 `/status`、`/help`；明确“修改代码/文档/流程需走 developer + worktree/分支 + 测试 + PR”；“审批/merge/tag 需在 GitHub 页面人工操作，我不会代点”；“我只汇总权威事实：GitHub PR/merge/release、git commit、docs 状态；飞书聊天不算审批事实”。
- `POLICY_TEXT` 保持：审批 / merge / tag 必须由人在 GitHub 页面完成，agent 不 approve / merge / tag；群里只发通知与链接，不发 merge 命令。

日志事件（JSON lines，写 `runs/bridge/bridge.log`；不写密钥/凭证）：

| event | 关键字段 |
|---|---|
| `ws_event` / `ignore` / `ws_ignore` / `ws_error` / `ws_handled` | 保持现有字段 |
| `fast_path` | `message_id`, `sender_id`, `question[:200]`, `action`(help/status/policy) |
| `orchestrator_start` | `message_id`, `task_id`, `question[:200]` |
| `orchestrator_done` | `message_id`, `action`(reply/delegate/error), `intent`, `reason`, `delegate_role`, `run`, `elapsed_s`, `error[:300]` |
| `delegate_status` | `message_id`, `fallback`, `facts`, `run`, `elapsed_s`, `error[:300]` |
| `sent` | `message_id`, `chars`（现有） |

会话映射（v1 范围内）：每条消息用 `message_id` + task id `IM-ORCH-<YYYYMMDD-HHMMSS>-<mid6>` 关联到 `runs/*-orchestrator-<task_id>.json` 与日志；不保存/恢复多轮会话（out of scope）。

### 4.2 Orchestrator 角色（新增 `agents/orchestrator/`）

**推荐：新增独立角色，不复用 reporter。**

| 对比 | 新角色 `orchestrator`（选定） | 复用 `reporter` |
|---|---|---|
| 权限 | 仅只读工具；无 Write/Edit/脚本写入口 | reporter 需写 BOARD/reports/发飞书，与聊天只读冲突 |
| 职责/单写者 | 意图理解 + 只读协调，不写共享文件 | 汇报模板/BOARD 单写者，再加路由会混杂 |
| 审计 | `runs/*-orchestrator-*.json` 与 reporter 报告运行区分 | 无法区分 IM 问答与正式报告运行 |
| 接入成本 | 新增角色目录（`teamctl brief` / `run_agent.py` 自动识别） | 需拆分 reporter 权限 |

**`agents/orchestrator/profile.yaml`（建议内容）**：

```yaml
id: orchestrator
title: 意图路由 / 只读协调
reports_to: me
workdir: agent-team
model: inherit
permission_mode: default
allowed_tools:
  - 'Read'
  - 'Grep'
  - 'Glob'
  - 'Bash(git log:*)'
  - 'Bash(git diff:*)'
  - 'Bash(git status:*)'
  - 'Bash(python scripts/orchestrator_tools.py:*)'
denied_tools:
  - 'Write'
  - 'Edit'
  - 'NotebookEdit'
  - 'Bash(git commit:*)'
  - 'Bash(git push:*)'
  - 'Bash(gh pr create:*)'
  - 'Bash(gh pr merge:*)'
  - 'Bash(git tag:*)'
  - 'Bash(rm:*)'
  - 'Bash(sudo:*)'
can_approve: false
can_merge: false
feishu_bot: agent-team-bridge
memory: agents/orchestrator/MEMORY.md
```

说明：`workdir: agent-team` 会被 `run_agent.py:128-132` 解析为 team repo 根目录，并自动 `--add-dir` 产品 repo；因此 Read/Grep/Glob 可读 team repo 全部文件与 `../qt-snapshot-recorder/docs/*`。不新建飞书 App，仍复用 `agent-team-bridge`。

**角色文档（除 profile 外新建 6 个文件）**：

- `IDENTITY.md`：只读意图路由/协调者；服务白名单内的人类；不改文件、不 commit/push、不审批、不代表任何角色下结论。
- `SOUL.md`：先理解意图再回答；事实来自 GitHub/git/docs/确定性工具；不确定写“待确认”；不编造；回复简洁中文纯文本。
- `AGENTS.md`：
  1. 读 `GATES.md`、`PROTOCOL.md`、`TEAM.md`、`BOARD.md`、`docs/*` 与产品 docs（按需 Read/Grep/Glob）；
  2. 判断意图并二选一：直接 `reply`，或 `delegate` 给 `reporter`（仅状态/进度简报）；
  3. 需要平台/提交/任务/代号事实时调用 `python scripts/orchestrator_tools.py ...`（见 §4.3）；不调用其它 Bash 写命令；
  4. 硬规则：approve/merge/tag 只能人在 GitHub 完成，任何此类请求只说明政策（不代做）；修改代码/文档/流程的请求只解释必须走 developer + 独立 worktree/分支 + 测试 + PR，**不写文件、不 commit/push**；
  5. 不把飞书聊天/agent 自述当审批事实；平台不可用时如实回复无法读取/待确认；
  6. 最终只输出一个 JSON 决策对象（不输出 Markdown 代码块、不附加额外说明）。
- `TOOLS.md`：列出允许工具与 wrapper 子命令/示例；明确禁止 Write/Edit/commit/push/PR/merge/tag/prepare secrets/任意 python。
- `USER.md`：服务 `me` / `leader` 及白名单用户；一屏可读；保留代号（T-001、G0–G3、ADR-*、K-*）；回复尽量 ≤ 900 字。
- `MEMORY.md`：初始记忆（日期 + 角色职责），不作为决策依据。

**调用方式**：

```bash
python scripts/run_agent.py --role orchestrator \
  --task IM-ORCH-<YYYYMMDD-HHMMSS>-<mid6> \
  --live --no-post --timeout "${FEISHU_BRIDGE_ORCHESTRATOR_TIMEOUT:-180}" \
  --instruction "<orchestrator instruction>"
```

- `teamctl brief --role orchestrator --task IM-ORCH-*` 自动装配 profile + 角色文档 + CHARTER/PROTOCOL + BOARD + KNOWLEDGE/RISKS + 相关报告；不塞整段群聊。
- 不把 collector 作为调用前置（orchestrator 自己决定是否调 `facts` / `approvals` / `lookup`）。
- `--no-post`：聊天问答不写 `bus/messages.jsonl`。

**Orchestrator instruction 必含内容**：

- 用户问题、sender open_id、message_id、当前时间、项目名；
- 任务：只读理解并决定 `reply` 或 `delegate`（仅 `reporter`）；
- 可用工具与示例：
  - `python scripts/orchestrator_tools.py facts --project qt-snapshot-recorder` → 打印 facts 路径（随后用 Read 读取）；
  - `python scripts/orchestrator_tools.py approvals --project qt-snapshot-recorder [--pr N]`；
  - `python scripts/orchestrator_tools.py lookup T-001`；
- 硬规则：只读；禁止写/commit/push/开 PR/merge/approve/tag；变更请求只解释 developer worktree/分支/测试/PR 流程；审批事实以 GitHub 平台/git/docs 为准，飞书聊天不算；不确定写待确认；不编造；输出仅 JSON。

**结构化输出契约（最终回复必须是一个 JSON 对象）**：

```json
{
  "action": "reply",
  "reply": "给用户的纯文本回复（中文，尽量 ≤ 900 字）",
  "intent": "status | design | policy | qa | change_request | smalltalk | unknown",
  "reason": "简短判断依据（内部日志）",
  "evidence": ["docs/plans/PLAN-BRIDGE-001.md", "runs/status/ORCH-xxx.facts.json"]
}
```

```json
{
  "action": "delegate",
  "delegate": {"role": "reporter", "question": "用户原始问题（可省略，默认用原问题）"},
  "intent": "status",
  "reason": "需要项目现状/进度简报",
  "evidence": []
}
```

校验规则（`orchestrator_dispatch.py` 实现）：

- 解析容忍：整体裸 JSON、```json fenced 块、文本中嵌入的 JSON 对象（`json.JSONDecoder().raw_decode` 扫描含 `action` 的对象）；解析失败即 invalid。
- `action` 只能是 `reply` 或 `delegate`；`reply` 时 `reply` 必须非空字符串；`delegate` 时 `delegate.role` 必须在 allowlist `{"reporter"}`，否则 invalid。
- 任何 invalid / 超时 / 非 0 退出 / 空结果 → fail closed（见 §4.4），不静默 fallback。

### 4.3 确定性工具层

| 脚本 | 作用 | 调用者 | 写入 |
|---|---|---|---|
| `scripts/collect_report_facts.py` | 采集 GitHub PR/merge/review/checks/release/commits + team repo PR + local git + tasks/reports（`--period status --no-context` 跳过飞书/runs/bus） | wrapper `facts`；`query_project_status.py` | `runs/status/*.facts.json` 或 `runs/reports/*.facts.json`（runtime） |
| `scripts/query_approvals.py` | 按需读 GitHub PR review/merge 事实（不落本地账本） | wrapper `approvals`；reporter 报告任务 | 无（stdout JSON） |
| `scripts/lookup_id.py` | 查团队/项目代号（T-001、G1、ADR-*、K-* 等） | wrapper `lookup` | 无（stdout） |
| `scripts/query_project_status.py` | collector + `run_agent.py --role reporter --readonly --no-post` 生成状态简报；失败按既有 fallback 标注 | `/status` 快路径；orchestrator `delegate=reporter` | `runs/status/STATUS-*.facts.json` + `runs/<ts>-reporter-*.json` |
| `scripts/orchestrator_tools.py`（**新增**） | 受约束 wrapper，orchestrator 唯一脚本入口 | orchestrator | 仅 `runs/status/ORCH-*.facts.json` |

**`scripts/orchestrator_tools.py` 设计**：

```text
python scripts/orchestrator_tools.py facts --project qt-snapshot-recorder
python scripts/orchestrator_tools.py approvals --project qt-snapshot-recorder [--pr 6]
python scripts/orchestrator_tools.py approvals --project team [--pr N]
python scripts/orchestrator_tools.py lookup T-001
```

- `facts`：从 `projects.yaml` 校验 `--project`；执行 `collect_report_facts.py --project <p> --period status --no-context --no-feishu --out runs/status/ORCH-<YYYYMMDD-HHMMSS>.facts.json`；stdout 打印 `facts_path` 与摘要（或透传脚本输出）；不暴露 `--out`。
- `approvals`：`--project team` 映射 `projects.yaml:team_repo`，其他映射项目 repo；整数校验 `--pr`；执行 `query_approvals.py --repo <owner/name> [--pr N]` 并透传 JSON。
- `lookup`：校验 ID 参数后执行 `lookup_id.py <ID>` 并透传输出。
- 未知子命令/缺参数/非法项目 → stderr 报错 + 非 0 退出；子进程失败原样非 0；超时 120s；不使用 shell；不发送飞书消息；不读写 `bus/`、`agents/`、`docs/`、`src/`、`.github/`。
- 不引入新的第三方依赖（stdlib + 既有脚本）。

### 4.4 调度模块：`scripts/orchestrator_dispatch.py`（新增）

职责：作为 bridge 调用 orchestrator 的唯一适配层（bridge 保持薄）。

对外函数（可供 bridge import 与测试 mock）：

```python
def dispatch(
    question: str,
    *,
    sender_id: str = "",
    message_id: str = "",
    project: str | None = None,
    orchestrator_timeout: int | None = None,
    status_timeout: int | None = None,
) -> dict:
    """返回 {text, action, intent, reason, delegated_role, fallback, run, elapsed_s, error}"""
```

流程：

1. 生成 `task_id = IM-ORCH-<stamp>-<mid6>`；
2. `build_instruction(...)` 拼装问题、sender、message_id、时间、项目、工具说明、硬规则、JSON schema；
3. 子进程调用 `python scripts/run_agent.py --role orchestrator --task <task_id> --live --no-post --timeout <orch_timeout> --instruction <instruction>`（cwd=team repo）；
4. 在 `runs/` 定位 `*-orchestrator-<task_id>.json`，读取 `result.result`；
5. `parse_decision(text)` 解析 + 校验；
6. 若 `action=reply` → 返回 `{text: reply, action: "reply", ...}`；
7. 若 `action=delegate` 且 role=reporter → 调 `query_status(question, project=..., timeout=<status_timeout>)`（内部 reporter `--readonly --no-post`）；返回其 `text` 与 `fallback`/`facts`/`run`/`elapsed_s` 元数据，`action="delegate"`、`delegated_role="reporter"`；
8. 任何异常/解析失败 → 返回 `action="error"`、固定 fail-closed 文案、`error` 详情（仅日志），不抛异常给 bridge 导致 worker 崩溃（bridge 仍捕获并记录）。

失败与 fail-closed 策略：

| 情况 | 对用户回复 | 日志字段 |
|---|---|---|
| orchestrator 超时 / 非 0 退出 / 空结果 | 固定错误文案（见下），不生成业务回答，不降级关键词路由 | `action=error`, `error=timeout|exit|empty` |
| 决策 JSON 非法 / action 非法 / delegate role 不在 allowlist / reply 为空 | 同上 | `action=error`, `error=invalid-decision:<reason>` |
| `run_agent.py` / `claude` / profile 缺失 | 同上 | `action=error`, `error=<stderr[:300]>` |
| delegate reporter | `query_status` 现有行为：facts 不可用 → 既有 fail-closed 文案；reporter 无结果 → `fallback_summary`（明确标注基于确定性 facts 自动摘要） | `delegate_status` with `fallback` |
| 平台工具不可用（wrapper 退出非 0） | orchestrator 按 hard rule 回复“无法读取平台事实/待确认”；不编造 | 记录在 orchestrator run JSON |

固定 fail-closed 文案（示例，测试断言包含 `orchestrator` 与 `/status`）：

```text
抱歉，这次没能完成处理（orchestrator 不可用或返回无效）。可以先用 /status 查看项目现状，或稍后重试。
```

CLI（便于测试与门禁）：

```bash
python scripts/orchestrator_dispatch.py --question "汇报项目现状，总体进度" --json
python scripts/orchestrator_dispatch.py --question "G1 门禁是什么？" --dry-run   # 只打印 instruction，不调模型
python scripts/orchestrator_dispatch.py --question "..." --sender ou_me --message-id om_test --project qt-snapshot-recorder
```

环境变量：

| 变量 | 默认 | 用途 |
|---|---|---|
| `FEISHU_BRIDGE_PROJECT` | `qt-snapshot-recorder` | 项目名 |
| `FEISHU_BRIDGE_TIMEOUT` | `540` | 现有 reporter/status 超时（秒） |
| `FEISHU_BRIDGE_ORCHESTRATOR_TIMEOUT` | `180` | **新增** orchestrator 超时（秒） |
| `FEISHU_BRIDGE_ORCHESTRATOR_ROLE` | 不引入（固定 `orchestrator`） | 保持行为可预测 |

### 4.5 `run_agent.py` / `query_project_status.py` 调整

1. `run_agent.py`（`build_command`，`:113-150`）：
   - 读取 profile `denied_tools`，若存在则追加 `--disallowedTools ,`.join(denied_tools)；当前 CLI 已支持该参数（本地 `claude --help` 显示 `--allowedTools`、`--disallowedTools`、`--permission-mode`）。
   - 新增 `--readonly` 参数：
     - 强制 `--permission-mode default`；
     - allowedTools 固定为 `Read,Grep,Glob`（覆盖角色 profile 的写工具）；
     - disallowedTools 追加 `Write,Edit,NotebookEdit,Bash`；
     - 不影响 `--add-dir`、`--no-post`、run JSON 记录与 dry-run 预览。
   - dry-run 输出应能看到最终 permission mode / tools / disallowed tools（用于验收 A4/A5）。
   - 保持现有参数与默认行为不变；orchestrator 走自己的 profile（不使用 `--readonly`，因为需要受限的只读 Bash 工具）。
2. `query_project_status.py`：
   - `query_status()` 中 reporter 命令追加 `--readonly`（保持 `--no-post`）；输出、fallback、`--job`? 现有 CLI 参数不变。
   - 不改变其“先 collector 再 reporter”的确定性流程（该流程仅用于 `/status` 或 orchestrator 显式 delegate）。

### 4.6 权限矩阵与边界

| 主体 | 读 | 写文件 | commit/push | 开 PR | 调用工具/LLM | approve/merge/tag | 说明 |
|---|---|---|---|---|---|---|---|
| 聊天入口 `feishu_bridge.py` | 不直接读 repo | ❌ | ❌ | ❌ | 调用 dispatch / `query_status` | ❌ | 只转发飞书事件与渲染回复；无业务语义路由 |
| 快路径 `/status` | facts + 产品 docs（只读） | ❌ | ❌ | ❌ | collector + reporter `--readonly --no-post` | ❌ | 确定性状态简报 |
| `orchestrator` | Read/Grep/Glob + read-only git + `orchestrator_tools.py` | ❌ | ❌ | ❌ | 仅允许的只读工具 | ❌ | `permission_mode=default` + allowed/denied tools；输出仅 JSON |
| reporter（聊天咨询） | facts + 产品 docs（只读） | ❌ | ❌ | ❌ | `run_agent.py --readonly --no-post` | ❌ | 正式报告任务（非聊天）仍可用其原 profile 写 reports/BOARD |
| developer | 产品 repo + docs | ✅（worktree） | ✅（分支） | ✅ | pytest / gh pr view/create 等 | ❌ | 必须独立 worktree/分支 + 测试 + PR；聊天不直接触发 |
| planner / reviewer / gatekeeper | 各自只读/评审范围 | 各自产物范围 | 按原 profile | 按原规则 | 按原 profile | ❌ | 本次不改；v1 不从聊天调用 |
| 人 `me` / `leader` | 全部 | — | — | — | — | ✅（GitHub 网页） | 审批事实=平台 review/merge；配置 GitHub Secrets |

边界规则：

- 聊天入口永不写 repo、不 commit、不 push、不开 PR、不 merge/tag。
- 修改代码/文档/流程只能走 developer agent + 独立 worktree/分支 + 测试 + PR，由人 merge；聊天对变更请求只解释流程（v1 不自动派发，见 §8 D1）。
- approve/merge/tag 只能人在 GitHub 网页完成；聊天与 agent 只做通知/意图；无本地审批账本；`query_approvals.py` 按需查询平台，平台不可用 fail closed。
- 密钥/凭证只存在 `.env`（gitignored，600）或 GitHub Secrets；不进 repo、不进 prompt、不进日志、不进群聊。

### 4.7 Team repo GitHub Actions 设计

**新增文件**：

```text
.github/workflows/ci.yml
.github/workflows/agent-review.yml
.github/workflows/pr-notify.yml
.github/PULL_REQUEST_TEMPLATE.md
scripts/agent_review.py
scripts/feishu_pr_notify.py
tests/test_agent_review.py
tests/test_feishu_pr_notify.py
```

**Workflow 概览**：

| Workflow | 触发 | 权限 | 步骤/命令 | 输出 | Secrets |
|---|---|---|---|---|---|
| `ci.yml` | `pull_request` [main]、`push` [main] | `contents: read` | checkout；setup-python 3.12；`python -m pip install -q -r bridge/requirements.txt pytest pyyaml`；`python -m compileall -q scripts tests`；`python -m pytest -q` | PR checks 显示 `ci` pass/fail（真门禁信号，advisory） | 无 |
| `agent-review.yml` | `pull_request` types `[opened, synchronize, reopened]` | `contents: read`, `pull-requests: write`, `issues: write` | checkout (`fetch-depth: 0`)；`python3 scripts/agent_review.py`（env：`GITHUB_TOKEN=secrets.GITHUB_TOKEN`, `PR_NUMBER=github.event.pull_request.number`） | PR 评论表 + label `agent-review:pass|warn|fail`；FAIL 退出码 1；**不是 approval** | 无需自定义 secret（用 `GITHUB_TOKEN`） |
| `pr-notify.yml` | `pull_request` types `[opened, synchronize, ready_for_review, reopened]`；`concurrency` per PR cancel-in-progress | `contents: read`, `pull-requests: read`, `checks: read` | job1 `python3 scripts/feishu_pr_notify.py`（EVENT=action）；job2 轮询 check-runs 等 `ci`+`agent-review` 完成（排除 `pr-notify*`），计算 `pass/fail/timeout`，再调 `feishu_pr_notify.py`（EVENT=checks_complete） | 飞书 @ + PR 链接 + head sha7 + checks 状态；**不写 merge 命令** | `LARK_APP_ID`, `LARK_APP_SECRET`, `FEISHU_CHAT_ID`, `FEISHU_ME_OPEN_ID`（可选 `FEISHU_ME_NAME`；用 `github.token` 读 check-runs） |

**`scripts/agent_review.py`（改编自 `../qt-snapshot-recorder/scripts/agent_review.py`）**：

- 发出 PR 评论（标题 `## Agent review (digital twin)`）+ label；评论末尾声明“这是 agent 的确定性评审，不是 approval。关键语义/架构/发布仍由人类负责人审核并合并。”；结果 `FAIL` 返回退出码 1，`WARN`/`PASS` 返回 0。
- 检查项：

| Check | 规则 | 结果 |
|---|---|---|
| commit convention | 首行匹配 `^(feat|fix|test|docs|chore|refactor|perf|build|ci)(\([^)]+\))?: .+`；`Merge ` 开头的整合提交豁免 | 不通过 → FAIL |
| tests for scripts | `scripts/**.py` 有变更时要求 `tests/` 有变更；docs/agents/workflows 变更豁免 | 缺失 → FAIL |
| PR size | `additions + deletions <= 2500` | 超过 → WARN |
| test evidence | PR body 含 `## Test evidence` / `## 验证` / `pytest`（大小写不敏感） | 缺失 → WARN |
| secret scan | diff patch 匹配 `gh[pousr]_...` / `github_pat_...` / `sk-...` / `BEGIN ... PRIVATE KEY` | 命中 → FAIL |

- 实现要求：拆出纯函数 `evaluate(commits, files, body) -> (result, checks)` 以便 `tests/test_agent_review.py` 无需网络测试；HTTP 调用保持 urllib + `GITHUB_TOKEN` + `GITHUB_REPOSITORY` + `PR_NUMBER`；label 不存在时先创建（422 视为已存在）。
- 结果计算：任一 FAIL → FAIL；否则任一 WARN → WARN；否则 PASS；label：`agent-review:pass`(#0e8a16) / `agent-review:warn`(#fbca04) / `agent-review:fail`(#d93f0b)。

**`scripts/feishu_pr_notify.py`（改编自 `../qt-snapshot-recorder/scripts/feishu_pr_notify.py`）**：

- 纯函数 `build_message(event, pr_number, pr_url, pr_title, head_sha, base_ref, head_ref, check_status, me_open_id, me_name="Nat") -> str`，便于单测。
- 文案模板（必须满足：含 `<at user_id="...">`、PR 链接、7 位 head SHA、base←head；**不含任何 merge 命令/群内操作指令**）：
  - opened/updated：`<at ...> PR #N 已开/更新：<url>\n<title>\n<base>←<head> head <sha7>\nchecks 运行中，完成后会再提醒；review/merge 在 GitHub 页面完成。`
  - checks_complete `pass`：`<at ...> PR #N checks 全绿，待 review/merge：<url>\n<title>\n<base>←<head> head <sha7>`
  - checks_complete `fail`：`<at ...> PR #N checks 未通过：<url>\n<title>\nhead <sha7>`
  - checks_complete `timeout`：`<at ...> PR #N checks 未在时限内完成（15 分钟）：<url>\n<title>\nhead <sha7>`
- 凭证从环境变量读取：`LARK_APP_ID` / `LARK_APP_SECRET` / `FEISHU_CHAT_ID` / `FEISHU_ME_OPEN_ID`，缺失直接非 0 退出（fail loud）；仅用 urllib，不引入新依赖。
- `pr-notify` 的 checks job 初始状态设为 `timeout`（避免轮询超时后误报 pass）；等 `ci` 与 `agent-review` 都 completed 后判定 pass/fail；不调用任何 merge/approve API。

**`ci.yml` 本地等价命令**（PR 的 Test evidence 贴输出）：

```bash
python -m compileall -q scripts tests
python -m pytest -q
```

**GitHub Secrets（在 `agent-team-os` 仓库 Settings → Secrets and variables → Actions 配置）**：

| Secret | 用途 | 来源 |
|---|---|---|
| `LARK_APP_ID` | 飞书自建应用 App ID | 与本地 `.env` 相同应用（`agent-team-bridge`） |
| `LARK_APP_SECRET` | 飞书应用 Secret | 同上；不得写入 repo/prompt/群聊 |
| `FEISHU_CHAT_ID` | 目标群 chat_id | 同上 |
| `FEISHU_ME_OPEN_ID` | @ 的审批人 open_id | 同上 |
| `FEISHU_ME_NAME`（可选） | @ 显示名，默认 `Nat` | 可放 repo variable |

无需 `GH_TOKEN` secret：`agent-review` 用 `secrets.GITHUB_TOKEN`；`pr-notify` 的 checks 轮询用 `github.token`。注意：fork PR 不获得 secrets；当前由 developer 推同 repo 分支，不受影响。

**如何在 PR 上验证**：

1. 人（me）先在 `agent-team-os` repo 配置上述 4 个 secrets（只配置名称/值，不进仓库）。
2. developer 从任务分支开 PR（目标 `main`），在 PR 正文填 `## Test evidence`、命令与输出。
3. 观察 Actions：
   - `ci`：compileall + pytest 全绿；PR checks 显示 `ci`。
   - `agent-review`：PR 出现评论表格 + label `agent-review:pass|warn|fail`；确认是非 approval 声明。
   - `pr-notify`：PR opened 与 checks 完成后，飞书群各收到一条 @ + 链接消息；确认含 PR URL、head sha7、checks 状态，且无 merge 命令。
4. 负向验证（可选，临时分支，不合并）：构造不合规 commit message / diff 中假 secret / 只改 `scripts/` 不带测试 → `agent-review` FAIL 并标 `agent-review:fail`；PR body 无 Test evidence → WARN。
5. 证据留档：Actions run URL / PR 评论链接 / 飞书消息截图或 message_id 写入 `evidence/BRIDGE-001/`，并在 `reports/` / PR 中引用。

**平台限制说明**：team repo 若仍为私有 Free 仓库，GitHub 不支持 branch protection/rulesets（API 403），CI / agent-review 会真实运行并显示在 PR 上，但为 advisory，不能强制阻止绕过；人 merge 仍是审批事实（与产品 repo 一致）。若未来改 public / 升级 Pro，可把 `ci` + `agent-review` 设为 required checks。

### 4.8 CLI / 接口变化汇总

| 文件/对象 | 变化 |
|---|---|
| `scripts/feishu_bridge.py` | CLI 参数保持不变；删除关键词路由常量与 `route_intent()`；新增 `fast_path()`；NL 走 `orchestrator_dispatch.dispatch()`；更新 HELP/POLICY 文案；新增日志事件；新增 `FEISHU_BRIDGE_ORCHESTRATOR_TIMEOUT` |
| `scripts/orchestrator_dispatch.py`（新） | `dispatch()` API + CLI（`--question/--sender/--message-id/--project/--timeout/--json/--dry-run`）；JSON 解析、校验、delegate reporter、fail-closed |
| `scripts/orchestrator_tools.py`（新） | CLI 子命令 `facts` / `approvals` / `lookup`；固定输出目录、参数校验、fail loud |
| `scripts/run_agent.py` | 新增 `--readonly`；映射 `denied_tools` → `--disallowedTools`；dry-run 输出最终权限参数；其余兼容 |
| `scripts/query_project_status.py` | reporter 子进程追加 `--readonly`；CLI 与返回结构不变 |
| `agents/orchestrator/*`（新） | `profile.yaml` + 6 个角色文档 + `MEMORY.md` |
| `scripts/agent_review.py` / `scripts/feishu_pr_notify.py`（新） | 确定性 PR 评论/label 与飞书 PR 通知（纯函数可测） |
| `.github/workflows/*`（新） | `ci.yml` / `agent-review.yml` / `pr-notify.yml`；`.github/PULL_REQUEST_TEMPLATE.md` |
| 文档（S4） | `bridge/README.md`、`docs/FEISHU_SETUP.md`、`CLAUDE.md`、`TEAM.md`、`agents/reporter/AGENTS.md`、`DECISIONS.md` 更新为新架构/权限/门禁 |

## 5. 验收标准

> 命令在 team repo 根目录、`qt2026` conda env（或 CI 等价环境）执行；证据统一写入 `evidence/BRIDGE-001/`。所有“完成”声明必须带命令 + 输出 + 证据路径。

| ID | 验收点 | 可执行验证（命令/观察） | 证据 |
|---|---|---|---|
| A1 | 关键词语义路由已移除，仅保留最小快路径 | `python -m pytest tests/test_feishu_bridge.py -q -k "fast_path or help or policy or status"` 通过；`grep -n "KEYWORDS\|route_intent" scripts/feishu_bridge.py` 无输出；测试断言 `/help`、`/status`、`/merge`、`帮我 merge 一下 PR #6` 命中快路径；“PR #6 合并了吗”“帮我更新计划”“汇报项目现状”不命中快路径并调用 dispatch stub | 测试输出 + `evidence/BRIDGE-001/a1-fastpath.txt` |
| A2 | 自然语言交给 orchestrator 并正确回传 | `python -m pytest tests/test_feishu_bridge.py -q -k "orchestrator"` 通过；mock dispatch 断言收到 question/sender_id/message_id；bridge 发 ack + 最终回复（@提问人）；日志含 `orchestrator_start` / `orchestrator_done` | 测试输出 + 日志样例 |
| A3 | 决策 JSON 契约与 fail-closed | `python -m pytest tests/test_orchestrator_dispatch.py -q` 通过：合法 reply、合法 delegate reporter、fenced JSON、嵌入 JSON；非法 JSON / 未知 action / 未知 role / 空 reply / 超时 / runner 非 0 → 固定错误文案（含 `orchestrator` 与 `/status`），不调用 reporter、不降级关键词 | 测试输出 + `evidence/BRIDGE-001/a3-decision.txt` |
| A4 | orchestrator 只读权限硬约束 | `python -m pytest tests/test_orchestrator_profile.py tests/test_run_agent_policy.py -q` 通过（profile 断言：`permission_mode=default`、allowed_tools 精确只读集合、含 `orchestrator_tools.py` 且无 `Bash(python:*)`/Write/Edit）；`python scripts/run_agent.py --role orchestrator --task IM-PERM --instruction "test"` dry-run 输出含 `--permission-mode default`、`--allowedTools` 无 Write/Edit、`--disallowedTools` 含 Write/Edit；实跑尝试写文件/commit 的 live 测试：run JSON `permission_denials` 非空且目标文件不存在 | 测试输出 + dry-run 输出 + `evidence/BRIDGE-001/permission-denial.json` |
| A5 | 聊天状态问答只读（reporter `--readonly`） | `python -m pytest tests/test_run_agent_policy.py tests/test_feishu_bridge.py -q -k "readonly or status"` 通过：`run_agent.py --role reporter --readonly` 构建的命令含 `--permission-mode default`、`--allowedTools Read,Grep,Glob`、`--disallowedTools` 含 Write/Edit/Bash；`query_status()` 的 reporter 子进程含 `--readonly --no-post`；`/status` 快路径 mock 测试通过 | 测试输出 |
| A6 | 确定性工具 wrapper 受约束且可用 | `python scripts/orchestrator_tools.py --help` 列出 `facts/approvals/lookup`；`python scripts/orchestrator_tools.py lookup T-001` 有匹配输出；`python scripts/orchestrator_tools.py facts --project qt-snapshot-recorder`（需平台 token/网络）只写 `runs/status/ORCH-*.facts.json` 并打印路径；未知子命令/非法项目非 0 退出；`python -m pytest tests/test_orchestrator_tools.py -q` 通过 | 命令输出 + `evidence/BRIDGE-001/a6-tools.txt` |
| A7 | transport 回归与模拟入口 | `python -m pytest tests/test_feishu_bridge.py -q` 全部通过（白名单、@mention、非文本、群过滤、WS 去重持久化、队列、串行处理）；`python scripts/feishu_bridge.py --simulate "/help" --dry-run` 输出 HELP 且不发飞书（打印 `[DRY-RUN SEND]`）；`--simulate "/status" --dry-run` 走状态简报（需要 `.env` + claude CLI） | 测试输出 + simulate 输出 |
| A8 | 审计日志与运行记录可追溯 | 测试或 simulate 后检查 `runs/bridge/bridge.log`：包含 `message_id`、`action`、`intent`、`reason`、`delegate_role`、`run`、`elapsed_s`、`error`（截断），无 token/secret；`runs/*-orchestrator-*.json` 存在并与 message_id 对应 | `evidence/BRIDGE-001/bridge-log-sample.txt` + run JSON 路径 |
| A9 | team repo CI 生效 | 本地 `python -m compileall -q scripts tests && python -m pytest -q` 退出 0（输出测试统计）；PR 上 Actions `ci` 运行并 pass（run URL 留档） | `evidence/BRIDGE-001/a9-ci.txt` + Actions URL |
| A10 | team repo agent-review 生效 | `python -m pytest tests/test_agent_review.py -q` 覆盖 commit 规范、scripts 缺测试、PR size、test evidence、secret scan、PASS/WARN/FAIL 汇总；测试 PR 上出现评论表 + label `agent-review:*` + non-approval 声明；可选负向分支验证 FAIL | 测试输出 + PR 评论链接/截图 |
| A11 | team repo pr-notify 生效 | `python -m pytest tests/test_feishu_pr_notify.py -q` 覆盖 opened / checks pass / fail / timeout 文案，断言含 `<at user_id=`、PR URL、sha7，且不含 merge 命令；测试 PR 上飞书群收到 opened + checks_complete 两条通知且无 merge 命令 | 测试输出 + `evidence/BRIDGE-001/feishu-pr-notify.png`（或 message_id/日志） |
| A12 | 文档与流程一致、审批可追溯 | S4 文档更新完成（bridge README / FEISHU_SETUP / CLAUDE / TEAM / reporter AGENTS / DECISIONS）；`grep -n "route_intent\|query_project_status" bridge/README.md docs/FEISHU_SETUP.md` 内容反映新架构；PLAN/ADR 经人类在 GitHub PR review/merge 批准（非 chat-only）；reviewer 无 must-fix | 文档 diff + PR 链接/review 记录 |

## 6. 实施拆分

> 每个 Slice 一个 owner、一个独立 worktree/分支、一个小 PR；测试随代码提交，commit 约 1–1.5k 行；未获 G1 批准前不开始实现。

| Slice | 内容 | 主要文件 | Owner | Reviewer | Gate | 依赖 | 覆盖验收 |
|---|---|---|---|---|---|---|---|
| S1 Orchestrator 角色与 runner 权限硬化 | 新增 orchestrator role 目录（profile + 6 文档 + MEMORY）；`run_agent.py` 支持 `--disallowedTools` 与 `--readonly`；`query_project_status.py` reporter 加 `--readonly`；新增权限/runner 单测 | `agents/orchestrator/*`、`scripts/run_agent.py`、`scripts/query_project_status.py`、`tests/test_orchestrator_profile.py`、`tests/test_run_agent_policy.py` | developer | reviewer | gatekeeper | 无 | A4, A5 |
| S2 确定性工具 + dispatch + bridge 瘦身 | 新增 `orchestrator_tools.py`、`orchestrator_dispatch.py`；`feishu_bridge.py` 删除关键词路由、加 `fast_path()`、接入 dispatch、更新帮助/策略文案与日志；更新/新增单测；提交可拆 2 个 commit（工具+dispatch / bridge 集成） | `scripts/orchestrator_tools.py`、`scripts/orchestrator_dispatch.py`、`scripts/feishu_bridge.py`、`tests/test_orchestrator_tools.py`、`tests/test_orchestrator_dispatch.py`、`tests/test_feishu_bridge.py` | developer | reviewer | gatekeeper | S1 | A1, A2, A3, A6, A7, A8 |
| S3 Team repo GitHub Actions 门禁 | 新增 3 个 workflow、PR 模板、`agent_review.py`、`feishu_pr_notify.py` 及纯函数单测；human 配置 repo secrets；在 PR 上验证 | `.github/workflows/{ci,agent-review,pr-notify}.yml`、`.github/PULL_REQUEST_TEMPLATE.md`、`scripts/agent_review.py`、`scripts/feishu_pr_notify.py`、`tests/test_agent_review.py`、`tests/test_feishu_pr_notify.py` | developer | reviewer | gatekeeper | 无（与 S1/S2 文件不重叠，可并行 worktree） | A9, A10, A11 |
| S4 文档与索引更新 | 更新 bridge README / FEISHU_SETUP / CLAUDE / TEAM / reporter AGENTS / DECISIONS；补齐新环境变量、secrets、验证步骤与权限矩阵；记录架构决策 accepted 状态（待 human 批准后） | `bridge/README.md`、`docs/FEISHU_SETUP.md`、`CLAUDE.md`、`TEAM.md`、`agents/reporter/AGENTS.md`、`DECISIONS.md` | planner | reviewer | gatekeeper | S2、S3（内容依赖；可先草稿） | A12 |

说明：

- S1 + S2 是本次语义层改造主链路，S3 是工程门禁，S4 文档收尾；所有 PR 都必须由人 review/merge。
- 计划批准后：planner 按流程补任务卡/BOARD 更新（由 reporter 维护 BOARD），developer 按 Slice 起 worktree；gatekeeper 在 `evidence/BRIDGE-001/` 收齐证据并在 `reports/` 出 GATE 报告。

## 7. 风险与缓解

| ID | 风险 | 影响 | 缓解 | Owner |
|---|---|---|---|---|
| RB-01 | 每条自然语言消息触发一次 CC CLI，延迟/成本上升；串行 worker 排队 | 群响应慢、成本 | 通用 ack；orchestrator 超时 180s；run JSON 记录 elapsed/cost；队列上限 100 + 日志；必要时后续引入并发/缓存 | developer |
| RB-02 | 聊天文本提示注入，诱导 orchestrator 写文件/越权 | 安全/数据污染 | 白名单用户限定；orchestrator 无写工具；wrapper 固定子命令；delegate allowlist 仅 reporter；bridge 策略快路径 + orchestrator hard rule 双层拒绝；失败 fail closed | planner/developer |
| RB-03 | orchestrator 输出非 JSON / 非法 action / 编造 delegate role | 消息发送失败或错误路由 | 严格 parser + 校验 + 固定兜底文案；单元测试覆盖；日志记录 raw error；不静默降级 | developer |
| RB-04 | reporter 聊天路径仍具写权限 | 违反只读分级 | `run_agent.py --readonly` 覆盖 allowed/disallowed tools；`query_project_status.py` 强制携带；单测断言命令参数；live `permission_denials` 证据 | developer/reviewer |
| RB-05 | CC CLI / 依赖缺失或模型不可用 | NL 问答不可用 | fail closed 明确告知 + 提示 `/status`；`orchestrator_dispatch.py --dry-run` 可检查 instruction；runbook 记录排查；`/status` 快路径不依赖 orchestrator | gatekeeper |
| RB-06 | 平台工具（GitHub）不可用或被限流 | 事实查询失败 | wrapper 非 0 退出、不缓存旧结果；orchestrator 如实回复“无法读取权威事实/待确认”；collector/query_approvals 既有 fail closed | developer |
| RB-07 | team repo 私有 Free 无 branch protection；漏配 Secrets 导致 pr-notify 失败 | 门禁可绕过或通知缺失 | 文档明确 advisory + 人 merge；Secrets 配置列为本周期前置；workflow 缺 secret fail loud；PR 验证步骤检查通知到达 | me/gatekeeper |
| RB-08 | 文档未同步（旧 docs 仍描述关键词路由/status 前置） | 团队上下文误导 | S4 集中更新并 grep 校验；CLAUDE/README/FEISHU_SETUP/TEAM/DECISIONS 同步 | planner |
| RB-09 | 范围蔓延到多轮续聊/流式卡片 | 交付延迟 | 明确非目标；后续独立 PLAN/ADR 处理 | planner |
| RB-10 | 密钥泄露 | 安全事件 | `.env`/GitHub Secrets 管理；不进日志/prompt/repo；agent_review secret scan；`.gitignore` 覆盖 `.env` | me/developer |

## 8. 需要人决定的问题（最多 3 条）

| ID | 问题 | 选项 | 默认建议 | 影响 |
|---|---|---|---|---|
| D1 | 聊天入口收到“修改代码/文档/流程”请求时，是否自动派发 developer（worktree/分支/PR）？ | A. v1 只回复流程指引（不写文件、不派发、不 push）；B. 自动创建 handoff/触发 developer | **A**：v1 只读回复 + 日志记录；变更必须由人显式派发 developer，按 G0→G1→G2 流程走 PR；后续若需自动派发另提 PLAN/ADR | 决定权限边界与是否给聊天入口间接写权限 |
| D2 | orchestrator 的 `delegate` 范围：v1 是否只允许转交 reporter？ | A. 仅 `delegate` → reporter（状态/进度简报）；其他只读问题由 orchestrator 直接读文档回答；B. 同时允许转交 planner/reviewer/gatekeeper 做只读咨询 | **A**：仅 reporter；schema 预留 `role` 与 allowlist 常量，后续扩展只读咨询需单独验收 | 决定 v1 复杂度、延迟和角色权限风险 |
| D3 | Team repo GitHub Secrets 与门禁强度：是否由 me 在 `agent-team-os` 配置 4 个飞书 secrets，并接受私有 Free 下 advisory 门禁？ | A. 配置 `LARK_APP_ID`/`LARK_APP_SECRET`/`FEISHU_CHAT_ID`/`FEISHU_ME_OPEN_ID`；CI/agent-review 仅 advisory，人 merge 为事实；B. 另建 public sandbox / 升级 Pro 启用 required checks / 建 GitHub App | **A**：与产品 repo 一致；不建 App；后续需要强制门禁时再选 public sandbox/Pro/App | 决定 A9–A11 能否在 PR 上真实验证、飞书通知是否可达 |

## 9. 后续（不在本次范围）

- 多轮续聊（`--resume` / `--session-id` + thread/session store）与流式/交互卡片。
- `delegate` 扩展到 planner / reviewer / gatekeeper 的只读咨询；从聊天发起 formal change handoff（需人类审批/派发）。
- LLM 语义 reviewer GitHub Action（当前 agent-review 仅确定性检查）。
- 独立 reviewer 身份（GitHub App）、branch protection / required checks。
- orchestrator 调用的并发/去重/缓存策略与成本观测面板。

## 10. 审批与完成定义

- 本文与 `docs/adr/ADR-BRIDGE-001-thin-transport-orchestrator.md` 提交后，通过 GitHub PR review/merge 完成 G1 批准（me 技术取舍 + leader 范围/计划）；**chat-only 回复不算审批**。批准后更新 Status/Approved-in 与 `DECISIONS.md`。
- 每个 Slice 完成必须满足 DoD：验收标准全部有可执行证据（命令 + 输出 + 产物）；CI 通过；reviewer must-fix 全部关闭；PR 由人 merge 且 commit SHA 可追溯；证据归档 `evidence/BRIDGE-001/`；gatekeeper 报告与 BOARD/文档更新；无密钥入库。
- 任何范围/验收变化回到 G0/G1，由 leader 批准并由 planner 更新本文档与 `DECISIONS.md`。
