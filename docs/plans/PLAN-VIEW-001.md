# PLAN-VIEW-001 动态派生项目状态视图（Markmap + 10 行文本 + JSON）

Status: proposed（待人批准）
Approved-in: TBD
Date: 2026-12-15
Owner: planner
Reviewer: reviewer
Gate: gatekeeper
Deciders: leader（范围/计划）、me（技术取舍/合入）
Branch: `docs/project-view-plan`
Links: `docs/adr/ADR-VIEW-001-dynamic-markmap-view.md`、`README.md`（§项目状态视图：动态 Markmap）、`docs/plans/PLAN-BRIDGE-001.md`、`docs/adr/ADR-BRIDGE-001-thin-transport-orchestrator.md`、`scripts/collect_report_facts.py`、`scripts/query_project_status.py`、`scripts/run_report.py`、`scripts/feishu_bridge.py`、`scripts/feishu_file.py`、`scripts/feishu_notify.py`、`scripts/lookup_id.py`、`scripts/linkify_ids.py`、`projects.yaml`、`bridge/README.md`、`../qt-snapshot-recorder/docs/INDEX.md`、`../qt-snapshot-recorder/docs/tasks/T-001-au-recorder.md`、`../qt-snapshot-recorder/docs/tasks/T-002-workflow-demo.md`、`../qt-snapshot-recorder/docs/plans/PLAN-001.md`、`../qt-snapshot-recorder/docs/RISKS.md`、`../qt-snapshot-recorder/docs/reports/GATE-T-002.md`、`../qt-snapshot-recorder/docs/reviews/REVIEW-T-002-r2.md`、baseline: team `main@ddb4980` / product `develop@5f083ba`

## 1. 目标与非目标

### 1.1 目标

1. **给人看的项目现状入口**：任一时刻用一条命令（或后续飞书 @bot）得到项目状态视图，回答三个问题：
   - **有哪些任务**（product 项目来自任务卡/INDEX/PLAN；meta 项目来自 `docs/plans/PLAN-*` 与 PR）；
   - **各自生命周期在哪一步**：`planning → ready → doing → review → gate → done`，异常 `blocked`；
   - **任务在整个项目中的位置**：项目定位/目标 → 里程碑 → 任务 → slice/模块 → 验收/证据/PR/Release。
2. **人机输出契约**：对人默认输出**自顶向下、可逐层展开的思维导图（Markmap）**与 **≤10 行纯文本摘要**；每层默认 ≤10 行、每行短语、带稳定 ID 与生命周期/状态图标、可点击来源链接；细节通过展开或 `--node` 下钻，不把长表格/长文当默认回答。对 agent 输出同一份 view model 的确定性 JSON。
3. **动态派生视图，不是固定文档**：视图从既有事实与文档派生，**不新增、不维护、不提交 repo 固定 map 文档**；运行产物只写 `runs/views/`（`.gitignore` 已忽略 `runs/`）；视图不反向成为事实源。
4. **通用且可配置**：新增通用脚本 `scripts/project_view.py`（及辅助模块） + `projects.yaml` 配置；同一套实现同时服务业务项目 `qt-snapshot-recorder` 与 meta 项目 `agent-team-os`，不硬编码单一业务项目。
5. **入口集成**：CLI 随时可跑；飞书 @bot 走 `PLAN-BRIDGE-001` 的 orchestrator/tools（不在旧关键词路由里继续堆语义逻辑）；日报/周报/月报与 leader 汇报复用同一 view model 生成 10 行摘要/delta + 完整 Markmap HTML 文件/路径。
6. **事实边界与可验证**：以代码/单测/GATE/REVIEW/evidence、GitHub PR/merge/checks/release/commit 为事实；docs（任务卡/PLAN/SPEC/INDEX/RISKS/KNOWLEDGE）为接近权威的参考；文档与平台冲突显式标 `⚠️`（以平台为准），缺数据标 `❓` 不编造；平台不可用时 fail-closed。

### 1.2 非目标（本次不做）

- 不做交易/业务功能，不修改产品 repo `../qt-snapshot-recorder` 的代码、测试、workflow 或 `docs/`。
- 不新增/修改任务卡、`BOARD.md`、`GATES.md`、审批流程或本地审批账本；视图只读事实。
- 不新增必须人工维护的固定 map 文档/内容型 YAML；不把 Markmap/HTML/JSON 产物提交进 repo。
- 不替换 `collect_report_facts.py`、`query_project_status.py`、`run_report.py`；只复用与最小扩展。
- 不把视图默认接入旧关键词 `route_intent()`；飞书入口跟随 `PLAN-BRIDGE-001` orchestrator/tools（见 D2）。
- 不做实时推送/常驻 Web 服务/交互式编辑器/多轮会话/流式卡片；v1 是按需生成的快照。
- 不让 LLM 决定任务状态、生命周期、冲突裁定或链接；LLM 仅可选的节点短语润色且默认关闭。
- 不做多项目合并对比视图、跨仓库 issue/PR 全量同步；v1 每个项目独立视图（`--project all` 依次生成）。

### 1.3 原则与人机输出契约

**原则**

1. 代码 + 测试 + 平台 PR/merge/release/checks + GATE/REVIEW/evidence 是事实；docs 是参考；视图是派生快照（带 `as_of`/`HEAD`）。
2. 失败要响：缺数据标 `❓`，冲突标 `⚠️`，平台不可用 fail-closed（非 0 退出，不生成伪视图），渲染失败 fail loud。
3. 确定性核心：无 LLM 时完整可用；同一输入（facts + docs）生成相同 view model。
4. 只读采集 + runtime-only 产物：不修改源事实；不输出密钥/凭证；审批/修改流程不变。

**人机输出契约（默认）**

| 维度 | 契约 |
|---|---|
| 每层行数 | 默认每层子节点 **≤10**（`max_fanout=10`）；超出用 `… +N 项` 溢出节点表示，可用 `--node`/`--fanout` 下钻 |
| 每行短语 | `title` ≤ **40 字符**（中文/字符数，超出截断加 `…`）；一行一个短语，不放段落/表格 |
| 行格式 | `<图标> <稳定 ID> · <短语> · <生命周期/状态>` + 来源链接/下钻提示（Markmap 行内链接；文本行末尾给命令/链接） |
| 图标 | `planning` ⏳ · `ready` 🧭 · `doing` 🔨 · `review` 👀 · `gate` 🚦 · `done` ✅ · `blocked` ⛔ · `unknown/缺数据` ❓ · `冲突(文档 vs 平台)` ⚠️ |
| 默认展开 | Markmap HTML 完整树可交互折叠，初始展开到 depth=2；CLI 默认 `--depth 2`；`--node <id>` 查看子树 |
| 下钻 | 点击/展开进入 docs（路径+锚点）、GitHub PR/release/commit、源码/测试、GATE/REVIEW/evidence |
| 默认回答 | 人看 10 行纯文本或 Markmap；不把长表格/长文作为默认回答；agent 读 `view.json` |
| 语言 | 中文；ID、路径、命令、日志保持英文 |

## 2. 现状与问题（以代码/测试/文档为事实）

### 2.1 现有可复用资产

| 能力 | 位置 | 现状/可复用点 |
|---|---|---|
| 状态事实采集 | `scripts/collect_report_facts.py`（`--period status --no-context`，`:85-99,423-520`） | 已能采集 GitHub PR/merge/review/checks/release/commits + team PR + local git + docs tasks/reports + goal_files；产物 `runs/.../*.facts.json`；平台异常 fail-closed |
| 飞书现状问答 | `scripts/query_project_status.py`（`:46-61,135-217`） | 先 collector 再 `run_agent.py --role reporter`，返回纯文本简报；`fallback_summary()`（`:110-132`）是确定性文本兜底 |
| 报告流水线 | `scripts/run_report.py`（`:95-107,109-132,174-187`） | collector → reporter 生成日报/周报/月报 → `linkify_ids.py` → 可选 `feishu_notify.py` + `feishu_file.py` 发飞书 |
| 飞书桥接 | `scripts/feishu_bridge.py`（关键词 `:65-74`，`route_intent` `:207-219`，状态链路 `:312-334`） | 当前 @bot 仅关键词路由到 reporter 纯文本；transport（WS/poll、白名单、去重、队列）可保留；语义层将由 `PLAN-BRIDGE-001` 替换为 orchestrator |
| 飞书文件发送 | `scripts/feishu_file.py`（`:44-100`） | 可上传并发送文件消息（HTML/报告文件），可复用 |
| 代号/链接工具 | `scripts/lookup_id.py`（`:67-69` github_url）、`scripts/linkify_ids.py`、`../qt-snapshot-recorder/docs/id_links.yaml` | 已有 ID→GitHub URL 约定（`blob/<branch>/<path>`）与锚点表 |
| 项目配置 | `projects.yaml`（`:1-15`） | 仅有 `qt-snapshot-recorder`（repo/local_dir/default_branch/release_branch/gates/ci_checks/goal_files）；`goal_files` 已存在 |
| 需求描述 | `README.md:42-94`（PR #9，merge `ddb4980`） | 已描述“动态 Markmap 项目状态视图”的目标、示例结构、生成管线与 S1–S4 切片 |
| 已有测试 | `tests/test_feishu_bridge.py` | 当前唯一测试文件（`README.md` 记录 11 passed）；team repo 尚无 `.github/workflows`（`PLAN-BRIDGE-001` S3 待实现） |
| 本机工具 | 实证检查 | `node v22.23.2` / `npx` 可用；`markmap-cli` **尚未安装/未验证**（`which markmap` 无输出）→ S2 必须先验证命令与离线模式 |

### 2.2 缺口（本计划要解决）

1. **没有结构化视图模型与渲染器**：`query_project_status.py` 让 reporter 输出自由文本；没有稳定节点 ID、层级、生命周期推导、冲突标记、可展开 Markmap/HTML、供 agent 消费的 JSON。
2. **collector 的 status facts 不足以做任务↔PR 映射**：
   - `pr_summary()`（`collect_report_facts.py:131-156`）没有 PR 改动文件路径（`files`）与 PR 正文摘录（`body_excerpt`），无法按文件/ID 把 PR 映射到任务/PLAN；
   - releases（`:175-190`）只有 tag/name/时间/URL，没有 `commit_sha`/`target_commitish`，无法把 release 精确映射到 PR merge commit；
   - `collect_tasks()`（`:249-273`）只有 path/title/status/owner/reviewer/gate/mtime，不含 Goal/Acceptance/Slices/依赖；`collect_reports()`（`:276-300`）只有 heading/mtime，不含 GATE/REVIEW verdict。
   - 说明：任务/验收/slice 等文档结构解析放在 view builder（只读本地 docs）；collector 只做最小平台字段扩展（见 §4.4）。
3. **`projects.yaml` 只有业务项目**：没有 meta 项目 `agent-team-os` 条目，也没有视图路径配置约定；现有脚本按 `local_dir` 解析，需要向后兼容扩展。
4. **@bot 入口未就绪**：当前 `feishu_bridge.py` 仍是关键词路由 + reporter；`PLAN-BRIDGE-001`（PR #7 merge `4a255ef`）与 `ADR-BRIDGE-001` 已给出 orchestrator/tools 设计，但 S1/S2 尚未实现。VIEW 必须在 orchestrator/tools 框架内接入（或按 D2 显式决定），不能在旧关键词路由继续堆语义。
5. **固定 map 文档会立即漂移（反例）**：工作区存在未跟踪的手工快照 `docs/maps/agent-team-os-map.md` 与 `.html`（`git status` 显示 `?? docs/maps/`；`git ls-files docs/maps` 为空）。其头部写 `main@3d2ca2f`，而当前 team HEAD 为 `ddb4980`（PR #9 已合并），快照已落后。它说明固定 map 文档难以同步，也说明未跟踪实验产物不应成为事实源。本计划不修改/不删除该目录，交由人决定清理。

### 2.3 当前样例事实（用于 §7 验收断言与 fixture，快照 2026-12-15）

| 事实 | 证据 |
|---|---|
| team repo HEAD `ddb4980`（PR #1–#9 已合并）；`PLAN-BRIDGE-001` 经 PR #7（merge `4a255ef`）、`PLAN-REVIEW-001` 经 PR #8（merge `3d2ca2f`）合入；两份文档头部仍是 `Status: proposed` / `Approved-in: TBD` | `git log --merges --oneline`；`docs/plans/PLAN-BRIDGE-001.md:3-4`、`docs/plans/PLAN-REVIEW-001.md:3-4` |
| product repo `develop` HEAD `5f083ba`（PR #1–#8 已合并）；`T-001` 任务卡 `Status: planning`；`T-002` 任务卡 `Status: ready` | `git log --merges --oneline`；`../qt-snapshot-recorder/docs/tasks/T-001-au-recorder.md:3`、`T-002-workflow-demo.md:3` |
| release `v0.1.0` 指向 commit `d1e0f1b`（`Merge PR #2: release v0.1.0`），而 T-002 任务卡仍写 `ready` → **文档 vs 平台冲突样本** | `git -C ../qt-snapshot-recorder rev-parse v0.1.0^{commit}` → `d1e0f1bbc6ac930c4f75d84c90e822a11f90a635` |
| GATE-T-002 = `pass`（对象 `febfee0`）；REVIEW-T-002 首轮 `blocked`，REVIEW-T-002-r2 复审 `pass-with-issues`（M1/M2 关闭） | `../qt-snapshot-recorder/docs/reports/GATE-T-002.md:7,13`；`docs/reviews/REVIEW-T-002-r2.md` |
| T-001 有 S1–S5、D1–D3、A1–A8；PLAN-001 表列依赖（S2←S1、S3←S1/S2、S4←S1–S3、S5←S1–S4）与里程碑 M1–M3；无 T-001 业务 PR | `../qt-snapshot-recorder/docs/INDEX.md:20-40`；`docs/plans/PLAN-001.md:20-32`；`docs/tasks/T-001-au-recorder.md:36-45` |
| 风险 R-001..R-008 在 `docs/RISKS.md`，K-001..K-006 在 `docs/KNOWLEDGE.md`/INDEX | `../qt-snapshot-recorder/docs/RISKS.md`；`docs/INDEX.md:82-120` |

> 以上是 2026-12-15 的样例快照；实现与验收必须实时从 facts/docs 计算，不得硬编码这些结论。

## 3. 视图模型（view model）

### 3.1 顶层结构

`view.json` 是确定性、可校验的结构化视图模型（`schema_version: "view.v1"`）：

```json
{
  "schema_version": "view.v1",
  "meta": {
    "as_of": "2026-12-15T17:00:00+08:00",
    "generated_at": "2026-12-15T17:00:01+08:00",
    "head": "develop@5f083ba",
    "team_head": "main@ddb4980",
    "facts_path": "runs/views/qt-snapshot-recorder-20261215-170000.facts.json",
    "facts_replay": false,
    "platform_status": "ok",
    "link_issues": [],
    "polish": {"enabled": false, "status": "disabled"}
  },
  "project": {
    "name": "qt-snapshot-recorder",
    "kind": "product",
    "repo": "ismaelliang/qt-snapshot-recorder",
    "default_branch": "develop",
    "release_branch": "main",
    "local_dir": "../qt-snapshot-recorder",
    "team_repo": "ismaelliang/agent-team-os",
    "as_of": "2026-12-15T17:00:00+08:00",
    "head": "develop@5f083ba"
  },
  "root_id": "project:qt-snapshot-recorder",
  "nodes": {
    "project:qt-snapshot-recorder": {
      "id": "project:qt-snapshot-recorder",
      "kind": "project",
      "title": "qt-snapshot-recorder · au 500ms 快照录制器",
      "lifecycle": null,
      "status": "active",
      "parent_id": null,
      "children": ["goal:qt-snapshot-recorder", "project:qt-snapshot-recorder/g:milestones", "project:qt-snapshot-recorder/g:tasks", "project:qt-snapshot-recorder/g:decisions", "project:qt-snapshot-recorder/g:risks", "project:qt-snapshot-recorder/g:platform"],
      "order": 0,
      "position": {"parent_id": null, "path": ["project:qt-snapshot-recorder"], "bucket": "root", "milestone_id": null},
      "depends_on": [],
      "sources": [],
      "provenance": "derived",
      "conflicts": [],
      "missing": [],
      "blockers": [],
      "as_of": "2026-12-15T17:00:00+08:00",
      "head": "develop@5f083ba"
    }
  }
}
```

- `nodes` 用映射（稳定 ID → 节点），保存**完整**父子关系；`children` 按确定性顺序排列。
- 渲染器默认按 `max_fanout=10` 截断每层可见行（超出插入溢出节点，见 §3.6）；JSON 本身不丢节点。
- 同一份 `view.json`：agent 直接读 JSON（也可 `--format json`）；人看 Markmap HTML/Markdown 或 10 行纯文本。

### 3.2 节点字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 稳定唯一 ID；复用现有 `T/S/D/ADR/R/K/G` 等 ID，派生规则见 §3.3 |
| `title` | string | 给人和渲染用的短语（≤40 字符；确定性截断；不含长句） |
| `kind` | enum | `project \| goal \| milestone \| task \| slice \| module \| acceptance \| evidence \| review \| gate \| decision \| risk \| knowledge \| pr \| release \| commit \| group \| unknown` |
| `lifecycle` | enum\|null | 仅 work item（task/slice/计划类任务）使用：`planning \| ready \| doing \| review \| gate \| done \| blocked \| unknown`；其他节点为 `null` |
| `status` | string | 短语状态标签（如 `merged`、`open`、`released:v0.1.0`、`pass`、`blocked`、`pass-with-issues`、`pending`、`pending_leader`、`approved_design`） |
| `parent_id` | string\|null | 父节点 ID（根为 `null`） |
| `children` | [string] | 子节点 ID 列表（完整、有序） |
| `order` | int | 同父节点内排序键（确定性） |
| `position` | object | `{parent_id, path:[ids], bucket, milestone_id, label}`；表示任务在项目中的位置（如 `主交付 → PLAN-001`、`流程演示模块`） |
| `depends_on` | [string] | 依赖节点 ID（slice 依赖/任务 Inputs 等，见 §3.4） |
| `sources` | [object] | 来源链接列表，见 §3.2.1；至少一个（除纯 group 节点） |
| `provenance` | enum | `fact`（平台/git/GATE/REVIEW/evidence 事实）｜`doc`（任务卡/PLAN/INDEX/SPEC 等参考）｜`derived`（由上述组合计算，如生命周期/分层）｜`llm`（仅 title 经可选润色，保留 `original_title` 与 `source_refs`） |
| `conflicts` | [object] | `{field, doc_value, platform_value, resolution, evidence}`；`resolution` 默认 `"platform"`；渲染为 `⚠️` |
| `missing` | [string] | 缺数据/无法验证项（如 `gate`、`platform_evidence`、`anchor`），渲染为 `❓`，**不编造** |
| `blockers` | [object] | 可选：`{id, text, source}`（如待决 D1–D3、打开 PR checks 失败）；不覆盖 lifecycle，除非任务卡显式 `blocked` |
| `as_of` | string | 快照时间（ISO8601 Asia/Shanghai；从 facts 继承） |
| `head` | string | 快照时项目 `branch@sha7` |
| `original_title` / `source_refs` | string / [string] | 仅 `provenance="llm"` 时存在；保留原文与引用来源，便于校验与回滚 |

#### 3.2.1 `sources` 元素

```json
{
  "type": "doc | github_pr | github_release | git_commit | test | evidence | url",
  "label": "任务卡",
  "path": "docs/tasks/T-001-au-recorder.md",
  "anchor": "",
  "url": "https://github.com/ismaelliang/qt-snapshot-recorder/blob/develop/docs/tasks/T-001-au-recorder.md",
  "exists": true,
  "repo": "ismaelliang/qt-snapshot-recorder",
  "sha": "d6c758a",
  "meta": {}
}
```

- 本地 docs/源码/测试/evidence：`path` 相对宿主 repo（product 或 team），`url` 按 `https://github.com/<repo>/blob/<default_branch>/<path>`（复用 `lookup_id.py:67-69` 约定）；`exists` 由本地路径校验。
- 平台对象：PR/Release 直接使用 facts 中的 `html_url`，`meta` 可带 `number/state/merged_by/merge_commit_sha/head_sha/tag_name/commit_sha`（短 SHA 7 位）。
- commit：`type=git_commit`，`sha` 7 位，`url` 为 GitHub commit URL。
- 路径不存在：`exists=false`，同时写入 `meta.link_issues` 与节点 `missing`（`❓`）；不伪造链接。外部 GitHub URL 默认只做格式/来源校验，不做网络 HEAD 检查（避免 CI 不稳定与限流）；`--strict-links` 可按需要升级退出码。

### 3.3 稳定 ID 规则

| 对象 | ID 规则 | 示例 |
|---|---|---|
| 项目根 | `project:<project-name>` | `project:qt-snapshot-recorder`、`project:agent-team-os` |
| 项目目标/定位 | `goal:<project-name>` | `goal:qt-snapshot-recorder` |
| 任务（product） | 复用任务卡 `T-<n>` | `T-001`、`T-002` |
| 任务/计划（meta） | 复用 PLAN 文件 stem | `PLAN-BRIDGE-001`、`PLAN-REVIEW-001`、`PLAN-VIEW-001` |
| Slice | `<task>/S<n>`（复用 INDEX/PLAN 的 slice 名） | `T-001/S1`、`PLAN-BRIDGE-001/S1` |
| 决策 | product：`<task>/D<n>`；meta：`<plan-short>/D<n>`（如 `BRIDGE-001/D1`、`VIEW-001/D1`） | `T-001/D1`、`VIEW-001/D1` |
| 验收 | `<task>/A<n>`（保留任务卡/计划原编号） | `T-001/A1`、`T-002/A6` |
| 里程碑 | `<task>/M<n>` | `T-001/M1` |
| 模块/文件 | `<task>/module/<slug>`（路径去 `/` 转 `-`） | `T-002/module/src-qt_snapshot_recorder-models.py` |
| 证据目录/条目 | `<task>/evidence`、`<task>/evidence/<文件 stem>` | `T-002/evidence/03-pytest` |
| Review/Gate | 复用文件 stem | `REVIEW-T-002`、`REVIEW-T-002-r2`、`GATE-T-002` |
| Plan/ADR/Risk/Knowledge | 复用文档中已存在的代号 | `PLAN-001`、`ADR-003`、`R-008`、`K-002` |
| PR | `PR:<owner/repo>#<number>` | `PR:ismaelliang/qt-snapshot-recorder#2` |
| Release | `REL:<owner/repo>@<tag>` | `REL:ismaelliang/qt-snapshot-recorder@v0.1.0` |
| Commit | `COMMIT:<owner/repo>@<sha7>` | `COMMIT:ismaelliang/qt-snapshot-recorder@febfee0` |
| 分组桶节点 | `<parent-id>/g:<bucket>` | `T-001/g:slices`、`project:qt-snapshot-recorder/g:tasks` |
| 溢出节点 | `<bucket-id>/g:more`（渲染层合成，或模型标记） | `project:qt-snapshot-recorder/g:tasks/g:more` |

规则：ID 在单次视图内唯一；同名冲突以 `kind` 前缀/宿主限定（如 PR 带 repo）；稳定 ID 不随排序/时间变化；新增节点类型先在此表登记。

### 3.4 层级与“项目位置”推导规则（不新增 MAP.yaml）

**读取顺序（只读，不新增人工映射文档）**

1. **项目定位/目标**：
   - product：`projects.yaml.goal_files`（现有 `docs/SPEC.md`、`docs/process/T-002/G0-requirements.md`）+ `docs/INDEX.md` 项目目标 bullets + `docs/plans/PLAN-001*.md` 目标段；取首句/短语截断。
   - meta：`README.md`（解决的问题/定位）、`CHARTER.md`（使命）、根 `INDEX.md`。
   - 只取已存在文件；缺失写 `missing`（`❓`），不编造。
2. **里程碑**：解析 PLAN 文档中的“里程碑建议”列表（如 `PLAN-001.md:28-32` 的 M1–M3；`<task>/M<n>`）；无则不出里程碑桶，不虚构。
3. **任务列表**：
   - product：`docs/tasks/T-*.md` 为主（文件名/标题/Status/Owner/Reviewer/Gate/Goal/Acceptance/Links）；`docs/INDEX.md`（T- 区块、`项目目标` 括号描述、Slices/Decisions 锚点）与 `docs/plans/PLAN-*.md` 补充位置/切片/依赖；`BOARD.md` 不作为事实（可能滞后，如当前无 T-002）。
   - meta：`docs/plans/PLAN-*.md` 每个文件派生一个 work item（`kind=task`, 任务类型 tag `plan`，ID = 文件 stem）；关联 `docs/adr/ADR-*.md` 作为决策/来源；从 PR changed files / title / body / branch 映射平台事实。
4. **slice**：
   - product：`docs/INDEX.md` 中 `### Slices (<T>)` 的 bullets + 对应 PLAN 的任务分解表（Slice 列/依赖列/验收列）；两种来源合并去重，ID 统一为 `<T>/S<n>`；
   - meta：解析 PLAN 的实施拆分/切片表（首列 `S1..Sn` 行）与正文 `S1..Sn` 描述；ID 为 `<plan-stem>/S<n>`；
   - **依赖**：从 PLAN 表格 `依赖` 列解析（如 `S1,S2` / `S1–S3` → 对应节点 ID 写入 `depends_on`）；解析失败不猜测，置空并记 `missing`。
   - **slice 状态**：v1 默认为 `❓ pending`（来自文档“未开始”/未映射到实现 PR）；若平台 PR/commit 明确引用 `<task>/S<n>` 则按 PR 状态映射 `doing/review/done` 等。
5. **验收**：解析任务卡/PLAN 的 `## Acceptance`（或“验收标准”）条目 `A1..An`（保留原编号与文本短语）；状态：若本地 GATE 文档中明确按 `A<n>` 列出检查结果且判定 pass → `status=pass` + 来源 GATE；否则 `pending/❓`（带任务卡来源），不在无证据时标 ✅。
6. **模块/文件**：由任务映射到的 merged code PR 的 changed files（排除 `docs/`、纯文档/配置说明）派生 `module` 节点（按路径排序，截断展示）；来源为 GitHub blob/commit URL + 本地存在性校验；无 code PR 时不出模块节点（T-001 当前无业务 PR → 不编造模块）。
7. **证据/评审/门禁**：
   - product：`docs/evidence/<T>/*`（目录 + 文件条目）、`docs/reviews/REVIEW-<T>*.md`、`docs/reports/GATE-<T>.md`；
   - meta：`evidence/<ID>/*`、`reports/GATE-*.md`、`reviews/REVIEW-*.md`（如存在）；
   - 按文件名中的任务/计划 ID 映射；verdict 从文档显式结论行/标题解析（如 `结论：pass`、`结论：blocked`、`pass-with-issues`）；解析不到标 `❓`。
8. **风险/知识**：`docs/RISKS.md` 表格解析 `R-xxx` + 短语；根视图风险桶取前若干条（≤10）；`K-xxx` 作为文档来源/预留 `knowledge` kind，不强制铺平到根。
9. **平台对象**：PR/Release/Commit 节点由 facts 生成；按 §3.5 映射到任务/计划；平台概览桶显示合并/打开 PR 计数与最新 release。

**product vs meta 差异**

| 维度 | product（`qt-snapshot-recorder`） | meta（`agent-team-os`） |
|---|---|---|
| 平台事实仓库 | `projects.<name>.repo`（产品 repo）+ 可选 team repo PR | `projects.agent-team-os.repo`（=team_repo；collector 不重复拉取） |
| 任务来源 | `docs/tasks/T-*.md` + `docs/INDEX.md` + `docs/plans/PLAN-*` | `docs/plans/PLAN-*.md`（work item）+ `docs/adr/ADR-*.md` |
| 定位/目标 | `docs/INDEX.md` / `PLAN-001` / `goal_files` | `README.md` / `CHARTER.md` / 根 `INDEX.md` |
| 验收/切片 | 任务卡 Acceptance + INDEX Slices + PLAN 表 | PLAN 实施切片表 + 验收表（若有）；无任务卡 |
| GATE/REVIEW/evidence | `docs/reports/GATE-*`、`docs/reviews/REVIEW-*`、`docs/evidence/<T>/` | `reports/GATE-*`、`reviews/REVIEW-*`、`evidence/<ID>/` |
| Release | 产品 releases + `git tag` 解析 commit | team repo 通常无 release；有则同样映射 |

**`projects.yaml` 扩展默认建议**（只配置路径/glob/展示名，不放人工维护的节点内容；D1 默认方案）

```yaml
team_repo: ismaelliang/agent-team-os

projects:
  qt-snapshot-recorder:
    repo: ismaelliang/qt-snapshot-recorder
    local_dir: ../qt-snapshot-recorder
    default_branch: develop
    release_branch: main
    feat_branch_prefix: feat/
    gates: [G0, G1, G2, G3]
    ci_checks: [ci, agent-review]
    goal_files:                 # 保持既有字段
      - docs/SPEC.md
      - docs/process/T-002/G0-requirements.md
    kind: product               # 新增，默认 product（向后兼容）
    view:                       # 新增且全部可选；缺省用脚本内置约定
      goal_files: [docs/INDEX.md, docs/plans/PLAN-001.md, docs/SPEC.md]
      task_globs: [docs/tasks/T-*.md]
      plan_globs: [docs/plans/PLAN-*.md]
      review_globs: [docs/reviews/REVIEW-*.md]
      gate_globs: [docs/reports/GATE-*.md]
      evidence_globs: [docs/evidence/*/*]
      risk_files: [docs/RISKS.md]
      knowledge_files: [docs/KNOWLEDGE.md]
      max_fanout: 10
    feishu_chat_env: FEISHU_CHAT_ID

  agent-team-os:                # 新增 meta 项目条目（--project all 包含）
    repo: ismaelliang/agent-team-os
    local_dir: .
    default_branch: main
    kind: meta
    goal_files: [README.md, CHARTER.md, INDEX.md]
    view:
      position_from: README.md
      task_globs: []            # 无任务卡；work items 从 plan_globs 派生
      plan_globs: [docs/plans/PLAN-*.md]
      adr_globs: [docs/adr/ADR-*.md]
      evidence_globs: [evidence/*/*]
      gate_globs: [reports/GATE-*.md]
      review_globs: [reviews/REVIEW-*.md]
```

- 未配置 `kind` → 默认 `product`；未配置 `view` → 使用脚本默认 globs；现有脚本仅读取已知字段，新增字段不破坏 `collect_report_facts.py` / `lookup_id.py` / `run_report.py`（S1 验收回归）。
- collector 当 `project.repo == team_repo` 时不重复抓取 `team_github`（避免 meta 项目 PR 重复/浪费 API）。

### 3.5 生命周期推导与冲突处理

**输入**

- `doc_status`：product 取任务卡 `Status:` 字段（标准化到生命周期枚举）；meta 取 PLAN 文档头部 `Status:` / `Approved-in:`（`proposed`→`planning`；`approved/accepted`→表示文档声称已批准）。
- `prs`：按**映射规则**关联到任务/计划的 PR：
  1. 引用匹配：PR title/body/head branch 含任务 ID（如 `T-002`）或 PLAN 文档 stem（`PLAN-BRIDGE-001`/短名 `BRIDGE-001`）；
  2. 文件匹配：PR changed files 包含任务卡/PLAN/ADR 路径（用于 meta 计划批准识别，以及 product 的文档相关 PR 归类）；
  3. PR 分类：`code`（含 `docs/` 之外的变化，如 `src/ scripts/ tests/ config/ deploy/ .github/ pyproject.toml`）vs `doc_only`（仅 `docs/`/根 md）。product 任务生命周期只使用 `code` PR 与 release；`doc_only` PR 仅作来源/相关记录，不驱动实现生命周期。
- `release`：release 的 `commit_sha` 等于某 merged PR 的 `merge_commit_sha`，或 release 标题/正文引用任务 ID → 映射到任务。
- `gate`：任务 ID 对应的 GATE 文档 verdict（`pass`/`fail`）。
- `review`：任务 ID 对应的 REVIEW 文档 verdict（`blocked` / `pass-with-issues` / `no-blocking-issues`），按轮次/rN 取最新。

**product 任务生命周期规则（按优先级；首个命中即平台/文档阶段）**

| 优先级 | 条件 | lifecycle | status 示例 | provenance |
|---|---|---|---|---|
| 1 | release 映射到任务 + 存在 mapped merged PR/code PR | `done` | `released:v0.1.0` | fact |
| 2 | mapped merged code PR 存在（无 release） | `done`（若缺 GATE 记 `missing:["gate"]` `❓`；不改变已合并事实） | `merged` | fact |
| 3 | 无 merged，存在 mapped open code PR： | | | |
| 3a | GATE=`pass` 且最新 REVIEW ∈ {`no-blocking-issues`,`pass-with-issues`} | `gate` | `gate_pass_awaiting_merge` | fact |
| 3b | 最新 REVIEW=`blocked` 或 checks 失败 | `doing` | `fixing_must_fix` | fact |
| 3c | 其他 open PR | `review` | `pr_open` | fact |
| 4 | 无任何 mapped PR/release | 取 `doc_status`（`planning/ready/doing/review/gate/blocked`） | `doc:<status>` | doc |
| 5 | 无 `doc_status` 或无法解析 | `unknown` | `unknown` | derived（`missing:["doc_status"]`） |

补充规则：

- `blocked`：仅当任务卡显式 `Status: blocked` 时取 `blocked`；若同时有平台 merged/release，则以平台为准并记冲突。待决决策/阻塞项（如 T-001/D1–D3）写入 `blockers` 并按需渲染，不自动把 planning 改成 blocked。
- 文档声称 `doing/review/gate/done` 但平台没有任何 PR/merge/release：保留 doc 阶段但写 `missing:["platform_evidence"]`（`❓`），不宣称平台已完成；其中 `done` 若平台无 merge/release 视作冲突（以平台无法证实为准，见下）。
- **冲突规则**：当平台推导阶段存在且与 `doc_status` 不同 → 添加冲突对象：
  ```json
  {"field":"lifecycle","doc_value":"ready","platform_value":"done",
   "resolution":"platform","evidence":["PR:.../pull/1","REL:...@v0.1.0"]}
  ```
  `lifecycle` 取平台值，渲染追加 `⚠️（以平台为准）`。样例：T-002 任务卡 `ready` + release `v0.1.0`/PR #1/#2 merged → `done` + `⚠️`；T-001 任务卡 `planning` 且无业务 PR → `planning`（`doc`，无冲突，`blockers` 含 D1–D3 待 leader）。
- **meta PLAN 生命周期规则**：
  - 文档/ADR 经 merged PR 合入（文件匹配）→ 作为 **G1 计划批准事实**（`platform_approval=approved`），work item 生命周期：
    - 尚无实现 slice PR/证据 → `ready`（status `approved_design`；子 slice 为 `❓ pending`）；
    - 有 open slice 实现 PR → `review`/`doing`（复用 3a–3c 规则）；有 merged 实现 PR → `done`（缺 gate 记 `missing`）。
  - 文档 `Status: proposed` / `Approved-in: TBD` 但平台已有 merged PR → **冲突** `doc_value=proposed/TBD`, `platform_value=merged PR #N`, `resolution=platform`，渲染 `⚠️`（样例：`PLAN-BRIDGE-001` PR #7 `4a255ef`、`PLAN-REVIEW-001` PR #8 `3d2ca2f`）。
  - 文档声称 approved 但平台无 merged PR → 不得以文档当审批事实：按无平台批准处理（`planning`）并记录冲突/`❓`。
  - 只有 open PR 触及 PLAN/ADR 文档（尚未合并）→ `review`（设计评审中）；无 PR → `planning`。
- **平台不可用**：collector 失败/非 0/GitHub 不可用 → `project_view.py` 退出码 3，**不生成 view 文件**，stderr 明确原因；不得复用旧 `runs/views/` 缓存冒充当前事实（仅测试/回放可显式 `--facts <fixture>`，且 `meta.facts_replay=true` 标记）。

### 3.6 每层 ≤10 行与分组/排序策略

- **模型**：每个节点 `children` 完整有序；渲染器默认每层最多显示 `max_fanout=10` 行（可配置默认 10），超出时第 10 行位替换为溢出行 `… +N 项（--node <parent> --fanout N 展开）`，不丢弃 JSON 节点。
- **根节点固定桶（≤6 组，天然 ≤10）**：
  1. `goal:<project>`（项目定位/目标，1 行）
  2. `g:milestones`（里程碑 ≤10）
  3. `g:tasks`（任务，按 ID 数值排序，默认 ≤10；当前样例 2 个）
  4. `g:decisions`（全局待决定项，≤10）
  5. `g:risks`（风险，≤10）
  6. `g:platform`（平台概览：PR/Release/打开 PR，≤10）
- **任务节点固定桶（只渲染非空；≤9 组）**：`g:position`（位置/现状/阻塞 1–2 行）、`g:slices`、`g:decisions`、`g:acceptance`、`g:reviews`、`g:gates`、`g:evidence`、`g:modules`、`g:prs`。每个桶内按确定性排序（S1..Sn、D1..Dn、A 数字、轮次、文件路径、PR 号），默认 ≤10 行，超限溢出。
- **排序**：任务 ID 数字升序；slice `S<n>` 数字升序；decision `D<n>`；acceptance 保留原编号数字升序；review 轮次升序（r1, r2, …）；PR 号升序；evidence 文件名升序；risk `R<n>` 表内顺序。JSON key 与列表顺序稳定，保证确定性快照。
- **文本 10 行**：`text` 格式默认总行数 ≤10（不是每层）；`--node` 子树同样 ≤10 行；超出用 `…` 提示下钻。Markmap/HTML 默认 `--depth 2` + 每层 ≤10 行；`--depth all` 可取完整（仍受 fanout 默认 10 约束，除非显式 `--fanout`）。

### 3.7 来源链接与校验

- 每条节点（除纯 group）至少一个 `sources`；doc 来源带相对路径 + 可验证的 GitHub URL；INDEX 锚点（如 `#t-001-s1`）在本地文件校验 `<a id="...">`/标题锚点存在性；缺失 → `exists=false` + `meta.link_issues` + 节点 `missing`，渲染该链接为 `❓路径缺失`（不隐藏、不伪造）。
- PR/Release/Commit URL 直接取 facts `html_url`；校验格式 `https://github.com/<owner>/<repo>/...` 与配置 repo 匹配；不匹配标 `missing`。
- 外部 URL 不做网络请求校验（离线 CI 可测；避免 GitHub 限流）；`--strict-links` 时只要存在 `exists=false` 或 anchor 缺失即退出码 5。
- 渲染时 Markmap 行内链接指向本地 GitHub URL（或 `file://`? 默认 GitHub URL，离线 HTML 点击需要网络；可附带本地相对路径文本）；HTML 离线打开不依赖外网加载 JS/CSS（见 §4.7）。

### 3.8 可选 LLM 短语润色（默认关闭）

- **默认关闭**（无 `--polish` 不调用任何 LLM，零额外成本/延迟，确定性完全保留）。
- 启用方式：仅在显式 `--polish` 时，对 `title` 做**短语润色**，输入为 `{id, kind, current_title, source_excerpts}`（`source_excerpts` 只来自该节点 `sources` 指向的本地文档片段，≤120 字符/条），输出必须为严格 JSON 数组 `[{"id":..., "title":...}]`。
- **校验规则**（确定性，失败即拒绝）：
  1. 输出 ID 集合必须与输入完全一致（不多、不少、不重复）；
  2. `title` ≤40 字符、非空、单行、无 Markdown 链接/HTML；
  3. 不得引入原 `current_title` 与 `source_excerpts` 中不存在的数字、代号（`T-xxx`/`S/D/ADR/R/K/G`）、SHA、PR 号、生命周期/状态词（防止编造事实或状态）；
  4. 不改 `lifecycle/status/conflicts/sources/links`（润色器无权写这些字段）；
  5. 接受后节点写 `provenance="llm"`、`original_title`、`source_refs`；拒绝时 fail loud（退出码 4，stderr 说明原因），不部分应用；用户可去掉 `--polish` 重跑得到确定性视图。
- 建议：v1 发布时默认关闭并在 S2 实现校验器 + 可注入调用（测试用 mock，不需要真实 LLM）；真实启用留作可选开关，由人决定是否日常打开。

## 4. 生成管线与脚本接口

### 4.1 管线

```
GitHub API (status facts: PR/merge/review/checks/release/commits + PR files/body)
+ local git (branch/HEAD/tags)
+ docs (任务卡/INDEX/PLAN/ADR/GATE/REVIEW/evidence/RISKS/Goal 文件)
        │  scripts/project_view.py（确定性；只读）
        ├─ 1) 复用/调用 collect_report_facts.py --period status --no-context --no-feishu
        ├─ 2) view_model.py：文档解析 + facts 合并 + ID/层级/生命周期/冲突/链接校验 → view.json
        ├─ 3) [可选 --polish] LLM 仅短语润色（默认关闭，严格引用校验）
        └─ 4) view_render.py：
             ├─ Markmap Markdown (.md) + offline HTML (.html via markmap-cli)
             ├─ 10 行纯文本 / delta（终端、飞书、日报）
             └─ JSON 规范化（agent）
        ▼
runs/views/<project>-<YYYYMMDD-HHMMSS>.view.json | .md | .html   （runtime-only，gitignored）
```

### 4.2 CLI：`scripts/project_view.py`

| 参数 | 默认 | 说明 |
|---|---|---|
| `--project <name\|all>` | `qt-snapshot-recorder` | 从 `projects.yaml` 读取；`all` 依次生成每个项目；未知项目退出码 2 |
| `--format <f1,f2>` | `text` | 可选 `text`、`markmap`、`html`、`json`，可逗号组合或重复；`html` 隐含生成 Markmap 中间文件；`--format json` 输出规范化 view model 到 stdout（同时保留 runtime 产物，除非 `--no-write`） |
| `--depth <N\|all>` | `2`（markmap/html） | Markmap/HTML 渲染最大深度（root=0）；`all` 完整树（仍受默认 fanout 10 约束） |
| `--node <id>` | 根节点 | 仅渲染指定节点的子树/10 行摘要；未知 ID 退出码 2 |
| `--fanout <N>` | `10` | 渲染时每层最多可见子节点数；默认 10 满足人机契约；手动下钻可放宽 |
| `--since <view.json>` | 无 | 生成 10 行 delta（对比上一份 view model 的 lifecycle/status 变化） |
| `--out <dir>` | `runs/views/` | 运行产物输出目录；不得默认写入 repo 跟踪路径 |
| `--keep <N>` | `20` | 每个项目在 `--out` 下保留最近 N 组产物（`.view.json/.md/.html/.facts.json`）；`0` 表示全部保留 |
| `--open` | 关 | 隐含 `--format html`；生成后用 `xdg-open`/`open` 打开 HTML；无桌面/打开失败仅 stderr 警告，不改变已成功生成产物的退出码（测试用 fake opener） |
| `--no-write` | 关 | 只输出到 stdout，不写任何文件（测试/管道/CI 用） |
| `--facts <path>` | 无 | 复用已有 facts JSON（`run_report.py` 复用同一次采集；测试/回放用 fixture；`meta.facts_replay=true`）；不传则调用 collector |
| `--projects-file <path>` | `projects.yaml` | 配置路径（测试使用临时 fixture 配置，离线 CI 不依赖产品 repo 存在） |
| `--polish` | 关 | 可选 LLM 节点短语润色（默认关闭；校验失败退出码 4） |
| `--strict-links` | 关 | 任意本地来源路径/锚点缺失则退出码 5 |
| `--markmap-bin <path>` | env `MARKMAP_BIN`/PATH | 覆盖 markmap 可执行（测试 stub 用） |

**默认策略**：纯文本默认；生成任何格式都会写 `.view.json`（除非 `--no-write`）；`--format html` 额外写 `.md` + `.html`；`--format markmap` 写 `.md` + `.view.json`；`--format text` 默认写 `.view.json` + 打印文本（是否写 `.md` 按实现简单约定：不额外写 `.md`）。测试与文档以 `.view.json/.md/.html` 口径为准。

**退出码**

| code | 含义 |
|---|---|
| 0 | 成功（含仅文本/markmap；无严格链接错误） |
| 2 | 参数/配置/输入错误（未知 project/node、projects.yaml 缺 local_dir、`--facts` 文件无效等） |
| 3 | 平台事实不可用（collector 失败/GitHub 不可用）：fail-closed，不写 view 产物 |
| 4 | 输出/渲染失败（markmap-cli 缺失/非 0/产出非离线 HTML；`--polish` 校验失败；json/md 已保留时仍返回 4 以示失败） |
| 5 | 开启了 `--strict-links` 且存在失效本地来源/锚点 |

### 4.3 模块拆分（建议）

| 模块 | 职责 |
|---|---|
| `scripts/project_view.py`（新增） | CLI 解析、读取 `projects.yaml`、调用 collector（子进程，`--out` 到 runtime 目录）或读取 `--facts`、编排 model→polish→render、产物命名/保留/`--out`/`--open`、退出码、stderr 告警 |
| `scripts/view_model.py`（新增） | 文档解析（任务卡/INDEX/PLAN/ADR/GATE/REVIEW/evidence/RISKS/Goal）、facts 合并、ID 与分桶、位置/依赖/验收/模块映射、生命周期与冲突推导、sources/链接本地校验、schema 校验 |
| `scripts/view_render.py`（新增） | Markmap Markdown、10 行 text、`--node` 子树、`render_delta`、HTML 调用 markmap-cli + 离线校验、LLM 润色调用/校验器（可注入 mock） |

- 纯函数优先（便于 `pytest` 离线单测）；不在模块 import 时访问网络/读 `.env`（`project_view.py` 仅通过 collector 获取平台事实；collector 自己读本地凭证/环境变量，且不把凭证写进 facts 输出）。
- 复用 `collect_report_facts.py` 的 `--period status --no-context --no-feishu --out <runtime>`，与 `query_project_status.py:46-61` 同一模式（subprocess + 超时 + 非 0 转退出码 3）；不重复实现 GitHub API 逻辑。

### 4.4 collector 最小扩展（S1 范围）

说明：只扩展“status facts 无法表达任务/PR/release 映射”所缺的字段；文档结构解析归 `view_model.py`。

| 扩展 | 位置 | 内容 |
|---|---|---|
| PR 文件与正文摘录 | `collect_report_facts.py:131-156` `pr_summary()` | 增加 `files`: `[path, ...]`（调用 `GET /repos/{repo}/pulls/{number}/files?per_page=100`，最多 100 条，截断标 `files_truncated`）；`body_excerpt`: PR body 前 2000 字符（用于 ID 引用映射）；保留现有字段不变（`number/title/html_url/state/merged/merged_at/merged_by/merge_commit_sha/base/head/head_sha/labels/additions/deletions/changed_files/created_at/updated_at/reviews/checks`）。open PR 也抓 files/body。 |
| Release 精确 commit | `collect_report_facts.py:175-190` `collect_product_github()` | releases 增加 `target_commitish` 与 `commit_sha`（通过 `GET /repos/{repo}/commits/{tag}` 或本地 `git rev-parse <tag>^{commit}` 解析；解析失败 `commit_sha=null` 并写入事实标注，不编造）；用于把 `v0.1.0` 映射到 merge commit `d1e0f1b` |
| meta 项目不重复抓取 | `collect_product_github()` / `main()` | 当 `project["repo"] == team_repo` 时不重复调用 `collect_repo_prs` 到 `team_github`（或令 `team_github` 复用 `github` 的结构），避免重复 API；普通 product 项目保持原行为 |
| （可选）任务卡摘要字段 | `collect_tasks()` | 也可在 view_model 直接读任务卡；为避免双真相，v1 优先由 view_model 读 docs 解析 Goal/Acceptance/Links；collector 的 `tasks[]` 保持兼容；若实现选择扩展，必须保证字段只增不改 |

API 调用规模：status 下 PR 数受限（`per_page=100`），每个 PR 增 1 次 files 调用；releases ≤30 每个 1 次 commit 解析；`run_report.py` 通过 `--facts` 复用同一次采集，避免重复调用。平台异常保持 fail-closed（现有 `sys.exit("GitHub facts unavailable ...")` 行为），由 `project_view.py` 转退出码 3。

### 4.5 运行产物与路径

| 产物 | 路径（默认） | 说明 |
|---|---|---|
| facts 快照 | `runs/views/<project>-<YYYYMMDD-HHMMSS>.facts.json` | 仅 runtime；复用 `--facts` 时不重复写（或写引用元信息） |
| view model | `runs/views/<project>-<YYYYMMDD-HHMMSS>.view.json` | 确定性 JSON，agent 消费/审计 |
| Markmap Markdown | `runs/views/<project>-<YYYYMMDD-HHMMSS>.md` | 可展开 Markdown（Markmap 语法）；供 CLI/调试/转 HTML |
| offline HTML | `runs/views/<project>-<YYYYMMDD-HHMMSS>.html` | Markmap 交互思维导图；自包含离线资源（无外链 CDN） |
| 文本/delta | stdout（可选后续写 `.txt`） | 给飞书/终端/日报；不要求额外文件 |

- 全部写在 `runs/views/`（`.gitignore` 已忽略 `runs/`，`git check-ignore runs/views/x` 应命中）；`--out` 可指定其他 runtime 目录（测试临时目录），但**不得**默认写 `docs/`、任务卡、`BOARD.md` 或产品 repo。
- `--keep N` 仅清理该输出目录下同 project 前缀的历史时间戳产物组（不删除他人目录/非本工具文件）；清理失败警告不掩盖主结果。
- 不新增固定 map 文档；既有未跟踪 `docs/maps/` 不由本工具生成/修改（交人另行处理）。

### 4.6 Markmap 渲染方案

1. **可执行发现**：按 `--markmap-bin` → env `MARKMAP_BIN` → `shutil.which("markmap")` → `npx --no-install markmap`（要求本地已有 node_modules）顺序探测；不做隐式联网 `npx -y`（生产服务器可预先安装并固定版本，文档写安装步骤）。本机 `node v22.23.2`/`npx` 可用，但 `markmap-cli` 当前未安装，S2 必须实测并记录版本/命令/离线标志。
2. **调用**：生成 `<project>-<ts>.md` 后调用 markmap 输出 HTML（S2 以 `markmap --help` 实测为准，例如 `markmap <in.md> -o <out.html> --no-open --offline`；若安装版本无 `--offline` 参数，则必须固定支持离线的版本或明确失败，不能产出依赖外网 CDN 的假离线 HTML）。
3. **离线校验**：产出 HTML 后确定性检查——不得包含外部 `http(s)://` 的 `<script src>`/`<link href>`（内联资源允许）；否则视为渲染失败（退出码 4）。HTML 头部/注释带 `as_of`/`HEAD` 与“derived view”说明（可加入 `<meta>` 或标题副行）。
4. **本地打开**：`--open` 调 `xdg-open`/`open`；桌面环境可用；无桌面失败显式提示（测试用 fake opener）。
5. **飞书打开**：飞书聊天优先收到 ≤10 行文本（关键信息不依赖附件）；完整视图 HTML 通过 `feishu_file.py --path runs/views/<...>.html` 作为文件发送（飞书文件消息可下载，用户在浏览器打开；飞书内嵌预览不依赖 Markmap JS，不承诺在线渲染）。文件发送失败不阻塞文本回复，记录日志/错误。
6. **失败处理**：markmap-cli 缺失/非 0/非离线 → **fail loud**（stderr 说明安装提示 + 退出码 4），保留已生成的 `.view.json`/`.md`，不产出或删除损坏的 `.html`；调用方（orchestrator tool / run_report）可回退为 10 行文本/`.md` 并明确标注“HTML 渲染不可用”；`--format text`、`--format markmap`、`--format json` 不依赖 Node，无 LLM/无 Node 也可用。

### 4.7 10 行纯文本与 delta 渲染

- **请求**：`--format text`（默认），`--node <id>` 可下钻到某任务/桶；`--since <prev.view.json>` 生成 delta。
- **格式**：第一行标题行（项目 · 视图 · `as_of` · `HEAD`）；随后 ≤9 行（总计 ≤10 行）：
  - 每行阶段：`<图标> <稳定 ID> · <短语> · <生命周期/状态>` + 必要的信息（冲突 `⚠️`、证据/下钻提示）；
  - 至少包含定位、任务清单/状态、待决定/阻塞、下钻命令提示；完整 HTML/JSON 路径在第 9/10 行（若生成）；
  - 单行短语、无 Markdown 表格、无多行段落；行宽目标 ≤100 字符（中文按字符计，代码/路径可略长）。
- **示例（基于 §2.3 快照，实施后以真实计算为准）**：

```text
qt-snapshot-recorder · 项目状态视图 · as_of 2026-12-15 17:00 CST · develop@5f083ba
1. 定位：au 主连 500ms 全字段快照录制器 → 本地跑通 → systemd 7×24 服务器部署
2. T-001 ⏳ planning · au 500ms 快照录制器（主交付；PLAN-001 待 leader 批）
3. T-002 ✅ done · ⚠️ 任务卡 Status=ready vs 平台 v0.1.0 已发布（以平台为准）
4. T-001 位置：主交付 → PLAN-001 → S1–S5 未开始；阻塞：T-001/D1–D3 待 leader ❓
5. T-002 证据：PR #1/#2 已合并 · GATE-T-002 pass · REVIEW r1 blocked → r2 pass-with-issues
6. 平台概览：产品 PR #1–#8 已合并 · release v0.1.0（d1e0f1b）· 打开 PR 0
7. 风险：R-003 日历/节假日 · R-008 休市误判缺口 · R-004 换月（详见 RISKS.md）
8. 展开：python scripts/project_view.py --project qt-snapshot-recorder --node T-001
9. 完整 Markmap：runs/views/qt-snapshot-recorder-<ts>.html（offline）
```

- **delta**（`--since`）：对比上一份 view JSON 的任务/slice 生命周期与 status；输出变化行（如 `🔄 T-002 ready→done`，`➕ 新任务/新 PR`，`⚠️ 新冲突`）置于当前摘要前，总行数仍 ≤10；无变化时明确一行“无状态变化”。供日报/周报/月报/leader 汇报复用。
- **`--node` 下钻**：例如 `--node T-001` 输出 ≤10 行：位置/现状、S1–S5 状态与依赖、D1–D3、验收进度、证据/PR 缺失、下钻命令（`--node T-001/S1`）。

### 4.8 确定性

- 输入固定（facts JSON + docs 内容 + `--projects-file`）时，`.view.json` 字节级确定（键排序稳定、节点/children 排序规则固定、`as_of` 取 facts `generated_at`；`generated_at` 为生成时刻，测试快照比较时忽略或由 fixture 固定）。
- 不依赖当前时间决定生命周期/状态；不依赖随机数；不因网络差异改变排序；可选 LLM 关闭时不调用模型。
- 产物文件名时间戳来自生成时刻（Asia/Shanghai，`YYYYMMDD-HHMMSS`），不影响模型内容。

## 5. 入口与集成

### 5.1 CLI 直接查询（人随时可跑）

```bash
# 10 行文本（默认）
python scripts/project_view.py --project qt-snapshot-recorder

# 生成 Markmap Markdown + 离线 HTML 并打开
python scripts/project_view.py --project qt-snapshot-recorder --format markmap,html --open

# 下钻到 T-001 子树（10 行）
python scripts/project_view.py --project qt-snapshot-recorder --node T-001

# meta 项目 + 全部项目
python scripts/project_view.py --project agent-team-os --format text,html
python scripts/project_view.py --project all --format json

# 复用已有 facts（测试/回放/避免重复采集）
python scripts/project_view.py --project qt-snapshot-recorder --facts runs/reports/REPORT-status-2026-12-15.facts.json --no-write
```

### 5.2 飞书 @bot（与 PLAN-BRIDGE-001 对齐，不堆旧关键词路由）

**现状（以代码为事实）**：`scripts/feishu_bridge.py` 仍以 `STATUS_KEYWORDS/HELP_KEYWORDS/POLICY_KEYWORDS/THANKS_KEYWORDS` + `route_intent()`（`:65-74,207-219`）把状态类问题送给 `query_project_status.py` → reporter 纯文本；只有 1 个飞书 bot `agent-team-bridge`。`PLAN-BRIDGE-001`（PR #7 merge `4a255ef`）已设计薄 transport + 只读 `orchestrator` + `scripts/orchestrator_tools.py`（facts/approvals/lookup），但 S1/S2 尚未实现。

**本计划接入方式（D2 默认 A，依赖 PLAN-BRIDGE-001 S2）**：

1. 在 `scripts/orchestrator_tools.py` 增加受约束子命令 `view`（不改 wrapper 的受约束原则）：
   ```text
   python scripts/orchestrator_tools.py view --project <name> [--node <id>] [--format text|markmap|html|json] [--since <view.json>]
   ```
   - 校验 `--project` 来自 `projects.yaml`、`--node` 属于本次生成的 view model；固定输出目录 `runs/views/`（不暴露任意 `--out`，不接受 shell/任意 python）；执行 `project_view.py` 子进程（超时 120s）并输出结构化 JSON：
     `{ok, text (≤10 行), view_json, markmap_md, html, as_of, head, exit_code, error}`；
   - 失败（平台不可用 exit 3 / markmap exit 4）时 `ok=false` 并带 `text` 回退（例如 10 行文本 + “HTML 渲染不可用”说明），不编造状态。
2. `agents/orchestrator/AGENTS.md` / `TOOLS.md` 增加：当用户问“项目现状/任务地图/任务进度/生命周期/处于什么位置/生成视图”时，调用 `orchestrator_tools.py view`，用其 `text` 作为回复主体（≤10 行，保留下钻命令/路径），可按 D2 选择附带 HTML 文件；不自行编造状态。
3. **不修改 `feishu_bridge.py` 的语义关键词路由**：不新增“项目地图/任务地图”等关键词；`grep` 验收确保未往 `route_intent` 堆语义。若需要返回 HTML 文件，只在 bridge 的 transport 层增加**附件白名单发送**（可选，小改动）：orchestrator decision/reply 可携带 `attachments: ["runs/views/<project>-<ts>.html"]`；bridge 校验路径必须在 `runs/views/` 下、后缀 `.html/.md`、无路径穿越、文件存在且大小受限后调用 `feishu_file.py`；文件发送失败不影响已发文本并记录日志。若该附件扩展不纳入 BRIDGE-001 decision schema，则 @bot v1 仅回 10 行文本 + 运行时路径；完整 HTML 通过日报/CLI 文件发送。
4. **失败与回退**：orchestrator/tool 失败按 PLAN-BRIDGE-001 fail-closed 文案（不降级关键词路由）；view 工具平台不可用不回退旧 facts 缓存；markmap 失败回退文本并明确告知；`--simulate`/单测用 mock 工具与 fake opener 离线验证。
5. **依赖**：PLAN-BRIDGE-001 S1（orchestrator 角色/权限）与 S2（`orchestrator_tools.py` + `orchestrator_dispatch.py` + bridge 瘦身）合并后再落 VIEW S3 的飞书子切片；若 D2 选 B，则 v1 在 bridge 增加确定性快路径 `/view`（仍非自然语言关键词，仅命令 token），后续迁移到 orchestrator/tools。

### 5.3 日报/周报/月报与 leader 汇报

- **复用同一 facts + 同一 view model**：`scripts/run_report.py` 在 `collect_report_facts.py` 生成 `runs/reports/REPORT-<period>-<date>.facts.json`（`:95-107`）后，调用 `project_view.py --project <p> --facts <该 facts 路径> --format text,html [--since <上一份 view.json>] --out runs/views/`（不二次采集平台）；得到 10 行摘要/delta 与 HTML runtime 路径。
- **报告正文**：在生成的日报/周报/月报中追加确定性章节 `## 项目视图（10 行摘要）`（带 `as_of`/`HEAD`，内容来自 view model 的 text/delta，不让 LLM 改写任务状态；可由 `run_report.py` 在 reporter 写报告后按 marker 注入或校验 reporter 原样包含）；完整 Markmap HTML/JSON **不进 report 提交**，只在报告内记录 runtime 路径/说明。日报仍按现有流程提交到产品 repo `docs/reports/...`（既有行为），视图本身 runtime-only（D3 默认）。
- **发飞书（leader 汇报）**：`--send-feishu` 时除现有报告文件外，`feishu_notify.py` 发送 10 行文本摘要（@ 人，不含 merge 命令）+ 若 HTML 存在则 `feishu_file.py --path runs/views/<project>-<ts>.html` 发送离线思维导图文件；渲染/上传失败不伪造成功，日志标注失败并仍发送文本。
- **主动触发，不依赖定时器**：人可以随时 CLI 生成，或 @bot 询问后由 orchestrator view tool 即时生成/发送（§5.2）；systemd timer 仍只是可选模板（`deploy/systemd/agent-team-daily-report.{service,timer}`），不需要安装即可使用视图/日报。
- **权限**：reporter 的正式报告任务仍按现有 profile 写报告文件/BOARD（单写者），视图生成是只读派生且产物 runtime-only；聊天路径维持 `--readonly`（PLAN-BRIDGE-001 S1）。不新增给 reporter/LLM 写 repo 的能力；审批/修改流程不变。

### 5.4 权限与写入边界

| 主体 | 读 | 写 | 网络/LLM | 审批/合并 |
|---|---|---|---|---|
| `project_view.py`（CLI/工具） | 两个 repo 的 docs/源码/测试/evidence、GitHub facts、local git（只读） | 仅 `runs/views/` runtime 产物（gitignored） | collector 调 GitHub API；默认不调 LLM | ❌ |
| `view_model.py` / `view_render.py` | 同上（纯函数/文件读取） | 无（或仅由调用方指定 runtime 路径） | markmap-cli 本地子进程；LLM 仅 `--polish` 显式启用 | ❌ |
| orchestrator（聊天） | Read/Grep/Glob + 只读 git + `orchestrator_tools.py view` | ❌（工具只写 runtime `runs/views/`） | 只读工具链 | ❌ |
| reporter（正式报告） | facts、view model、docs | 既有报告/BOARD 范围（不变） | 既有 | ❌ |
| `feishu_bridge.py` | 不读 repo（transport） | 仅 runtime 状态/日志；可选发送白名单附件 | 不跑 LLM（除 orchestrator） | ❌ |
| 人 `me`/`leader` | 全部 | — | — | ✅ GitHub review/merge/tag |

## 6. 权限、安全、事实边界（硬规则）

1. **只读事实**：VIEW 实现不得修改产品 repo 源码/测试/docs、team repo 的 `BUILD/BOARD/PLAN/ADR/tasks`、`projects.yaml` 以外的事实文档或任何 git 状态；不 `git commit/push/tag`。
2. **runtime-only**：所有视图产物（`.view.json/.md/.html/.facts.json`）写 `runs/views/`（`runs/` 已 gitignored）；不提交固定 map 文档、不写入 `docs/maps/`；不改既有 `docs/maps/` 未跟踪项。
3. **无密钥输出**：输出/日志/HTML 不得包含 `.env` 值、`GH_TOKEN`、`LARK_APP_SECRET`、`github_pat_*`、`ghp_*`、私钥等；facts 只保留白名单字段；测试做 secret scan。
4. **平台不可用 fail-closed**：collector 失败/缺 token/GitHub 限流或不可用 → 退出码 3，不生成视图、不读旧缓存、不拿文档冒充平台事实；错误明确到 stderr/日志。
5. **不伪造**：缺字段标 `❓`；冲突同时给出 doc 与平台值并明确 `resolution=platform`；不猜测 PR/任务归属（无法确定时不关联并记 `missing`）。
6. **LLM 边界**：默认不启用；仅 `--polish` 允许短语润色且必须通过 ID/长度/引用校验；不得改写状态/生命周期/链接/冲突；不把群聊、私有记忆、凭证作为输入。
7. **审批流程不变**：agent 不 approve/merge/tag；飞书只做文本/文件通知，不含 merge 命令；审批事实仍是人工 GitHub review/merge；不写本地审批账本。
8. **离线 HTML**：不得依赖外部 CDN/脚本；生成后校验无外链 `<script src>`/`<link href>`；失败不假装成功。

## 7. 验收标准

> 命令在 team repo 根目录、`qt2026` conda env 或 CI 等价环境执行；证据统一写入 `evidence/VIEW-001/`。离线测试必须不依赖网络、LLM、markmap 二进制或产品 repo 目录（使用 `tests/fixtures/view/` + 临时 `projects.yaml` + `--facts`）；真实 smoke 另行记录命令与输出。

| ID | 验收点 | 可执行验证（命令/断言/样例） | 证据 |
|---|---|---|---|
| A1 | 人机输出契约达标（每层 ≤10 行、短语、图标、来源链接、10 行文本、展开路径） | `python -m pytest tests/test_view_render.py -q -k "fanout or text_lines or markmap or icons"`：默认渲染每层可见行 ≤10（含溢出节点）；`title` 长度 ≤40；每行含图标+ID+短语+链接/下钻提示；`--format text` stdout ≤10 行且首行含 `as_of` 与 `HEAD`；`--node T-002` ≤10 行；从 root 到 `T-002` → `evidence` → 具体证据文件 ≤3 次展开（Markdown 层级断言） | 测试输出 + `evidence/VIEW-001/a1-contract.txt` |
| A2 | 任务列表/生命周期/项目位置准确（qt 样例） | 基于 `tests/fixtures/view/qt_status.facts.json` + `qt_repo/docs`：`T-001` lifecycle=`planning`（provenance doc，无业务 PR）；`T-002` lifecycle=`done`；`T-001/S1..S5` 存在且 `depends_on` 符合 PLAN-001 表（S2←S1、S3←S1/S2、S4←S1–S3、S5←S1–S4）；`T-001/D1..D3` 为 pending blocker；`T-001/A1..A8` 存在；`T-002` 含 acceptance A1..A6（原编号）、modules `models.py/grid.py`、PR #1/#2、release v0.1.0、GATE-T-002 pass、REVIEW-T-002 blocked→r2 pass-with-issues；T-002 位置为演示模块而非 T-001 交付；无 T-001 业务 PR 被关联 | `evidence/VIEW-001/a2-qt-sample.txt` |
| A3 | 冲突与缺数据标记（平台优先、❓不编造、fail-closed） | 同一 fixture：`T-002` 存在 conflict `{field:"lifecycle", doc:"ready", platform:"done", resolution:"platform"}` 且渲染含 `⚠️`；`PLAN-BRIDGE-001` 存在 conflict doc `proposed/TBD` vs platform `PR #7 merged`；删除 fixture GATE 文件 → 任务标 `missing:["gate"]`（`❓`）且不编造 pass；注入不存在证据路径 → `exists=false` + `link_issues`；collector 失败模拟（无 token/API 500）→ CLI exit 3，stderr 明确，`--out` 目录无新 view 文件 | `evidence/VIEW-001/a3-conflicts.txt` |
| A4 | meta 项目与多项目通用（`projects.yaml` 配置） | `tests/fixtures/view/team_status.facts.json` + `team_repo/docs`：`PLAN-BRIDGE-001`、`PLAN-REVIEW-001` 为 work items；PR #7/#8 通过 changed files 映射为 plan 批准；slice `S1..S4`/`S1..S5` 存在且 `❓ pending`；`--project all` 在一次运行生成两个项目的 `.view.json`/文本；未知 project exit 2；现有 `collect_report_facts.py`/`lookup_id.py` 对扩展后 `projects.yaml` 的兼容测试通过（qt 结果不变，meta 不重复抓 team PR） | `evidence/VIEW-001/a4-projects.txt` |
| A5 | view model JSON schema 与确定性 | `python -m pytest tests/test_view_model.py tests/test_view_render.py -q -k "schema or deterministic or snapshot"`：校验所有节点必填字段/枚举/唯一 ID/parent-children 一致/sources/provenance/conflicts/missing/as_of/head；相同 fixture+docs 两次运行 `.view.json` 字节一致（固定 `as_of`）；与 golden snapshot `tests/fixtures/view/expected/` 匹配；`--format json` stdout 可被 `json.loads` | `evidence/VIEW-001/a5-model.txt` |
| A6 | 输出格式、路径与 CLI 退出码 | `tests/test_project_view_cli.py`：`--format text|markmap|json` exit 0；指定 `--out <tmp>` 生成 `<project>-<ts>.view.json`，`--format html` 生成 `.md`+`.html`；`--no-write` 不写文件；`--keep 2` 清理旧时间戳组；`--node`/`--depth`/`--fanout`/`--since` 生效；markmap stub 成功生成 HTML（无外链 script 校验）exit 0；markmap 缺失/失败 stub → exit 4、stderr 含安装提示、`.view.json/.md` 保留、无损坏 `.html`；未知 `--node` exit 2；`--open` 用 fake opener 记录调用 | 测试输出 + `evidence/VIEW-001/a6-cli.txt` |
| A7 | 链接与来源有效性 | `tests/test_view_render.py -q -k "links"`：所有本地 `sources[].path` 在 fixture docs 中真实存在（或显式 `exists=false` 并进 `link_issues`）；GitHub URL 符合 `https://github.com/<repo>/blob/<branch>/<path>` 或 facts 的 PR/release `html_url`；INDEX 锚点（`t-001-s1`、`t-002-d1` 等）存在性校验；PR #1/#2、`v0.1.0`、GATE-T-002、evidence 文件链接均存在且可解析；`--strict-links` 发现缺失时 exit 5；不发起网络请求（mock 断言） | `evidence/VIEW-001/a7-links.txt` |
| A8 | 只读、runtime-only、不生成/不提交固定 map 文档 | 在干净工作区运行 CLI 默认输出后：`git status --porcelain` 无 project_view 引起的 tracked 文件新增/修改；`git check-ignore -q runs/views/<file>` 返回 0；`git diff --name-only` 为空；`docs/` 与 `../qt-snapshot-recorder` 无写入（对比运行前后文件哈希/mtime）；既有未跟踪 `docs/maps/` 未被修改；测试断言没有任何 `docs/**map*` 新文件产生 | `evidence/VIEW-001/a8-runtime-only.txt` |
| A9 | 日报/周报/月报与 leader 汇报集成 | `tests/test_report_view_integration.py -q`（mock reporter/feishu）：`run_report.py` 调 `project_view.py --facts <同一 facts>`（不二次 collector）；报告含确定性 `## 项目视图（10 行摘要）` 章节（as_of/HEAD、≤10 行）；`--since` 测试（上一份 fixture T-001 planning → 当前 ready）产生 `🔄` 变化行且总行 ≤10；HTML 写到 `runs/views/` 且不进入 repo/报告提交路径；mock `--send-feishu` 发送文本 + HTML 文件（`feishu_file.py`），无 merge 命令；视图生成失败时报告显式注明不可用，不编造摘要 | `evidence/VIEW-001/a9-report.txt` |
| A10 | 飞书 @bot 经 orchestrator/tools 接入（依赖 PLAN-BRIDGE-001 S2） | `tests/test_orchestrator_view_tool.py -q`（mock）：`orchestrator_tools.py view --project ... --node ... --format text,html` 返回结构化 JSON（text ≤10 行、路径在 `runs/views/`、as_of/head）；orchestrator 决策使用该 tool 回复（不新增 bridge 关键词）；`grep -nE "项目地图|任务地图|VIEW_KEYWORDS" scripts/feishu_bridge.py` 无新增语义路由；如启用附件：仅允许 `runs/views/*.{html,md}`、拒绝路径穿越/其它文件，文件失败仍保留文本；markmap 失败时回退文本并明确提示；若 BRIDGE-001 S2 未合入，证据中记录 blocked，不改旧关键词路由 | 测试输出 + 真实/模拟 @bot 记录（可选 `feishu_bridge.py --simulate`） |
| A11 | 可选 LLM 润色默认关闭与安全边界 | 测试断言默认运行不调用 LLM/不读取模型；mock 润色：合法输出改 title 后写 `provenance="llm"`、`original_title`、`source_refs`；非法输出（缺 ID/多 ID/编造数字或代号/SHA/超 40 字符/含链接）拒绝并 exit 4，不部分应用；对 `.view.json/.md/.html`/stderr 做 secret scan（`ghp_`、`github_pat_`、`sk-`、`LARK_APP_SECRET`/`.env` 值）无命中；离线 HTML 无外部 `<script src=http`/`<link href=http` | `evidence/VIEW-001/a11-security.txt` |
| A12 | 文档更新、流程与完成定义 | S4b 文档更新完成（README/CLAUDE/DECISIONS/skills/bridge README 等，见 §9）；`python -m compileall -q scripts tests && python -m pytest -q` 退出 0；reviewer 无未关闭 must-fix；gatekeeper 在干净环境复跑验收；`evidence/VIEW-001/` 含命令输出、真实 smoke（若无平台凭证则 fixture + 说明）与人的 3 次展开主观验收记录；PLAN/ADR 经人类 GitHub PR review/merge 批准（非 chat-only）；无固定 map 文件入库（`git ls-files docs/maps` 为空或仅既有未跟踪、无新增 map 文档） | CI/测试输出 + PR merge 记录 + evidence 目录 |

**人的主观验收（A13，定性检查）**

- 打开 `runs/views/<project>-<ts>.html`：首屏能看懂项目定位 + 任务列表 + 各自生命周期图标；
- 任意任务到具体证据/PR 路径 **≤3 次展开/点击**；
- 默认每层 ≤10 行、每行一个短语、不出现大表格/长段落作为默认回答；
- 10 行文本能在 30 秒内让 leader 说出：现在有哪些任务、各自在哪一步、卡在哪、下一步做什么；
- `⚠️` 冲突（如 T-002）一眼可见且明确标“以平台为准”，`❓` 缺数据不被伪装成事实。

## 8. 测试计划与 fixture/快照

### 8.1 测试分层

| 测试文件（拟新增） | 覆盖 |
|---|---|
| `tests/test_view_model.py` | 文档解析（任务卡 Acceptance、INDEX Slices/锚点、PLAN 表/依赖/里程碑、GATE/REVIEW verdict、RISKS、evidence 列表、meta PLAN 表）；PR→任务映射（引用/文件/分类 doc_only vs code）；release→PR 映射；生命周期规则表与冲突对象；meta plan 批准规则；ID 生成/唯一性/分桶/排序；缺失数据 `❓`；确定性 |
| `tests/test_view_render.py` | Markmap Markdown 语法与每层 fanout/溢出/depth；10 行文本与 `--node`/`--since` delta；链接/锚点校验；schema 断言；JSON canonical；LLM 润色校验器（mock 合法/非法）；离线 HTML 校验逻辑（stub） |
| `tests/test_project_view_cli.py` | CLI 参数/默认策略/退出码 0/2/3/4/5；`--out`/`--keep`/`--no-write`/`--open`（fake opener）；`--facts` 回放与 `--projects-file` temp config；`--project all`；collector 失败 fail-closed 不产生产物；runtime-only 无 tracked 改动 |
| `tests/test_report_view_integration.py` | `run_report.py` 复用同 facts、报告 10 行摘要章节/delta、`--send-feishu` mock（文本 + HTML 文件、无 merge 命令）、视图失败不伪造 |
| `tests/test_orchestrator_view_tool.py` | `orchestrator_tools.py view` 参数校验/输出契约/附件白名单/失败回退/不新增 bridge 关键词（依赖 BRIDGE-001 S2；未实现前可用 stub 接口测试，集成测试标记 skip 或随依赖 PR 启用） |
| 回归 | 现有 `tests/test_feishu_bridge.py` 保持通过（BRIDGE-001 会更新其路由断言，属上游计划）；`collect_report_facts.py` 现有输出字段只增不减 |

### 8.2 离线 fixture 与快照

- `tests/fixtures/view/projects.yaml`：临时配置指向两个 fixture 仓库目录（`qt_repo/`、`team_repo/`），不含真实产品 repo 绝对路径 → CI 只 checkout team repo 也可跑。
- `tests/fixtures/view/qt_repo/docs/`、`team_repo/docs/`：从当前真实文档裁剪/构造的最小集合，保留关键结构：
  - qt：`docs/INDEX.md`（T-001/T-002、S1–S5 锚点、D1–D3、R/K 列表）、`docs/tasks/T-001-au-recorder.md`（planning, A1–A8, 默认 D）、`T-002-workflow-demo.md`（ready, A1/A2/A6/A3/A4/A5）、`docs/plans/PLAN-001.md`（S 表/依赖/M1–M3/D1–D3）、`docs/SPEC.md`、`docs/RISKS.md`、`docs/KNOWLEDGE.md`、`docs/reports/GATE-T-002.md`、`docs/reviews/REVIEW-T-002.md` 与 `-r2.md`、`docs/evidence/T-002/*` 少量代表文件、`docs/adr/ADR-001..005`、`docs/id_links.yaml`；
  - team：`README.md`/`CHARTER.md`/`INDEX.md` 最小版、`docs/plans/PLAN-BRIDGE-001.md`、`PLAN-REVIEW-001.md`（保留 Status/proposed/TBD、实施切片表 S1–S4/S1–S5、待决定 D1–D3）、`docs/adr/ADR-BRIDGE-001-*.md`、`ADR-REVIEW-001-*.md`；可选包含一个未合并的 `PLAN-VIEW-001.md` fixture 验证 `planning` 状态。
- `tests/fixtures/view/qt_status.facts.json`、`team_status.facts.json`：手工/脱敏的确定性 facts 快照，字段与 collector 扩展后一致：
  - `generated_at` 固定（如 `2026-12-15T17:00:00+08:00`）；
  - qt：`tasks` 含 T-001 planning、T-002 ready；`github.merged_prs` 含 PR #1（`d6c758a`，title 含 T-002，files 含 `src/qt_snapshot_recorder/models.py`、`grid.py`、`tests/...`）、PR #2（`d1e0f1b`，title 含 T-002 / release）、PR #5（T-002 G0，doc-only files）、PR #8（docs migrate，doc-only）；`open_prs: []`；`releases` 含 `v0.1.0`、`commit_sha: "d1e0f1bbc6ac930c4f75d84c90e822a11f90a635"`（展示 7 位 `d1e0f1b`）；reviews/checks 最小集合；
  - team：`github.merged_prs` 含 PR #7（`4a255ef`，files 含 `docs/plans/PLAN-BRIDGE-001.md`、ADR）、PR #8（`3d2ca2f`，PLAN-REVIEW-001）、PR #9（`ddb4980`，README）、其余 PR #1–#6；必要 `files` 路径；`tasks: []`；无 releases；
  - 不包含任何 token/凭证；facts 文件名/字段校验由测试断言。
- **golden 快照**：`tests/fixtures/view/expected/` 保存基于上述 fixture 生成的 `qt.view.json`（或按语义投影的紧凑快照）、`qt.text`、`team.text`、Markmap `.md`；快照更新只允许因 fixture/docs 变更并在 PR 中审阅（reviewer 检查无回归）。
- 离线约束：unit/CLI 测试 monkeypatch 临时 `PATH` 的 `markmap` stub 或 `--markmap-bin`，不访问 GitHub/模型/网络，不要求 node 安装；真实 markmap-cli 离线渲染验证在 gatekeeper 环境执行并留证。
- 真实 smoke 记录（人工/gatekeeper）：有 `GH_TOKEN`/网络时对真实 repo 运行一次 CLI（默认 text + html），输出 `as_of`/HEAD 与产物路径写入 `evidence/VIEW-001/`；若 CI/环境无凭证，记录 fixture 验收并注明真实 smoke 另行执行。

### 8.3 人的理解度评估

- 主观验收见 A13；gatekeeper/leader 用 fixture 或真实生成的 HTML 在浏览器打开检查 3 次展开路径；文本摘要在飞书/终端各发一次确认可读性。
- 收集反馈记入 `evidence/VIEW-001/human-review.md`（是否需要更少行、图标是否清楚、链接是否可点、下钻命名是否直观），作为后续迭代依据（不阻塞 G1 批准，但 S4 需记录）。

## 9. 实施切片（S1–S4）

> 每个 Slice 一个 owner、一个独立 worktree/分支、一个小 PR；测试随代码提交；未获 G1 批准前不开始实现。S4 拆为 S4a（developer：测试/验收/证据）与 S4b（planner：文档/索引/决策回填）以满足单写者与角色权限。所有 PR 由人 review/merge。

| Slice | 内容 | 主要文件 | Owner | Reviewer | Gate | 依赖 | 覆盖验收 |
|---|---|---|---|---|---|---|---|
| S1 view model builder | collector 最小扩展（PR files/body excerpt、release commit_sha、meta 不重复抓 team PR）；新增 `view_model.py`（文档解析、ID/层级/分桶/排序、位置/依赖/验收/模块、生命周期与冲突、sources/链接校验）；`projects.yaml` 增加 `kind`/`view` 默认支持与 `agent-team-os` 条目（仅路径/glob 配置）；fixtures 与单测 | `scripts/collect_report_facts.py`、`scripts/view_model.py`、`projects.yaml`、`tests/test_view_model.py`、`tests/fixtures/view/**` | developer | reviewer | gatekeeper | 无（G1 批准后） | A2, A3（模型）, A4（模型/配置）, A5, A7（模型） |
| S2 Markmap/text renderer + runtime outputs/links | 新增 `view_render.py`：Markmap Markdown、离线 HTML（markmap-cli 探测/调用/离线校验/失败处理）、10 行文本/`--node`/`--since` delta、JSON canonical、fanout/深度/溢出、链接校验呈现、可选 LLM 润色校验器（默认关）；产物命名/保留（可先在库函数层实现，CLI 在 S3 串起）；实测 markmap-cli 版本/离线参数并留证 | `scripts/view_render.py`、`tests/test_view_render.py`、`tests/fixtures/view/expected/**` | developer | reviewer | gatekeeper | S1 | A1, A5（渲染快照）, A6（渲染部分）, A7（渲染部分）, A11（润色校验/离线性） |
| S3 CLI + 日报/leader 集成 + 飞书（orchestrator/tools） | 新增 `scripts/project_view.py` CLI（参数/退出码/out/keep/open/no-write/facts）；`scripts/run_report.py` 复用同 facts 生成 10 行摘要/delta + HTML 文件/路径与飞书发送；`scripts/orchestrator_tools.py` 增加 `view` 子命令 + orchestrator AGENTS/TOOLS 更新 + 可选 bridge 附件白名单发送（依赖 BRIDGE-001 S2）；单测与 mock 集成测试；若 BRIDGE-001 S2 未合并，先合 CLI+日报部分，飞书子 PR 记 blocked 等待依赖 | `scripts/project_view.py`、`scripts/run_report.py`、`scripts/orchestrator_tools.py`（新增 view 子命令）、`agents/orchestrator/AGENTS.md`、`TOOLS.md`、可选 `scripts/feishu_bridge.py`（仅附件白名单）、`tests/test_project_view_cli.py`、`tests/test_report_view_integration.py`、`tests/test_orchestrator_view_tool.py` | developer | reviewer | gatekeeper | S1, S2；飞书子切片依赖 `PLAN-BRIDGE-001` S1+S2 | A4（CLI）, A6, A9, A10, A12（集成部分） |
| S4a 测试/验收/证据 | 补齐并固化验收 fixture/快照与离线测试；在干净环境复跑 A1–A11；真实 smoke（平台凭证可用时）与人的 3 次展开主观验收记录；汇总证据到 `evidence/VIEW-001/`（发现测试缺口时由 owner 记录并交由 developer 另提修复 PR，不混入本 PR） | `evidence/VIEW-001/**`、`tests/fixtures/view/**`（验收补充） | gatekeeper | reviewer | gatekeeper | S1–S3 | A1–A11 证据, A12（DoD 证据部分）, A13 |
| S4b 文档/索引/决策回填 | 更新 README（动态视图章节反映最终 CLI/orchestrator 入口与 D1–D3 决定）、CLAUDE.md 索引（新增 `project_view.py`/视图入口）、INDEX.md（如补 meta 项目目录）、DECISIONS.md（ADR-VIEW-001 索引/状态、VIEW-001/D1–D3）、skills/daily-report/SKILL.md（10 行视图/HTML 发送说明）、bridge/README.md（view tool/附件说明）、必要时 FEISHU_SETUP.md；记录 D 决策与批准状态（待 human merge 后回填） | `README.md`、`CLAUDE.md`、`INDEX.md`、`DECISIONS.md`、`skills/daily-report/SKILL.md`、`bridge/README.md`、`docs/FEISHU_SETUP.md`（按需） | planner | reviewer | gatekeeper | S1–S3（内容依赖；S4a 证据可并行补齐） | A12 |

说明：

- S1–S3 尽量串行（`view_model`→`view_render`→CLI/集成）减少文件冲突；`scripts/collect_report_facts.py` 与 `scripts/run_report.py` 分属 S1/S3，无并发写同一文件。
- `projects.yaml` 由 S1 修改一次（含 meta 条目）；S4b 不改该文件（若需调整 glob 由 S1 先行）。
- 每个 PR 的 Test evidence 附本地 `python -m compileall -q scripts tests` + `python -m pytest -q` 输出（team repo CI/agent-review 落地依赖 `PLAN-BRIDGE-001` S3；未落地前仍本地执行并留证）。
- 计划批准后：planner 更新本计划 Status/Approved-in 与 `DECISIONS.md` 状态；developer 按 Slice 起 worktree；gatekeeper 在 `evidence/VIEW-001/` 收证据并出 GATE 报告。

## 10. 风险与缓解

| ID | 风险 | 影响 | 缓解 | Owner |
|---|---|---|---|---|
| RV-01 | 自动派生层级不稳：任务卡/INDEX/PLAN/ADR 文档结构漂移导致解析漏项或错层级 | 视图错误/缺任务 | 宽容解析 + 严格 schema 校验；fixture 保留当前文档真实结构；解析不到标 `❓`/`missing` 不猜测；文档格式变更时测试失败提醒；不新增人工 MAP 文件 | planner / developer |
| RV-02 | 生命周期/冲突误判（如 T-002 ready vs released、meta doc proposed vs PR merged） | 误导决策 | 固定优先级规则表 + 平台优先 + 双值冲突对象 + 单测覆盖（T-001/T-002/PLAN-BRIDGE/PLAN-REVIEW/缺失 GATE 等样例）+ 无平台证据不宣称 done | planner |
| RV-03 | GitHub API 限流/不可用或 token 缺失 | 无法生成视图 | fail-closed 退出码 3，不读旧缓存/不编造；`run_report.py` 用 `--facts` 复用同一次采集；files 上限 100、PR 上限 100；重试/错误信息明确 | developer / gatekeeper |
| RV-04 | Markmap/Node 依赖缺失、版本参数差异或 HTML 非离线（外链 CDN） | HTML 不可用/离线失败 | S2 实测 `markmap-cli` 版本/离线参数并固定；生成后校验无外链 script/link；失败 exit 4 并保留 json/md，调用方回退 10 行文本；core（json/text/md）不依赖 Node | developer / gatekeeper |
| RV-05 | LLM 润色漂移/编造事实或状态 | 错误信息/不可复现 | 默认关闭；仅 title；严格 ID/长度/引用 token 校验；失败拒绝且不部分应用；保留 `original_title`/`source_refs`；状态/链接不由 LLM 写 | planner / developer |
| RV-06 | 飞书文件发送限制/失败（HTML 文件只能下载打开，预览不渲染交互） | leader 看不到完整思维导图 | 文本消息始终携带 ≤10 行关键信息；HTML 作为可下载文件另发；发送失败只记日志不阻塞文本；文档说明用浏览器打开；`feishu_file.py` 复用 | developer |
| RV-07 | 视图过大 / 每层超过 10 行 | 人看不过来 | 默认 fanout=10 + 溢出节点 + depth=2；文本总行 ≤10；`--node`/`--fanout` 手动下钻；验收断言默认渲染每层 ≤10 | planner |
| RV-08 | 链接/锚点失效或路径漂移 | 点击 404/误导 | 本地 `exists` 校验 + INDEX 锚点校验；缺失标 `❓` 进 `link_issues`；GitHub URL 由 repo 配置生成；`--strict-links` 可选失败；不做不可靠网络校验 | developer |
| RV-09 | 密钥/凭证泄露到输出或 HTML | 安全事件 | 白名单字段输出；不读/不打印 `.env` 值；views runtime-only；secret scan 测试；离线 HTML 无外链资源 | developer / me |
| RV-10 | `projects.yaml` 扩展破坏既有脚本/collector | 现有报告/查询/查代号失败 | 新字段全部可选、默认值保持现状；meta 项目 repo==team_repo 时跳过重复抓取；S1/A4 回归测试 collector/lookup/run_report 配置解析 | developer |
| RV-11 | 运行产物误提交为固定 map 文档 | 仓库漂移/违背原则 | `runs/views/` 在 gitignored `runs/` 下；默认 `--out` 不指向 docs；验收检查 `git status` 干净；PR review 检查无 map 文档入库；既有未跟踪 `docs/maps/` 由人决定清理 | planner / me |
| RV-12 | 飞书 @bot 集成依赖 PLAN-BRIDGE-001 S2 未落地 | 排期阻塞/有人想走旧关键词捷径 | CLI + 日报集成独立可交付；飞书子切片显式依赖并在证据记录 blocked；不改 `route_intent`；D2 由人确认默认或选 `/view` 快路径 | leader / planner |
| RV-13 | 性能/延迟（大历史 PR 列表/多次 API） | 命令慢/被限流 | status facts 限 `per_page=100`；per-PR 仅 files+已有 reviews/checks；release commit 解析仅最新 ≤30；`--facts` 复用；超时明确；v1 不做 per-commit 全量文件 | developer |
| RV-14 | 用户把快照当实时状态 | 误判当前状态 | 所有输出显著显示 `as_of`/`HEAD`；文档说明按需生成；不承诺实时刷新；平台不可用 fail-closed | planner |

## 11. 需要人决定的问题（最多 3 条）

| ID | 问题 | 选项 | 默认建议 | 影响 |
|---|---|---|---|---|
| VIEW-001/D1 | 视图结构来源：是否允许额外的人工视图配置？ | **A.** 完全从现有 docs/INDEX/任务卡/PLAN/ADR + 代码/PR 自动派生，不新增固定文档；`projects.yaml` 仅配置路径/glob/展示名（默认）；**B.** 允许可选视图配置/override 文件（人工指定显示名、排序、里程碑映射、自定义节点）随 repo 维护 | **A**：自动派生 + 仅路径级配置；需要人工 override 时另提 ADR/配置段，不引入内容型 MAP 文档 | 决定派生可靠性与维护成本；影响“视图不反向成为事实源”原则的强度 |
| VIEW-001/D2 | 飞书 @bot 视图入口：走 orchestrator/tools 还是 bridge 快路径？ | **A.** 跟随 `PLAN-BRIDGE-001` orchestrator/tools 新增 `view` tool（orchestrator 读问调用，回复 10 行文本 + 可选附件），不改旧关键词路由（默认）；**B.** v1 在 `feishu_bridge.py` 增加确定性快路径 `/view`（显式命令，不堆自然语言关键词），不依赖 BRIDGE-001 S2 | **A**：复用已批准的薄 transport + orchestrator 设计，避免两套入口；代价是飞书部分依赖 BRIDGE-001 S1/S2 先落地（CLI/日报不受影响） | 决定飞书能力上线时间、是否给 transport 加快路径、是否与 BRIDGE 实现重叠 |
| VIEW-001/D3 | 视图产物与日报：是否允许提交固定视图快照到 repo？ | **A.** 全部视图产物 runtime-only 写 `runs/views/`（gitignored）+ 飞书发送 10 行文本/HTML 文件/路径；日报仅引用 ≤10 行确定性摘要/delta（不提交完整 map/HTML/JSON）（默认）；**B.** 允许把 Markmap HTML/MD/JSON 快照提交 repo 归档（如 `docs/reports/...`） | **A**：避免固定 map 文档漂移与仓库膨胀；需要归档时由人手动保存或后续另设政策 | 决定仓库是否出现派生快照文件、是否可能再次漂移、日报提交内容边界 |

## 12. 后续（不在本次范围）

- 交互式 Web 视图/实时刷新/常驻服务（v1 为按需快照 HTML 文件）。
- 更丰富的里程碑/模块/依赖自动推导（如从代码模块图、issue 关联、跨 PR 依赖）。
- `PLAN-BRIDGE-001` S2 完成后扩展 orchestrator `delegate` 到其他只读咨询；飞书交互按钮/多轮会话。
- LLM 短语润色默认开启的评估与质量指标（需先有离线评估集与人工抽检）。
- 长期视图历史对比/趋势（目前 delta 仅对比显式 `--since` 或上一份 view）。
- 若 D2 选 B，后续把 `/view` 迁入 orchestrator/tools 或统一入口。

## 13. 审批与完成定义

- 本文与 `docs/adr/ADR-VIEW-001-dynamic-markmap-view.md` 提交后，通过 GitHub PR review/merge 完成 G1 批准（me 技术取舍 + leader 范围/计划 + `VIEW-001/D1–D3` 决定）；**chat-only 回复不算审批**。批准后 planner 更新 Status/Approved-in 与 `DECISIONS.md`。
- 每个 Slice 完成必须满足 DoD：验收标准有可执行证据（命令 + 输出 + 产物）；本地/CI 测试通过；reviewer must-fix 全部关闭；PR 由人 merge 且 commit SHA 可追溯；证据归档 `evidence/VIEW-001/`；gatekeeper 报告与文档更新；无密钥入库；无固定 map 文档/视图产物提交。
- 任何范围/验收变化回到 G0/G1，由 leader 批准并由 planner 更新本文档与 `DECISIONS.md`。
