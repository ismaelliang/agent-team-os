# ADR-BRIDGE-001 薄 transport + orchestrator agent（取代关键词语义路由）

Status: proposed（待 PLAN-BRIDGE-001 批准）
Date: 2026-12-15
Owner: planner
Deciders: leader（范围/计划）、me（技术取舍）
Links: `docs/plans/PLAN-BRIDGE-001.md`、`scripts/feishu_bridge.py`、`scripts/query_project_status.py`、`scripts/run_agent.py`、`baseline: a268a43`

## Context

`agent-team-os` 是团队 meta 层项目，也必须遵守 plan → 人批准 → developer 实现 → reviewer 独立审查 → 人 merge 的流程。

当前 `scripts/feishu_bridge.py`（PR #6，merge `a268a43`）已经具备可用的 **transport 能力**：`lark-oapi` WebSocket 长连接（`--transport poll` 为 REST 轮询 fallback）、白名单/群过滤/@mention、持久化 message_id 去重、事件快速入队 + 串行 worker、ack/最终回复与 JSONL 日志。这部分是基础设施，应保留。

问题在语义层与权限层：

1. **关键词路由不可扩展且会误判**：`route_intent()`（`feishu_bridge.py:207-219`）依赖 `STATUS_KEYWORDS` / `HELP_KEYWORDS` / `POLICY_KEYWORDS` / `THANKS_KEYWORDS`（`:65-74`），只有 help / policy / status / thanks 四类；默认 fallback 一律当 status 交给 reporter（`:219`）。例如：
   - “PR #6 合并了吗”含“合并” → 被当成 policy 请求（误判）；
   - “帮我更新计划”含“计划” → 被当成 status 查询（误判）；
   - 协议/设计/审批状态/代码位置等问题无法路由到 planner/reviewer 或直接由 agent 阅读文档回答。
2. **确定性脚本被当成所有消息的前置门槛**：所有非 help/policy/thanks 消息都会先跑 `query_project_status.py`（`query_project_status.py:135-217`）：先执行 collector（`:150-161`）再固定调用 `run_agent.py --role reporter`（`:166-179`）。哪怕只是问一句协议规则，也先跑 collector + reporter；collector 成为语义入口的前置依赖，而不是 agent 可选的工具。
3. **问答路径没有只读硬边界**：reporter 的 `profile.yaml` 有 `Write`、`permission_mode: acceptEdits`、以及 `teamctl.py` / `feishu_notify.py` 等可写/可发送工具；`run_agent.py:134-149` 只把 `allowed_tools` 转成 `--allowedTools`，完全忽略各 profile 里的 `denied_tools`，也没有只读调用模式。聊天问答由 reporter 承载，就无法保证“问答/查询类只读”。
4. **meta repo 缺少工程门禁**：team repo 没有 `.github/` 目录，没有 CI / agent-review / pr-notify；PR #6 是直接合并的，测试只在本地跑过（2026-12-15 本地 `python -m pytest tests/test_feishu_bridge.py -q` = 11 passed）。

新的需求边界（优先级 1–3）：

1. `feishu_bridge.py` 只做 transport / 基础设施：事件、鉴权、白名单、@mention、去重、队列、会话映射、调用 agent、回复渲染；不承载业务语义路由。
2. 语义层 = 极少数确定性快路径/安全兜底 + 由 CC CLI 拉起 orchestrator agent。orchestrator 读团队协议与 docs，按需调用确定性工具/脚本，决定回答或转交对应角色；确定性脚本不作为所有消息的前置门槛。
3. 权限分级：问答/查询只读；修改代码/文档/流程必须走 developer + 独立 worktree/分支 + 测试 + PR，不能从聊天入口直接 push/修改；approve/merge/tag 只能由人在 GitHub 网页完成。
4. 补齐 team repo 的 GitHub Actions：CI、agent-review（确定性评论 + label，非 approval）、pr-notify（飞书 @ + 链接，无 merge 命令，GitHub Secrets）。
5. 不在本次范围：多轮续聊（session resume）与流式卡片。

## Options

### 主决策：语义层放在哪里

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| O1 继续扩关键词路由 | 在 bridge 里加更多关键词 / 正则 / 正则优先级 | 无 LLM 延迟；零成本；测试简单 | 意图一多就互相冲突；无法理解“PR #6 合并了吗”与“帮我 merge”的差别；新意图都要改代码；违背本次需求 |
| O2 薄 transport + 独立 orchestrator 角色（选定） | bridge 只保留显式快路径；其余消息经 `orchestrator_dispatch.py` 调用 `run_agent.py --role orchestrator`；orchestrator 只读、输出结构化决定（reply / delegate） | 语义扩展 = 读写角色档案/文档；权限可用 profile + runner 白名单硬约束；复用现有 `run_agent.py` / `teamctl brief` / CC CLI；每次运行有 `runs/*.json` 审计 | 每条自然语言消息有 LLM 延迟与成本；需要 JSON 契约与 fail-closed；需要防止提示注入 |
| O3 bridge 内直接调通用 LLM | bridge 自己拼 prompt 调 CLI/模型，无 role profile | 少一层封装 | bridge 变成语义层与 prompt 仓库；没有角色档案/权限白名单/审计记录；权限边界靠 prompt 口头约定 |
| O4 复用 reporter 作为 orchestrator | 给 reporter 加路由职责与工具 | 不新增角色目录 | reporter 是可写角色（BOARD/报告/飞书发送），与“问答只读”冲突；职责混杂；运行记录与单写者语义混乱 |

### 子决策

| 子问题 | 备选 | 选择 |
|---|---|---|
| 快路径保留什么 | 全给 orchestrator / 保留极少数显式命令 + 策略兜底 | `/help`、`/status`、`/merge` `/approve` `/tag` `/release` + 明确祈使句策略拒绝；其余全部交 orchestrator |
| 显式 `/status` 怎么走 | 交给 orchestrator / 确定性快路径 | 保留确定性快路径 `query_project_status.py`（已验证、低风险、orchestrator 不可用时仍可用） |
| 确定性工具如何暴露 | 允许 agent 直接 `Bash(python:*)` / 白名单直接跑脚本 / 受约束 wrapper | 新增 `scripts/orchestrator_tools.py`，只暴露 `facts` / `approvals` / `lookup`，固定参数约束与 `runs/status/` 输出目录 |
| 聊天中调用 reporter 的状态问答如何只读 | 信任 reporter profile / 新增只读 profile / runner `--readonly` 覆盖 | `run_agent.py --readonly`：固定只读工具集 + `permission_mode=default`，供聊天路径使用；同时把 profile `denied_tools` 映射到 `--disallowedTools` |
| v1 转交范围 | 全部角色 / 仅 reporter | 仅 `delegate` 到 reporter（复用现有状态简报）；其他角色只读咨询与写操作转交列为后续 |

## Decision

采用 **O2：薄 transport + 独立只读 orchestrator 角色 + 受约束确定性工具**。

1. **Transport 层（`scripts/feishu_bridge.py`）**
   - 保留：WS 长连接 / poll fallback、Token 与发送、chat_id/白名单/@mention 过滤、持久化去重、有界队列 + 串行 worker、日志、6000 字符截断。
   - 删除：`STATUS_KEYWORDS` / `HELP_KEYWORDS` / `POLICY_KEYWORDS` / `THANKS_KEYWORDS` 关键词语义路由与默认 status fallback。
   - 仅保留 `fast_path(text)`：
     - 首 token 为 `/help` → 静态帮助；
     - 首 token 为 `/status` → ack + `query_project_status.py` 状态简报；
     - 首 token 为 `/merge` `/approve` `/tag` `/release`，或匹配“祈使句 + merge/approve/合并/合入/打 tag/发布”正则 → 确定性策略拒绝（人在 GitHub 操作）；
     - 其他一律 `None` → orchestrator dispatch。没有关键词列表，没有语义 fallback。
   - 自然语言消息：先发通用 ack（“收到，正在处理，稍等…”），调用 `orchestrator_dispatch.dispatch()`，再把结果 @ 提问人发送；失败时发固定 fail-closed 提示（不降级为关键词路由、不编造内容）。

2. **Orchestrator 角色（新增 `agents/orchestrator/`）**
   - 新角色，不新建飞书 App；仍由现有 `agent-team-bridge` bot 接收消息，bridge 只负责拉起。
   - `profile.yaml`：`workdir: agent-team`（cwd=team repo，`run_agent.py` 自动 `--add-dir` 产品 repo）、`permission_mode: default`、`allowed_tools` 仅 `Read` / `Grep` / `Glob` / `Bash(git log:*)` / `Bash(git diff:*)` / `Bash(git status:*)` / `Bash(python scripts/orchestrator_tools.py:*)`；`denied_tools` 明确禁止 `Write` / `Edit` / `NotebookEdit` / `git commit` / `git push` / `gh pr create` / `gh pr merge` / `git tag` / `rm` / `sudo`。
   - 调用：`python scripts/run_agent.py --role orchestrator --task IM-ORCH-<stamp>-<mid6> --live --no-post --timeout <FEISHU_BRIDGE_ORCHESTRATOR_TIMEOUT>`；不跑 collector 作为前置条件，不自动投递总线消息。
   - 输出：严格 JSON 决策对象，`action` ∈ `{"reply","delegate"}`；`delegate.role` 仅允许 `"reporter"`；非法/超时/为空 → fail-closed。
   - 角色文档规定：读 `GATES.md` / `PROTOCOL.md` / `TEAM.md` / `docs/*` / `BOARD.md` 与产品 docs；权威事实来自平台/工具；不编造；approve/merge/tag 一律拒绝并说明政策；修改代码/文档/流程的请求只解释必须走 developer + worktree/分支 + 测试 + PR，不写任何文件。

3. **确定性工具层**
   - 保留 `collect_report_facts.py`、`query_approvals.py`、`lookup_id.py`、`query_project_status.py` 作为确定性工具/脚本。
   - 新增 `scripts/orchestrator_tools.py` 作为 orchestrator 唯一脚本入口：
     - `facts --project <name>` → 调 `collect_report_facts.py --period status --no-context --no-feishu --out runs/status/ORCH-<stamp>.facts.json`，只打印 `facts_path` 与摘要（不暴露任意 `--out`）；
     - `approvals --project <name|team> [--pr N]` → 调 `query_approvals.py` 输出平台 review/merge 事实；
     - `lookup <ID>` → 调 `lookup_id.py` 查代号（T-001 / ADR-* / G1 等）。
   - orchestrator 不得调用任意 `Bash(python:*)`；wrapper 不接受未知子命令、任意输出路径、飞书发送参数；平台不可用 exit 非 0，由 orchestrator 如实说明“无法读取权威事实 / 待确认”。
   - 确定性 collector 不再是所有消息的前置门槛：只有 `/status` 快路径、orchestrator 的 `delegate=reporter` 或 orchestrator 主动调用 `facts` 时才运行。

4. **调用与权限执行（`scripts/run_agent.py` / `scripts/query_project_status.py`）**
   - `run_agent.py` 把 profile 的 `denied_tools` 映射为 `--disallowedTools`（本机 `claude --help` 已确认支持 `--allowedTools` / `--disallowedTools` / `--permission-mode`）。
   - `run_agent.py` 新增 `--readonly`：强制 `permission_mode=default`、allowedTools 固定为 `Read,Grep,Glob`、disallowedTools 追加 `Write,Edit,NotebookEdit,Bash`；用于聊天中调用原本可写角色做只读问答。
   - `query_project_status.py` 调用 reporter 时追加 `--readonly --no-post`；输出与 fallback 行为保持兼容。
   - 修改代码/文档/流程仍只通过 developer + 独立 worktree/分支 + 测试 + PR；聊天入口不直接写文件、不 commit、不 push、不开 PR；approve/merge/tag 仍只能由人在 GitHub 网页完成，不维护本地审批账本。

5. **调度模块（新增 `scripts/orchestrator_dispatch.py`）**
   - 职责：构造 orchestrator instruction（问题、sender、message_id、可用工具、硬规则、JSON schema）→ 调 `run_agent.py` → 定位 `runs/*-orchestrator-<task_id>.json` → 解析/校验决策 → 若 `delegate=reporter` 调 `query_status` → 返回统一结果 dict。
   - 解析器容忍裸 JSON、```json fenced、文本中嵌入 JSON 对象；任何解析/校验失败返回 `action=error` 固定兜底文案（含 `/status` 提示），日志记录 `error`，不静默降级。
   - 提供 CLI 供手工/门禁验证：`--question`、`--sender`、`--message-id`、`--project`、`--timeout`、`--json`、`--dry-run`（只打印 instruction，不调模型）。

6. **Team repo 工程门禁（`.github/workflows/` + `scripts/`）**
   - `ci.yml`：PR/push 到 `main`；`python -m compileall -q scripts tests` + `python -m pytest -q`；无 secrets。
   - `agent-review.yml`：PR opened/synchronize/reopened；`scripts/agent_review.py`（改编自产品 repo 同名脚本）做确定性检查（commit 规范、`scripts/` 变更需带 `tests/`、PR 体积、Test evidence、secret 扫描），发 PR 评论 + `agent-review:pass|warn|fail` label；**不是 approval**，FAIL 退出码 1。
   - `pr-notify.yml`：PR opened/synchronize/ready_for_review/reopened；`scripts/feishu_pr_notify.py` 发飞书 @ + PR 链接 + head SHA + checks 状态；等待 `ci` / `agent-review` 完成后补发一次；**不写 merge 命令**；使用 GitHub Secrets：`LARK_APP_ID`、`LARK_APP_SECRET`、`FEISHU_CHAT_ID`、`FEISHU_ME_OPEN_ID`（可选 `FEISHU_ME_NAME`）。
   - 私有 Free repo 无 branch protection/rulesets，三者均为 advisory 门禁；人 merge 仍是审批事实。若未来改 public/Pro 或引入分支保护，可把 `ci` + `agent-review` 设为 required checks。

## Consequences

正面：

- 自然语言理解与文档阅读交给 orchestrator，新增意图（协议问答、PR/审批状态、设计解释、变更请求引导）无需再改 bridge 关键词。
- 权限边界可验证：orchestrator 的 allowed/denied tools 与 `--readonly` 都能用 dry-run/单测/实跑 `permission_denials` 检查；聊天入口无写权限。
- 每次自然语言处理都有 `runs/*-orchestrator-*.json` + `runs/bridge/bridge.log` 审计链；失败显式暴露（fail closed）。
- 确定性脚本仍在，且在 `/status` 与 reporter 委派中保留确定性 facts 路径；没有事实时不会编造。
- team repo 补齐 CI / agent-review / pr-notify，后续 PR 有评论、label、飞书通知与本地测试门禁。

代价与风险：

- 每条自然语言消息增加一次 CC CLI 调用（延迟与成本）；串行 worker 下高并发会排队。缓解：180s 超时、ack、日志记录 elapsed/cost、队列有界；后续再评估并发。
- 聊天文本可能包含提示注入。缓解：仅白名单用户可触发；orchestrator 无写工具；脚本入口受约束；delegate 仅 reporter；解析器严格校验；策略拒绝在 bridge 与 orchestrator 双层存在。
- orchestrator 输出 JSON 漂移/解析失败。缓解：instruction 明确“仅输出 JSON”、解析器容错、测试覆盖、失败固定兜底且不编造。
- GitHub Secrets 未配置时 `pr-notify` 会失败（fail loud），需 human 在 `agent-team-os` 仓库配置 4 个 secret；fork PR 不获得 secrets（当前同 repo 分支工作流不受影响）。
- 私有 Free 仓库无法强制 required checks；仍需人执行 merge 并检查 checks。
- reporter 正式报告（非聊天）仍保留写权限；只有聊天问答路径强制 `--readonly`，需在实现中用单测与实跑证据确认。

后续（不在本次范围）：

- 多轮续聊（`--resume` / `--session-id` + thread/session store）、流式卡片、交互按钮。
- orchestrator `delegate` 扩展到 planner / reviewer / gatekeeper 的只读咨询；从聊天创建 formal change handoff（需人类审批/派发，另行设计）。
- LLM 语义 reviewer GitHub Action（当前 agent-review 仅确定性检查）。
- 独立 reviewer 身份（GitHub App）与 branch protection / required checks。
