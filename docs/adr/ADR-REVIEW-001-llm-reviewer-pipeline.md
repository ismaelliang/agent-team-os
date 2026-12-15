# ADR-REVIEW-001 LLM Reviewer 流水线（wrapper 驱动只读 reviewer + 结构化 REVIEW + 质量闭环）

Status: proposed（待 PLAN-REVIEW-001 批准）
Date: 2026-12-15
Owner: planner
Deciders: leader（范围/计划）、me（技术取舍/合入）
Links: `docs/plans/PLAN-REVIEW-001.md`、`agents/reviewer/profile.yaml`、`agents/reviewer/AGENTS.md`、`agents/reviewer/TOOLS.md`、`scripts/run_agent.py`、`scripts/feishu_notify.py`、`scripts/query_approvals.py`、`../qt-snapshot-recorder/scripts/agent_review.py`、`../qt-snapshot-recorder/docs/reviews/REVIEW-T-002.md`、`../qt-snapshot-recorder/docs/reviews/REVIEW-T-002-r2.md`、`../qt-snapshot-recorder/scripts/agent_review.py`、baseline: `main@a268a43`

## Context

1. **确定性 `agent-review` 没有语义评审能力**。产品 repo 的 `scripts/agent_review.py:66-120` 只检查 commit 规范、`src/` 是否带 `tests/`、PR 行数、Test evidence 文本、secret 正则；`:121-123,153` 在没有 FAIL 且无 WARN 时直接 PASS，不会核对验收 A1..An、契约一致性、边界语义或静默失败。它在 GitHub Actions 中发评论 + label，是机械门禁，不是 semantic reviewer。
2. **已有真正的 LLM reviewer，但仍是手工、非结构化、未绑定 commit**。
   - 两次手工 `scripts/run_agent.py --role reviewer`（`runs/20261214-123553-reviewer-T-002.json`、`runs/20261214-124315-reviewer-T-002.json`）分别产出 `docs/reviews/REVIEW-T-002.md`（找出 M1 A2 干净环境不可复现、M2 `symbol` vs `instrument_id`）与 `REVIEW-T-002-r2.md`（核对 M1/M2 关闭，报残余 R-S1/R-S4/R-S5）。
   - 但绑定范围（`432ac97..HEAD`、`cda11ce..febfee0`）只写在自然语言 instruction 中，没有程序化 SHA 校验；输出是自由 Markdown，没有 coverage/owner/verdict schema；产物路径一度漂移（run 结果写到 team repo `reviews/`，最终文件在 product repo `docs/reviews/`）；上一轮未关闭 findings 靠人手写进 instruction；没有自动摘要/飞书通知。
3. **权限约束是软的**。`agents/reviewer/profile.yaml:6` 为 `permission_mode: acceptEdits`，`:11` 的 `allowed_tools` 含 `Write`；`scripts/run_agent.py:113-150` 只把 `allowed_tools` 转 `--allowedTools`，完全忽略 profile 的 `denied_tools`（`:15-19`），也没有只读模式；两次手工 run 出现 4 次 / 1 次 `permission_denials`。角色文档的“只读/不跑 pytest”只是文字约束。
4. **流程要求**：`GATES.md §2` 要求 reviewer 只提问题、不点通过，问题按类型路由（实现/测试→developer；契约/语义→planner + me；架构/不可逆→me；范围/时间→leader）；`GATES.md §3` / `docs/IDENTITY_AND_EXECUTION.md` 规定审批事实在代码平台（人 merge），本地不维护审批账本；确定性 CI/pytest/GATE 是硬事实；LLM review 只能是 advisory 证据。
5. **触发条件**：v1 不要求 GitHub/GitLab Actions；核心是 git commit + 独立 agent + 结构化 REVIEW 文件 + 筛选摘要给 `me`。另有一个尚未合入的相邻计划 `PLAN-BRIDGE-001`（分支 `docs/bridge-orchestrator-plan`，commit `c29e430`，未进 main `a268a43`）的 S1 计划给 `run_agent.py` 增加 `denied_tools → --disallowedTools` 与 `--readonly`；本决策需要明确复用/自包含关系。
6. **质量风险**：LLM reviewer 容易“走过场”（无 blocking 就只写 LGTM）、误报或漏报；如果没有种子缺陷集、历史回放和指标反馈，流水线会退化成第二个“永远 PASS”的脚本。

## Options

### 主决策：LLM semantic review 的形态

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| O1 只用确定性 `agent_review.py` 加更多规则 | 继续加正则/行数/文件规则 | 快、零成本、确定 | 无法判断语义、契约、边界正确性与测试有效性；无法达到“真 review 价值” |
| **O2 wrapper 驱动的独立只读 reviewer（选定）** | 新增 `scripts/run_review.py`：确定性收集绑定 base..head 的上下文 → 起 `run_agent.py --role reviewer`（只读工具、无写权限）→ 要求输出严格 JSON → wrapper 校验/去重/路由/渲染 REVIEW → 可选 publish/PR 评论/飞书摘要 → run JSON/日志审计 | 复用既有角色与 `run_agent.py`；绑定 SHA 可复算；结构化可自动校验/统计/质量评估；权限硬约束；不依赖 Actions；REVIEW 由 wrapper 写，agent 无写副作用 | 需新 wrapper + schema + 权限改造；每轮有 LLM 延迟与成本（历史 run 2–4 分钟、$1–3）；输出可能格式漂移（需校验/失败显性） |
| O3 GitHub Actions 直接调 LLM API | 在 workflow 里放 prompt 调外部模型 API 做 review | 自动触发、平台评论 | 需要 repo Secret/LLM key；fork PR 拿不到 secrets；成本/超时/并发复杂；权限与注入面更大；v1 强依赖平台；且绕开 team 角色/审计体系 |
| O4 reviewer agent 自由 Markdown + 自己写文件/发消息 | 延续手工方式，只加自动调用 | 无需 schema/wrapper | 无法绑定 SHA/校验 coverage/路由/统计；agent 拥有写权限与消息权限违反边界；自由文本无法做质量召回评估；历史已证明路径漂移与权限 denials |

### 子决策

| 子问题 | 备选 | 选择 |
|---|---|---|
| 输出格式 | 自由 Markdown / 严格 JSON（wrapper 校验） | **严格 JSON schema（`review-1.0`）+ 确定性后处理**；Markdown 由 wrapper 渲染 |
| 审查工作区 | developer 的脏 worktree / 只读 main checkout / clean detached worktree @ head_sha | **clean detached worktree @ head_sha**（team repo `worktrees/review-...`），base 文档从 base_sha 读取防移动球门 |
| 谁写 REVIEW/评论/飞书 | reviewer agent / wrapper / 各自直连 | **只由 wrapper 按 flag 写**；reviewer 仅返回 JSON |
| reviewer 权限 | 信任 profile 文字约束 / `acceptEdits` + Write / 只读 allowlist + denied_tools 转 `--disallowedTools` | **`permission_mode: default`、allowed 仅 Read/Grep/Glob + 只读 git、denied 全量写/提交/审批/消息工具**；reviewer 不使用通用 `--readonly`（会禁掉只读 git Bash） |
| `run_agent.py` 改造 | 仅 REVIEW-001 实现 / 等 BRIDGE-001 / 两个计划各写一份 | **共享接口、单写者**：先合入者实现 `denied_tools → --disallowedTools` 与 `--readonly`，后合入者复用；REVIEW-001 A4 自包含验收，不依赖 BRIDGE-001 合并 |
| pytest 执行 | 允许 / 禁止（默认）/ 由人逐次授权 | **v1 禁止（REVIEW-001/D1 默认 A）**：静态审查 + 阅读 CI/GATE 证据；无法验证项标 unchecked；与 reviewer `TOOLS.md` 和 gatekeeper 分工一致 |
| REVIEW 文件写 repo | 自动写 `docs/reviews/` / 默认 runtime + `--publish` / 只 runtime | **默认 runtime `runs/reviews/<run_id>/`；显式 `--publish` 才写 `docs/reviews/`（meta 写 team `reviews/`）；wrapper 不 commit/push**（REVIEW-001/D2 默认 A） |
| 通知 | 自动发 PR 评论 + 飞书 / 飞书默认 + PR 评论 opt-in / 全部手工确认 | **飞书摘要默认发（`--no-notify` 可关）；PR 评论默认关（`--post-pr-comment` opt-in）**（REVIEW-001/D3 默认 A）；群只发 @ + 摘要/链接，无 merge 命令 |
| 触发 | Actions / 本地手动 / 飞书 @bot | **v1 本地手动 `run_review.py --live`**；Actions/webhook/@bot 作为后续（说明 secrets、fork、权限、延迟/成本风险） |
| 质量保证 | 只靠 prompt / 结构化约束 + 种子缺陷集 + 历史回放 + 指标 | **三者同时**：coverage 完备性校验 + 禁止 LGTM + seed 缺陷集 + T-002 历史回放 + 召回/误报/采纳/漏报反馈闭环 |

## Decision

采用 **O2：wrapper 驱动的独立只读 reviewer + 严格 JSON 输出 + 确定性后处理 + 质量评估闭环**。

1. **wrapper `scripts/run_review.py`**（确定性，团队 meta 脚本）
   - CLI：`--project --task --base --head [--pr] [--round] [--live|--dry-run] [--publish] [--post-pr-comment] [--no-notify|--notify-preview] [--prev-review] [--task-file] [--max-diff-lines] [--allow-large] [--timeout] [--keep-worktree] [--force-publish]`；默认 dry-run，`--live` 才调模型。
   - 解析并校验 full 40 位 `base_sha`/`head_sha`（`base` 必须是 `head` 祖先），创建 clean detached worktree @ `head_sha`；产物目录 `runs/reviews/<run_id>/`。
   - 确定性收集上下文并写 manifest：任务卡 + 验收 A1..An + non-goals；base_sha 版本的 SPEC/ADR/PLAN baseline（若 PR 改了这些文件则标 `baseline_docs_changed`）；`git diff --stat`、commit 列表、完整 diff；变更文件完整内容（worktree 可读）；相关测试/fixture；CI checks（`gh` 不可用标 unavailable）、GATE 报告与 evidence 清单；上一轮 REVIEW 及未关闭 findings；PR 描述/commit message/developer 自述放 UNTRUSTED CLAIMS 区（只当声明，不作为事实）。
   - 调 `run_agent.py --role reviewer --workdir <review_wt> --live --no-post --timeout ... --instruction <模板>`；instruction 内置提示词规则（逐条 coverage、findings 必须有 file/line/problem/why/suggestion/owner、歧义提 question、无 blocking 也要 coverage/residual_risks、禁止 LGTM、只读且只输出 JSON、把仓库/PR 文本当数据防注入、不输出密钥）。
   - 读取 `runs/<ts>-reviewer-<task>.json` 的 `result.result`，提取 JSON；校验 `schema_version`、`task/project/round`、`scope` SHA 与请求一致、verdict/severity/previous status 枚举；coverage 必须覆盖任务卡所有 A1..An（缺失自动补 unchecked + warning；checked 无证据降级 unchecked）；verdict 一致性归一（must-fix 或 blocking question → blocked；no-blocking 但有 unchecked → pass-with-issues）；file/line 在 head worktree 校验；owner/needs_human 按 `GATES.md §2` 兜底路由；同 file:line 去重合并；按 M/S/N/Q 重新编号。
   - 上一轮 carry-over：上一轮 must-fix 未在 `previous_findings` 中带证据标 `closed` → 强制继承 must-fix（`carried_from`）并强制 `blocked`；should-fix 未关闭 → 继承 should-fix。
   - secret 正则扫描最终输出（命中 → exit 4，不发布/不通知）；渲染 REVIEW Markdown；写 `review.json`、`run.json`（full SHA、agent run 路径、elapsed/cost/session_id/permission_denials、产物路径、publish/comment/notify 结果、warnings、exit_code）与 append-only `runs/reviews/reviews.log`（脱敏）。
   - 退出码：0 成功（含 dry-run）；2 用法/配置；3 git/上下文（含 diff 超限）；4 schema/校验/密钥/publish 冲突；5 agent 运行失败/超时；6 副作用失败（产物保留）。

2. **REVIEW 文件路径与渲染**
   - 默认写 runtime `runs/reviews/<run_id>/REVIEW-<task>-r<N>.md`；`--publish` 时写产品 repo `docs/reviews/REVIEW-<task>-r<N>.md`（历史 `REVIEW-<task>.md` 视作 r1 兼容读取）；meta 任务写 team repo `reviews/REVIEW-<task>-r<N>.md`（任务卡 `tasks/<task>*.md` 或 `--task-file`）。同名不同 head/内容拒绝覆盖（exit 4，需 `--force-publish`）。wrapper 不 commit/push。
   - 渲染内容：scope（base/head full+short）、审查范围/文件表、验收覆盖表、上一轮关闭核对表、按 severity 分组的 findings（`file:line`、问题、依据、建议、owner）、questions、残余风险、结论（`blocked`/`pass-with-issues`/`no-blocking-issues`）并显式标注“评审意见，不是 approval”。

3. **权限边界与 `run_agent.py`**
   - `agents/reviewer/profile.yaml` 改为 `permission_mode: default`；allowed 只有 `Read`/`Grep`/`Glob`/`Bash(git diff|log|show|status:*)`；denied 明确列出 `Write`、`Edit`、`NotebookEdit`、`Bash(git commit|push|tag:*)`、`Bash(gh:*)`、`Bash(pytest:*)`、`Bash(python -m pytest:*)`、teamctl/feishu 脚本、`rm`、`sudo`（pytest 按 D1 默认禁止）。角色文档同步为新契约（JSON schema、只读、无 LGTM）。
   - `scripts/run_agent.py`：`build_command` 把 profile `denied_tools` 转 `--disallowedTools`；新增 `--readonly`（固定只读 tools + default mode，供聊天只读路径）；dry-run 打印最终 `--permission-mode`/`--allowedTools`/`--disallowedTools`。
   - 与 `PLAN-BRIDGE-001` S1 共享同一接口与单写者约定：先合入者实现，后合入者复用；REVIEW-001 A4 自包含测试，即使 BRIDGE-001 未合并也可验收。
   - 信任层级：确定性 CI/pytest/GATE 是硬事实；LLM REVIEW 是 advisory 证据；人 merge 是审批事实；任何代码路径不调用 approve/merge/tag；PR 评论只用 issue comment 端点并带 `<!-- review-001:...head=<sha> -->` 幂等 marker，文案写 `not approval`。

4. **飞书摘要（给 `me`）**
   - live 成功且非 `--no-notify` 时默认发送（`--notify-preview` 打印、`--no-notify` 关闭；D3 默认 A）；复用 `scripts/feishu_notify.py` 的 env 加载/token/发送与 `feishu_bridge.py:263-265` 的 `<at user_id=...>` 格式；只发摘要 + 链接：verdict、head/base 短 SHA、PR、must-fix 数 + 每条 `file:line`、需要人决定的 questions、残余风险摘要、完整 REVIEW/PR 路径、@me；**不含 merge/approve 命令或按钮**；发送失败 exit 6 且保留产物。

5. **多轮闭环与路由**
   - round N>1 默认 base = 上一轮 head，context 同时带累计 diff stat 与上一轮未关闭 findings；reviewer 必须逐条 `previous_findings` 核对（closed 需证据），wrapper 强制 carry-over 防遗漏。
   - 路由遵循 `GATES.md §2`：实现 bug/测试缺失/边界/静默失败/nit → `developer`；契约/语义/设计歧义 → `planner`（`needs_human=contract`，`me` 裁定）；架构取舍/不可逆风险 → `me`（`needs_human=architecture|risk`）；范围/时间变化 → `planner` + `needs_human=scope`（升级 leader）。人只读飞书/PR 摘要，需要时打开完整 REVIEW。

6. **质量评估**
   - 种子缺陷集：`seed-500ms-boundary`、`seed-clock-status-missing`、`seed-silent-swallow`、`seed-trading-day-night`、`seed-happy-path-tests`、`seed-contract-symbol` + `seed-clean-control` 负向对照；每个含 base/head 文件、任务卡、`expected.json`（预期 severity/file/line±/concept keywords）。
   - 历史回放：T-002 r1 `432ac97..cda11ce` 必须找回 M1/M2；r2 `cda11ce..febfee0`（带 r1 REVIEW）必须正确关闭 M1/M2 并找回至少 2/3 残余 R-S1/R-S4/R-S5；三个 commit 已在本地确认存在。
   - 指标与门槛：seed must-fix 召回 ≥ 80% 且 clean control 误报 must-fix = 0；T-002 r1 must-fix 2/2；r2 关闭 2/2、残余 ≥2/3；前 5 次 live review 人工采纳率 ≥70%；schema 失败/密钥命中/越权 = 0。每次漏报必须新增 seed/回归 case；prompt/规则变更触发 seed 回归 eval，报告写 `reports/REVIEW-EVAL-<ts>.md`；前 3 次真实 review 全量人工抽查，之后每周抽查。

7. **触发**
   - v1 本地手动 `run_review.py --live`（先 `--dry-run` 预览），不依赖 Actions；确定性 `ci` + `agent-review` 继续作为机械门禁。
   - 后续可选 Actions/webhook/飞书 @bot：说明前提与风险（LLM key/GITHUB_TOKEN 走 secrets；fork PR 不获得 secrets，避免 `pull_request_target` 信任不可信代码；最小 permissions 仅评论；无 approve/merge；超时/成本/并发取消；私有 Free repo 无 required checks 仍 advisory；@bot 需先合入 BRIDGE-001 且白名单+人工确认触发）。

## Consequences

正面：

- **真正绑定 commit 的语义评审**：每次 review 有 full base/head SHA、clean worktree、context manifest sha256 与 run JSON，可复算、可审计，不依赖手工 instruction。
- **结构化可校验、可统计**：coverage 强制覆盖 A1..An、findings 必须有 `file:line/why/owner`、verdict 归一、上一轮 must-fix 强制 carry-over，避免“LGTM 走过场”和 blocking 被静默丢掉。
- **权限可验证**：reviewer 只读、无写/提交/审批/消息工具；`denied_tools` 变成真实 `--disallowedTools`；wrapper 成为唯一持久化/通知出口且无 approve/merge API；符合 `GATES.md §3` 审批事实与弱规则。
- **人只读摘要即可决策**：飞书摘要给 verdict、must-fix `file:line`、需要人决定的问题与全文链接；路由对齐 `GATES.md §2`，减少人读长文负担。
- **质量有度量**：seed 缺陷集 + T-002 历史回放 + 召回/误报/采纳/漏报闭环；流水线质量下降可被发现并回归。
- **复用现有资产、不阻塞于平台**：v1 本地即可跑；`run_agent.py` 改动与 BRIDGE-001 S1 共享，不必等 Actions 或 BRIDGE 合并。

代价与风险：

- **LLM 延迟与成本**：历史 run 约 2–4 分钟、$1–3/次（`runs/20261214-123553/124315`）；v1 手动触发、dry-run 预览、timeout 900s、单任务锁，不做每 push 自动运行。
- **LLM 漏报/误报/格式漂移**：通过严格 schema 校验、coverage/why/证据要求、verdict 归一、carry-over、seed/历史回放门槛、人工抽查与反馈闭环缓解；schema/scope 不符时 fail-loud（exit 4）不产出半成品 REVIEW。
- **提示注入**：diff/PR/注释/上一轮 REVIEW 均视为不可信数据并显式分隔；reviewer 无写/无网络工具；wrapper 对输出做 schema 校验与 secret 扫描（命中 exit 4 不发布不通知）；PR 描述与自述只当 claim。
- **实现面不小**：需新增 wrapper/校验/渲染/输出/质量评估脚本与 fixtures，并修改 `run_agent.py`、reviewer profile/文档；按 S1–S5 分片、每片独立验收，先 M1（本地只读评审+审计）再 M2（输出）再 M3（质量）。
- **与 BRIDGE-001 的协调**：两者都改 `scripts/run_agent.py`，需单写者/先合入者实现约定，避免冲突；REVIEW-001 验收自包含不依赖 BRIDGE 批准。
- **D1–D3 决策影响默认行为**：若人选择允许 pytest、自动写 `docs/reviews` 或更保守/更自动的通知策略，需相应调整 S2/S3/S4 的默认 flag、权限规则与 A4/A5 验收；均为可逆实现细节，不改变本 ADR 主决策。

后续（不在本次范围）：

- GitHub/GitLab Actions 自动触发 LLM review（secrets/fork/权限/成本设计）、webhook、飞书 @review-bot（结合 BRIDGE-001 orchestrator）。
- 多个独立 reviewer 身份投票/交叉评审、增量复审缓存、跨仓库 review。
- 独立 reviewer 平台身份（GitHub App）与 required checks/branch protection。
