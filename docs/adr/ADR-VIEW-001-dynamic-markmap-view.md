# ADR-VIEW-001 动态派生 Markmap 项目状态视图（不维护固定 map 文档）

Status: proposed（待 PLAN-VIEW-001 批准）
Date: 2026-12-15
Owner: planner
Deciders: leader（范围/计划）、me（技术取舍）
Links: `docs/plans/PLAN-VIEW-001.md`、`README.md`（§项目状态视图：动态 Markmap）、`docs/plans/PLAN-BRIDGE-001.md`、`docs/adr/ADR-BRIDGE-001-thin-transport-orchestrator.md`、`scripts/collect_report_facts.py`、`scripts/query_project_status.py`、`scripts/run_report.py`、`scripts/feishu_bridge.py`、`scripts/feishu_file.py`、`projects.yaml`、`../qt-snapshot-recorder/docs/INDEX.md`、`../qt-snapshot-recorder/docs/tasks/T-001-au-recorder.md`、`../qt-snapshot-recorder/docs/tasks/T-002-workflow-demo.md`、`../qt-snapshot-recorder/docs/plans/PLAN-001.md`、baseline: team `main@ddb4980` / product `develop@5f083ba`

## Context

1. **人的带宽与信息形态错配**：表格/长文适合 agent 消费，不适合人“一眼理解”。人最常做的动作是随时了解项目现状：
   - 当前有哪些任务？
   - 各自处于生命周期哪一步（`planning / ready / doing / review / gate / done / blocked`）？
   - 每个任务在整个项目中处于什么位置（项目定位 → 目标/里程碑 → 任务 → slice/模块 → 验收/证据/PR/Release）？
   这些也是给 leader 汇报、每天发日报需要的能力。默认回答应是可逐层展开的思维导图（Markmap 风格）与 ≤10 行纯文本：每层 ≤10 行、每行短语、带生命周期/状态图标与来源链接，点击/展开再下钻 docs/PR/源码/测试/证据；而不是大表格/长文。
2. **已有事实来源足够接近完整，但缺少“视图层”**：
   - 平台/本地事实：`scripts/collect_report_facts.py --period status --no-context` 已能采集 GitHub PR/merge/review/checks/release/commits + team PR + local git + docs tasks/reports；`scripts/collect_report_facts.py:131-156` 的 PR 摘要缺 changed files/正文摘录，releases 缺精确 commit_sha，任务解析缺验收/slice/依赖等文档结构（详见 PLAN-VIEW-001 §2.2、§4.4）。
   - 现有状态查询：`scripts/query_project_status.py:135-217` 触发 `run_agent.py --role reporter` 返回纯文本简报；`scripts/run_report.py` 生成日报/周报/月报；`scripts/feishu_bridge.py:207-219` 仍是关键词路由（`route_intent`），@bot 只到 reporter 纯文本。没有结构化节点 ID/层级/生命周期/冲突标记，也无法输出可展开 Markmap/离线 HTML/供 agent 消费的 JSON。
   - `PLAN-BRIDGE-001`（team PR #7，merge `4a255ef`）与 `ADR-BRIDGE-001` 已批准薄 transport + 只读 orchestrator + `orchestrator_tools.py` 的方向，但 S1/S2 尚未实现。
3. **固定 map 文档会立即漂移（本仓库已有反例）**：工作区存在未跟踪手工快照 `docs/maps/agent-team-os-map.md` / `.html`（`git status` 显示 `?? docs/maps/`；`git ls-files docs/maps` 为空），头部标 `main@3d2ca2f`，而当前 team HEAD 已是 `ddb4980`（PR #9 已合并），快照已经落后。若把固定 map 提交为文档，会与“代码 + 测试 + 平台记录是事实、文档是参考、视图不反向成为事实源”的团队原则冲突。
4. **事实与参考层级（团队既有原则）**：
   - 硬事实：代码、单测、GATE/REVIEW/evidence、GitHub PR/merge/checks/release/commit；
   - 接近权威的参考：产品/团队 docs（任务卡、PLAN、SPEC、INDEX、RISKS、KNOWLEDGE、ADR）；
   - 飞书聊天、agent 自述、旧报告/旧缓存不是审批事实；平台不可用必须 fail-closed。
5. **人机输出契约与安全边界要求**：默认每层 ≤10 行、每行短语、图标、来源链接；视图是派生视图；运行产物 runtime-only（`runs/views/`，gitignored）；不提交固定 map 文档；无 LLM 也必须可用；不修改源事实/任务卡/BOARD；无密钥输出；审批/修改流程不变。

## Options

### 主决策：视图如何存在与生成

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| O1 固定维护 map 文档 | 人工维护 `docs/maps/*.md|html` 并提交 repo，每次状态变化手工更新 | 初次容易看；不依赖脚本 | 必然漂移（现有未跟踪 `docs/maps/` 已落后于 HEAD）；反向成为第二事实源；违反“视图不反向成为事实源”；手工维护成本高；难测试 |
| O2 每次由 LLM 自由生成摘要/Markdown | 直接让模型中转状态文档/PR 事实，自由输出 Markmap/文本 | 灵活、表达自然 | 非确定性、不可复现/难测试；可能编造状态/链接/冲突；成本与延迟高；不能作为稳定 agent 接口；无法保证“每层 ≤10 行/平台优先” |
| O3 确定性派生 view model + 多渲染器（**选定**） | `scripts/project_view.py` + `view_model.py` + `view_render.py`：只读采集 facts（复用 collector）与 docs 解析 → 确定性 view model JSON（节点 ID/生命周期/位置/来源/冲突/缺失）→ Markmap 离线 HTML + Markdown + 10 行文本 + delta；产物写 `runs/views/`；可选 LLM 仅短语润色（默认关闭） | 可复现、可测试、可审计；同一模型服务人与 agent；事实/参考/冲突边界显式；不新增固定 map 文档；无 LLM 可用；能严格执行每层 ≤10 行与来源校验 | 需要维护文档解析器与生命周期规则；依赖平台 API；Markmap HTML 需要本机 node/markmap-cli；新增少量脚本与测试成本 |

### 子决策

| 子问题 | 备选 | 选择 |
|---|---|---|
| 视图模型输出与格式 | 各自独立生成文本/Markdown/HTML / 统一 view model + 渲染器 | 统一确定性 `view.json`（schema v1）；Markmap/HTML/text/delta 由其渲染；agent 直接消费 JSON |
| 任务/层级来源 | 新增人工维护 MAP.yaml / 自动从 docs/INDEX/任务卡/PLAN/ADR + PR/release 派生 | 自动派生；`projects.yaml` 仅配置路径/glob/项目类型（可选项，D1 默认 A），不新增固定文档 |
| 生命周期与冲突 | 只信任务卡 Status / 只信平台 / 文档+平台叠加并显式冲突 | 文档+平台叠加：平台事实优先；冲突写 `conflicts` 并渲染 `⚠️（以平台为准）`；缺失 `❓`；平台不可用 fail-closed（不读旧缓存） |
| Markmap 渲染 | 远程 CDN 在线 HTML / 本地 `markmap-cli` 生成离线 HTML / 自研静态 HTML | `markmap-cli` 生成离线自包含 HTML（校验无外链 script/link）；缺失/失败 fail loud（exit 4）并保留 JSON/MD、可回退 10 行文本；core 不依赖 Node |
| 可选 LLM 润色 | 默认关闭 / 默认开启 / 完全不做 | 默认关闭；仅显式 `--polish`；严格 JSON/ID/长度/引用 token 校验；仅改 title 并标 `llm` + `original_title`/`source_refs`；失败拒绝不部分应用；状态/链接/冲突不可由 LLM 写 |
| 产物存放 | 提交 repo 固定文档 / runtime-only `runs/views/` + 飞书发送文件/链接 | runtime-only，不提交 repo（D3 默认 A）；`runs/` 已 gitignored；日报仅引用 ≤10 行确定性摘要/delta |
| 飞书 @bot 入口 | 在旧关键词路由继续加词 / 走 PLAN-BRIDGE-001 orchestrator+view tool / bridge 增加确定性 `/view` 快路径 | 走 orchestrator/tools（与 `PLAN-BRIDGE-001` 一致，D2 默认 A）；不在 `route_intent()` 堆语义；可选附件白名单发送 HTML；依赖 BRIDGE-001 S1/S2（CLI/日报独立） |
| 多项目配置 | 业务项目硬编码 / 通用脚本 + `projects.yaml` | 通用脚本 + `projects.yaml`：新增 `kind: product|meta` 与可选 `view` 路径配置；新增 meta 项目 `agent-team-os` 条目；保持旧字段向后兼容 |

## Decision

采用 **O3：确定性派生 view model + Markmap/文本/JSON 渲染，runtime-only 产物，不维护固定 map 文档**。

1. **动态派生，不维护固定 map 文档**
   - 不新增/提交固定 map 文档；运行产物只写 `runs/views/<project>-<YYYYMMDD-HHMMSS>.view.json|.md|.html`（`.facts.json` 可选），在 gitignored 的 `runs/` 下；不修改既有未跟踪 `docs/maps/`。
   - 视图带 `as_of`/`HEAD`，是快照而非事实源；事实始终来自代码/单测/GATE/REVIEW/evidence + GitHub PR/merge/checks/release/commit；docs 为接近权威参考。
2. **view model 契约（schema v1）**
   - 节点字段：稳定 `id`（复用现有 `T/S/D/ADR/R/K/G` 等 ID + 派生 ID 规则）、`title`（≤40 字符短语）、`kind`（project/goal/milestone/task/slice/module/acceptance/evidence/review/gate/decision/risk/knowledge/pr/release/commit/group/unknown）、`lifecycle/status`、`parent_id/children/order`、`position`/`depends_on`、`sources`（docs 路径+锚点、GitHub URL、commit SHA、test/evidence）、`provenance`（`fact|doc|derived|llm`）、`conflicts`、`missing`、`blockers`、`as_of`、`head`；可选 LLM 润色保留 `original_title`/`source_refs`。
   - 层级/位置从现有结构派生：product 任务来自 `docs/tasks/T-*.md` + `docs/INDEX.md` + `docs/plans/PLAN-*`（slice/依赖/验收/里程碑）；meta 任务来自 `docs/plans/PLAN-*.md` + `docs/adr/ADR-*.md`；项目定位来自 README/CHARTER/INDEX/goal_files；GATE/REVIEW/evidence/risks 按文件名/ID 映射。`projects.yaml` 扩展 `kind` 与可选 `view` 路径/glob 配置，不提供人工内容映射（D1）。
   - 每层默认 ≤10 行（`max_fanout=10`），超出渲染溢出节点；Markmap/HTML 默认 depth=2；文本默认总行 ≤10；`--node`/`--fanout`/`--depth` 支持下钻。
3. **生命周期与冲突规则**
   - 平台事实映射：PR 通过 title/body/branch 引用任务/计划 ID 与 changed files 路径映射，区分 `code` PR 与 `doc_only` PR；release 通过 `commit_sha`/引用映射到任务；GATE/REVIEW 解析 verdict。
   - 规则优先级：release 映射 + merged PR → `done`；merged code PR → `done`；open PR + gate pass + review OK → `gate`；REVIEW blocked/checks fail → `doing`；其他 open PR → `review`；无平台 PR → 用任务卡 Status（`doc`）；无解析 → `unknown`。
   - meta PLAN：合并 PLAN/ADR 的 merged PR 作为 G1 批准事实；无实现 slice 证据 → `ready`（approved design）；文档仍 `proposed/TBD` 则标冲突 `⚠️`（以平台为准）。文档声称 approved 但平台无 merged PR 不以文档当审批事实。
   - 冲突：doc 与平台阶段不一致时保留双方值、`resolution="platform"`、渲染 `⚠️`；缺 GATE/平台证据等标 `missing`（`❓`）不编造；平台不可用退出码 3 且不生成视图/不读旧缓存。
4. **生成管线与脚本接口**
   - 新增 `scripts/project_view.py`（CLI）、`scripts/view_model.py`（解析/推导/校验）、`scripts/view_render.py`（Markmap/HTML/text/delta/润色校验）；复用 `collect_report_facts.py --period status --no-context --no-feishu` 平台 facts，仅做最小扩展（PR `files`/`body_excerpt`、release `commit_sha`/`target_commitish`、meta 不重复抓 team PR）；文档结构解析在 view_model 中只读本地 docs。
   - CLI：`--project <name|all>`、`--format text|markmap|html|json`（可组合，默认 text）、`--depth`、`--node`、`--fanout`、`--since`、`--out`（默认 `runs/views/`）、`--keep`、`--open`、`--no-write`、`--facts`（复用/回放）、`--projects-file`、`--polish`（默认关）、`--strict-links`、`--markmap-bin`；退出码 0/2/3/4/5 区分成功/输入错误/平台不可用/渲染或润色失败/严格链接失败。
   - Markmap：探测本地 `markmap`/npx 本地包生成自包含离线 HTML，生成后校验无外链 script/link；失败 fail loud（exit 4）、保留 `.view.json/.md`，调用方可回退 10 行文本；不隐式联网下载。
   - 10 行文本/delta：给飞书/终端/日报用，含 `as_of`/`HEAD`、图标+ID+短语+状态+下钻提示；`--since` 对比上一份 view 输出变化。
   - 可选 LLM 润色默认关闭；严格引用校验（ID 集合一致、≤40 字符、不引入未出现数字/ID/SHA/状态词、不改状态/来源/链接），失败拒绝且不部分应用。
5. **入口与集成**
   - CLI：人随时可跑 `python scripts/project_view.py --project qt-snapshot-recorder --format text,html --open`。
   - 飞书 @bot：遵循 `PLAN-BRIDGE-001`，在 `orchestrator_tools.py` 增加受约束 `view` 子命令（固定输出 `runs/views/`、参数校验、结构化 JSON 结果），由 orchestrator 按问题调用并回复 ≤10 行文本；可选附件白名单发送离线 HTML（`feishu_file.py`）；**不往旧关键词路由堆语义**；失败按 BRIDGE fail-closed/文本回退。依赖 BRIDGE-001 S1/S2（D2 默认 A；若选 B 则 bridge 仅加确定性 `/view`）。
   - 日报/周报/月报与 leader 汇报：`run_report.py` 以 `--facts` 复用同一次 collector facts 生成 view text/delta + HTML runtime 文件；报告包含确定性 `## 项目视图（10 行摘要）`；`--send-feishu` 发送 ≤10 行文本 + HTML 文件（失败不阻塞文本、无 merge 命令）；报告提交保持既有流程，完整视图不提交 repo（D3 默认 A）；人可主动 CLI/@bot 触发，不依赖 systemd timer。
6. **权限、安全与事实边界**
   - 只读事实采集，不修改任何源文件/任务卡/BOARD/源码/`docs/`；只写 runtime `runs/views/`；不 commit/push/tag/approve/merge；不给 reporter/LLM 写 repo 权限；审批/修改流程不变。
   - 输出字段白名单，不输出 `.env`/token/secret；离线 HTML 无外链资源；secret scan 测试。
   - 平台不可用 fail-closed；本地链接/锚点缺失标 `❓` 不伪造；外部 URL 不做网络 HEAD 校验；LLM 仅可选短语润色且必须引用来源。
7. **需要人决定的默认值**：`VIEW-001/D1`（自动派生+仅路径配置）、`D2`（orchestrator/tools 入口）、`D3`（runtime-only 产物）作为默认建议写入 `PLAN-VIEW-001 §11`；G1 批准后在 `DECISIONS.md`/PLAN 回填。

## Consequences

**正面**

- 视图始终从事实与既有 docs 动态派生，不会像固定 map 文档那样立即漂移（现有未跟踪 `docs/maps/` 已落后于 HEAD 即为反例）；仓库不新增需要手工维护的文档。
- 同一 view model 可对 agent 输出确定性 JSON（便于工具/报告/审计）、对人输出 Markmap HTML 与 10 行文本（每层 ≤10 行、短语、图标、来源链接），符合人的带宽与“展开才看详情”的交互。
- 生命周期与冲突规则显式、可测试：T-002 任务卡 ready vs 已发布 v0.1.0、PLAN-BRIDGE-001 文档 proposed vs PR #7 merged 都能准确标 `⚠️`（平台优先），缺数据标 `❓`；平台不可用 fail-closed。
- 复用既有 collector/报告/飞书文件发送/链接工具，新增代码量可控（`project_view.py` + `view_model.py` + `view_render.py`）；无 LLM 与无 Node 均可输出 JSON/文本/Markdown。
- 与 `PLAN-BRIDGE-001` 的 orchestrator/tools 对齐，不把语义逻辑堆回 `route_intent()`；日报/leader 汇报复用同一模型与 facts，避免重复采集。

**代价与风险**

- 文档解析器与生命周期规则需维护，文档结构变化可能导致解析漏项/错层级（缓解：宽容解析 + fixture 快照 + `❓` 显式缺失 + schema 校验 + 单测；见 PLAN-VIEW-001 §10 RV-01/RV-02）。
- collector 扩展增加少量 GitHub API 调用（每 PR files、每 release commit 解析），受速率/可用性影响（缓解：上限/复用 `--facts`/fail-closed 退出码 3，RV-03）。
- 离线 HTML 依赖本机 Node/`markmap-cli`（当前未安装，S2 需实测并固定版本/离线参数）；渲染失败需 fail loud 并回退文本（RV-04）。
- 飞书文件消息只能下载/本地打开，不能内嵌交互预览；因此 10 行文本必须自洽，HTML 作为增强附件（RV-06）。
- 默认每层 ≤10 行意味着大列表会截断为溢出节点，需要 `--node`/`--fanout` 下钻（RV-07）。
- 飞书 @bot 入口依赖 `PLAN-BRIDGE-001` S1/S2 实现（CLI 与日报集成不受阻）；若选 D2-B 需要后续迁移（RV-12）。
- 现有未跟踪 `docs/maps/` 仍需人决定清理/忽略；本计划不修改它，但验收会检查无固定 map 文档入库（RV-11）。
- 视图是 `as_of` 快照而非实时推送，可能被误当作实时状态（缓解：所有输出显示 `as_of`/`HEAD` 与按需生成说明，RV-14）。

**后续（不在本次范围）**

- 交互式 Web/实时刷新/常驻服务；多项目合并对比视图；视图历史趋势分析。
- 更丰富的层级推导（模块依赖图、issue 关联、跨 PR 依赖、自动里程碑映射）。
- 可选 LLM 润色默认开启的质量评估与人工抽检机制；LLM 润色真实调用若启用需另加评估。
- 飞书交互按钮/多轮会话；orchestrator `delegate` 扩展（随 `PLAN-BRIDGE-001` 后续）；若 D2-B 则 `/view` 迁移统一。
