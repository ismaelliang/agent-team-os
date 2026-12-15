# REVIEW-VIEW-001-S1 — PLAN-VIEW-001 S1（view model builder + collector 最小扩展）

- Reviewer: reviewer（独立审查）
- Date: 2026-12-15
- Task: REVIEW-VIEW-001-S1
- 结论：**`blocked`**（以下 3 条 must-fix 未关闭前不建议进入 gate；本结论是评审意见，不是 approval）

## 1. 审查范围

- Base: `fe50563`；Head: `c304f70`（分支 `feat/view-001-s1`，含 `b12c49c`、`c304f70`）
- Diff：`git diff --stat fe50563..HEAD` → 40 files changed, 10971 insertions(+), 13 deletions(-)
  - `scripts/view_model.py`（新增，3265 行）
  - `scripts/collect_report_facts.py`（+113 / -13）
  - `projects.yaml`（+26）
  - `tests/test_view_model.py`（新增，576 行）
  - `tests/fixtures/view/**`（新增 35 个文件：fixtures 文档/facts、`projects.yaml`、`expected/qt.view.json`、`expected/team.view.json`）
- 审查依据：`docs/plans/PLAN-VIEW-001.md` §3 / §4.4 / §7 A2/A3/A4/A5/A7 / §8 / §9 S1 行；静态阅读上述代码、测试与 fixtures；并以只读方式对照真实产品 repo `/home/lyc/ai-usage/qt-snapshot-recorder/docs/` 与 team repo 当前文档（用于核对 fixture 保真度与真实输入行为，结论为静态推演）。
- 约束遵守：未运行 `pytest`（按 reviewer 角色约束）；未修改代码；未 commit/push；仅写入本 REVIEW 文件。
- 范围检查：未修改 `docs/plans/**`、`scripts/feishu_bridge.py`、`tests/test_feishu_bridge.py`；未新增 `view_render.py`/`project_view.py`（未越界实现 S2/S3）。git 工作区干净。

## 2. 已核对且未发现缺陷的点（摘要）

- `view.v1` 顶层结构、节点必填字段、`kind/lifecycle/provenance` 枚举、`parent_id/children/order/position.path` 一致性、`sources`/`conflicts`/`missing`/`blockers`、`as_of/head`、`title ≤ 40`：实现与 `validate_view_model()` 基本覆盖（`scripts/view_model.py:3007-3239`），deterministic 序列化 `sort_keys=True`（`:3242-3244`）。
- `collect_report_facts.py`：`pr_summary()` 旧字段保留、只增 `files/files_truncated/body_excerpt`（`:149-179`）；`pr_files_for()` 有 100 条上限与截断标记（`:133-146`）；单 PR files 调用异常会向上冒泡到 `main()` 的 fail-closed `sys.exit`（`:540-553`）；`resolve_release_commit()` GitHub→本地 git 回退、失败 `null + error` 标注（`:198-222`）；meta `repo == team_repo` 时 `collect_team_github(..., primary=github)` 复用不重复抓取（`:279-296`、`:549-551`）；`pr_summary`/`releases` 新增字段不改变旧字段，`lookup_id.py`/`run_report.py` 读取配置的现有字段未变。
- 不泄露 `.env`/token：`view_model.py` 无网络/环境变量/子进程（仅 `json/re/pathlib`）；fixtures 未见 `ghp_`/`github_pat_`/`sk-`/`LARK_APP_SECRET`。
- 不硬编码 fixture 结论：`view_model.py` 未发现对 `T-001/T-002/v0.1.0/PLAN-BRIDGE/...` 的硬编码分支（仅注释）；测试由 fixtures 构造 view 再断言语义 + golden。
- 仅改 S1 文件；fixture/golden 位于 `tests/fixtures/view/**`，未生成 `docs/maps/**` 固定 map 文档。

## 3. 验收覆盖（A2/A3/A4/A5/A7 的 S1 model 部分）

| 验收项 | 状态 | 证据 / 说明 |
|---|---|---|
| A2 T-001 `planning`、provenance `doc`、无业务 PR、blockers D1–D3、A1–A8、S1–S5 依赖（fixture） | **checked** | `tests/test_view_model.py:89-148`；`expected/qt.view.json:1196-1312`、`:1942-2167` |
| A2 T-002 `done` + conflict(`ready` vs `done`) + position 演示模块 + A1–A6（原编号）+ modules + PR #1/#2 + release v0.1.0 + GATE pass + REVIEW blocked→r2 pass-with-issues | **checked** | `tests/test_view_model.py:150-224` |
| A2 真实产品文档上的同等语义 | **unchecked（实际不满足）** | 见 M1：真实 repo 中 `docs/plans/PLAN-001-summary.md` 会抢占 `PLAN-001.md`，T-001 的 PLAN slice 依赖/里程碑/决策丢失 |
| A3 T-002 conflict 对象字段与 evidence（PR#1/REL）；PLAN-BRIDGE conflict doc `proposed/TBD` vs platform `PR #7 merged` | **checked** | `tests/test_view_model.py:162-169`、`:240-247` |
| A3 删 fixture GATE → `missing:["gate"]`，不编造 pass；删 evidence → `missing:["evidence"]` | **checked** | `tests/test_view_model.py:297-321` |
| A3 注入不存在证据路径 → `exists=false` + `link_issues`（及 INDEX anchor 缺失） | **checked** | `tests/test_view_model.py:324-366` |
| A3 真实 GATE 下“不编造 pass” | **unchecked（实际不满足）** | 见 M2：真实 `GATE-T-002.md:94` 的限制说明提到 A5，当前实现会把 `T-002/A5` 标成 `pass`/`fact` |
| A3 collector 失败模拟 → CLI exit 3、无 view 产物 | **unchecked（S3 CLI 范围）** | S1 无 `project_view.py`；collector 现有 fail-closed 未改动 |
| A4 meta work items PLAN-BRIDGE/REVIEW、PR #7/#8 文件匹配 plan 批准、conflict、slices S1–S4/S1–S5 `pending` 与依赖 | **checked** | `tests/test_view_model.py:227-289` |
| A4 真实 team 文档 PLAN-VIEW-001 的 slices（S4a/S4b） | **unchecked（实际不满足）** | 见 S2：`parse_plan_slices` 的 `S\d+\b` 会静默跳过 `S4a`/`S4b`；fixture 未包含 `PLAN-VIEW-001.md` |
| A4 `--project all`、未知 project exit 2 | **unchecked（S3 CLI 范围）** | S1 无 CLI |
| A4 现有 `collect_report_facts.py`/`lookup_id.py`/`run_report.py` 兼容 | **partial** | `tests/test_view_model.py:422-447` 测了扩展 `projects.yaml` 解析、`lookup_id.load_config()`、fixture `product_docs`；`collect_team_github` 复用/非 meta 抓取有单测（`:450-491`）。未覆盖 collector CLI 实际运行、`lookup_id.main()`、`run_report.py` 集成；fixture facts 与 collector 实际输出存在漂移（见 S5） |
| A5 节点必填字段/枚举/唯一 ID/parent-children/order/position/depends_on/sources/provenance/conflicts/missing/blockers/as_of/head、title≤40 | **checked** | `validate_view_model`（`scripts/view_model.py:3007-3239`）+ `tests/test_view_model.py:374-415`（含 3 个 corruption 负例） |
| A5 两次运行字节一致（固定 as_of）、golden snapshot 匹配、`json.loads` 后 `schema_version` | **checked** | `tests/test_view_model.py:374-397`；golden `expected/qt.view.json`、`expected/team.view.json` |
| A5 `--format json` stdout 可被 `json.loads` | **unchecked（S3 CLI 范围）** | S1 无 CLI；仅 `serialize_view_model()` 已测 |
| A7 本地 `sources[].path` 存在性、INDEX 锚点、`exists=false` + `link_issues` + `missing` | **checked（fixture）** | `link_issues == []`（`:146`、`:288`）；负例 `:324-366`；所有本地 fixture 路径存在 |
| A7 GitHub URL 约定（blob/repo/branch 或 facts `html_url`） | **partial** | `LinkChecker.platform` 校验 PR/release URL 前缀（`view_model.py:898-924`），doc URL 由 `github_blob_url` 生成；但目录型 source 会生成 `/blob/` 失效 URL（见 S3）；测试未遍历断言所有 source URL |
| A7 PR #1/#2、v0.1.0、GATE-T-002、evidence 链接存在且可解析 | **checked（fixture）** | `tests/test_view_model.py:189-216` |
| A7 不发起网络请求 | **checked（静态 + 单测）** | `view_model.py` 无网络 import；`collect_team_github` 单测用 `NoNetworkSession`（`:450-468`） |
| A7 `--strict-links` 缺失时 exit 5 | **unchecked（S3 CLI 范围）** | S1 无 CLI |

## 4. must-fix

### M1 真实产品文档中 `PLAN-001-summary.md` 抢占 `PLAN-001.md`，T-001 的 PLAN slices/依赖/里程碑/决策丢失

- 位置：`projects.yaml:19`（`plan_globs: [docs/plans/PLAN-*.md]`）；`scripts/view_model.py:1276-1315`（plan 发现与首个匹配即绑定，`:1296-1300` 按 stem `PLAN-(\d+)` 回退，`:1309-1315` 仅在 `plan_rel is None` 时采用后续 plan）。
- 证据：
  - 真实产品 repo `/home/lyc/ai-usage/qt-snapshot-recorder/docs/plans/` 同时存在 `PLAN-001.md` 与 `PLAN-001-summary.md`；`PLAN-001-summary.md:1-19` 是摘要（无 `Task:` 头、无 slice 表/决策表/里程碑），`docs/INDEX.md:125` 也引用它。
  - `glob_paths()` 对 `root.glob(pat)` 排序（`view_model.py:984-991`）；`"PLAN-001-summary.md"` 在 `"PLAN-001.md"` 前（第 9 个字符 `-` < `.`）。摘要无 `Task:` 头 → `task_path == ""`，`re.search(r"PLAN-(\d+)", p.stem)` 命中 `PLAN-001-summary` → `T-001` 存在 → 设置 `task["plan_rel"] = "docs/plans/PLAN-001-summary.md"`、`plan_slices={}`、`plan_milestones=[]`、`plan_decisions=[]`；随后处理 `PLAN-001.md` 时因 `plan_rel` 已非空被整份跳过（`:1309`）。
  - Fixture `tests/fixtures/view/qt_repo/docs/plans/` 仅含 `PLAN-001.md`（无 summary），因此 `test_view_model.py` 与 golden 全部通过，未暴露该行为；与 PLAN §8.2“fixture 保留当前文档真实结构 / 风险 RV-01”不一致。
- 影响：真实产品视图中 T-001 的 `S1–S5` 只能来自 INDEX（无 `depends_on`、无 `milestone_id`），`T-001/M1–M3` 不出现，PLAN 决策源丢失/错误指向 summary；直接破坏 A2 在真实输入上的语义（“切片依赖符合 PLAN-001 表”），且无任何 `missing` 标记（静默丢失）。
- 建议：修正 plan 选择/合并策略——例如要求 `Task:` 头命中或 stem 严格匹配 `^PLAN-\d+$` 才绑定；或收集所有候选 plan 后优先/合并含 slice 表与 Task 头的文件；默认 glob/逻辑排除 `*-summary.md`。同时把 `PLAN-001-summary.md` 加入 fixture 并断言选中 `PLAN-001.md`、依赖与 M1–M3 仍正确。

### M2 acceptance 状态仅按“A<n> 在 GATE 全文中出现 + 总 verdict”推导，真实 GATE-T-002 会把 A5 误标为 `pass`/`fact`

- 位置：`scripts/view_model.py:2548-2559`。
- 证据：
  - 代码对每个 acceptance 用 `re.search(rf"(?<![A-Za-z0-9])A{num}(?![0-9])", gate_text)` 在整个 GATE 文本中查找编号；只要最新 GATE 总 verdict 为 `pass`（或 `fail`），任意出现即标 `pass`（或 `fail`）+ `provenance=fact` 并附 GATE 来源。
  - 真实产品 `docs/reports/GATE-T-002.md:13` 总结论 `pass`，`:17` 明确写“通过 A1/A2/A3/A4/A6”，表格（`:35-47`）只列 A1/A2/A3/A4/A6；但 `:94` 的“已知限制”写了“- A5 的‘不 push’：…”。当前实现因此会把 `T-002/A5` 标成 `status="pass"`, `provenance="fact"`，并挂 GATE 来源——而 GATE 并未按验收项检查 A5 的 worktree/commit 要求。
  - Fixture `tests/fixtures/view/qt_repo/docs/reports/GATE-T-002.md:1-20` 裁剪掉了真实文档的 §5 限制说明，`tests/test_view_model.py:177-178` 因此断言 A5 为 `pending`/`doc`，测试与真实文档行为相反，掩盖了缺陷。
  - 同类问题：若 GATE 总 verdict 为 `fail`，所有被顺带提到的 A 编号都会变 `fail`（包括单项实际 pass 的项）；反之未检查项的顺带提及会被标 `pass`。
- 影响：违反 PLAN §3.4.5（“明确按 `A<n>` 列出检查结果且判定 pass”）与 §6.5（不伪造/不编造事实）；真实快照会给出错误的验收通过/失败结论，属于证据语义错误。
- 建议：解析 GATE 中明确的逐项结果（表格行 `| A<n> | pass/fail | ...` 或明确的“通过 A1/A2/...”清单/“A<n> pass”行）；仅在明确列为通过/失败时赋值，其余保持 `pending`/`missing`，不要用全文子串出现作为证据。Fixture GATE 应保留真实文档的 §5 A5 行并断言 A5 保持 `pending`（或按明确定义的规则处理）。

### M3 多任务 PR、共享 release/commit 触发 `duplicate node id` 崩溃，多归属策略未定义

- 位置：`scripts/view_model.py:1839-1840`、`:2043-2057`、`:2696-2705`、`:1852-1864`、`:2067-2080`、`:2802-2815`、`:1120-1121`。
- 证据：
  - product：一个 PR 的 `ref_text`（title/body/head）同时含 `T-001` 与 `T-002` 时，会同时 append 到两个 `task["prs"]`（`:1839-1840`）；meta：一个 docs PR 同时改动多个 plan/ADR 文件时会对多个 task 追加同一 PR（`:2043-2050`）或符合多个 alias（`:2053-2057`）。
  - 构造节点时按全局 ID `PR:<repo>#<n>` 在每个 task 的 `g:prs` 下分别 `_add_node`（`:2702-2703`、`:2744-2765`）；第二次 `_add_node` 因 `node_id in self.nodes` 抛 `ValueError("duplicate node id")`（`:1120-1121`），整个 `build()` 失败、不产出视图。
  - release：若 release `matched_tasks` > 1（`:1863-1864`、`:2079-2080`），同一 `REL:<repo>@<tag>` 会在多个 task 下重复建节点（`:2704-2705`，`:2767-2783`）→ 同样崩溃；两个不同 release tag 解析到同一 commit sha 时，`:2802-2815` 会在两个 release 下创建同一 `COMMIT:<repo>@<sha7>` → 同样崩溃（实际仓库常见 pre-release + release 或 alias tag）。
  - fixtures 只有单任务映射与单个 release，未覆盖上述路径；PLAN §3.3 要求单次视图 ID 唯一，§6.5 要求“无法确定归属时不关联并记 missing”。
- 影响：合法平台数据（docs PR 同时更新两份计划、PR 同时提及两个任务、同 commit 多 release）会让视图构建整体失败；且“多归属如何表示”没有实现策略。
- 建议：明确并实现单归属/关联策略：多匹配 PR 要么选定确定性主归属性（其余记录在 `meta`/关联字段，节点只创建一次），要么判定歧义→不归到任何 task、归入 platform 桶并标 `missing`（`ambiguous_task_mapping`）；release/commit 节点按 ID 去重并在唯一 canonical parent 下创建。补多任务 PR、多 plan 文件 PR、同 commit 双 release 的单测。

## 5. should-fix

### S1 `parse_slice_deps` 对无法解析的非空依赖列静默返回 `[]`，不写 `missing`

- 位置：`scripts/view_model.py:351-374`（仅 `:372-373` 在文本含 `S?` 时返回 `["depends_on"]`）。
- 证据：依赖列只要非空且不含可识别的 `S<n>`（例如全角 `Ｓ１`、笔误 `S4a`/`S1O`、或“视情况/S1 待定”等），`deps` 为空但 `missing` 也为空；`parse_plan_slices`（`:588-596`）直接采用该结果。PLAN §3.4.4 要求“解析失败不猜测，置空并记 `missing`”。注释/“本计划批准；D1–D3 决定”等自由文本可能是合法无 slice 依赖，需区分，但当前实现连明显格式错也不报警。
- 影响：依赖关系丢失且视图无 `❓` 提示，slice 依赖图可能静默缺边。
- 建议：明确“无依赖”白名单（`无/N/A/-/并行` 等）与“仍有自由文本”情况；对无法确认的依赖单元标 `missing:["depends_on"]` 并保留 `dep_raw` 以供显示/调试；补格式异常单测。

### S2 真实 team 文档 `PLAN-VIEW-001.md` 的 `S4a`/`S4b` slices 被静默跳过

- 位置：`scripts/view_model.py:561-597`（`:568` 过滤与 `:579` 行匹配均使用 `S(\d+)\b`）。
- 证据：当前 team repo `docs/plans/PLAN-VIEW-001.md:663-664` 的 slice 表行为 `S4a 测试/验收/证据`、`S4b 文档/索引/决策回填`；`S4a` 中 `S4` 后接字母 `a`，`\b` 不成立，两行被跳过且不记 `missing`。Team fixture 只放了 `PLAN-BRIDGE-001.md`、`PLAN-REVIEW-001.md`，未放 `PLAN-VIEW-001.md`（PLAN §8.2 列为可选），因此测试未覆盖真实仓库三份 plan 中的一份；该 plan 的 planning 状态验证也未覆盖。
- 影响：真实 meta 视图（`agent-team-os`）会漏掉 2 个 slice 及其依赖/ID，且没有告警；与“解析失败不猜测、记 missing”不一致。
- 建议：支持 `S\d+[a-z]?` 后缀（ID 规则确认 `PLAN-VIEW-001/S4a` 是否纳入 §3.3，见 Q3），至少对未识别行记 `missing`；补 `PLAN-VIEW-001.md` fixture，按 PLAN §8.2 同时验证未合入/planning 状态。

### S3 目录型本地 source 生成 `/blob/` URL（GitHub 会 404），且 `exists` 仅用 `path.exists()` 不区分文件/目录

- 位置：`scripts/view_model.py:798-802`（`github_blob_url` 恒用 `/blob/`）、`:867-870`（`full.exists()`）、`:2638-2644`（evidence 目录节点 source 为 `docs/evidence/T-002` 目录）、`:724-731` + `:2424-2426`（task Links 提取 `docs/adr/` 后 `rstrip("/")` 成目录）。
- 证据：fixture golden `expected/qt.view.json` 中 `T-002/evidence` 节点来源 URL 为 `.../blob/develop/docs/evidence/T-002`；真实产品 `docs/tasks/T-001-au-recorder.md:74` 的 Links 含 `` `docs/adr/` ``，经 `rstrip("/")` 后 `exists=true` 并生成 `.../blob/develop/docs/adr`。两类目录链接在 GitHub 均需 `/tree/`，`/blob/<dir>` 不可点击；`exists=true` 且不会进入 `link_issues`。
- 影响：违反 A7“来源链接有效、可解析”的目标：视图显示“存在”的链接实际 404；目录被误当作文件 source。
- 建议：对目录 source 使用 `/tree/<branch>/<path>`，或改为指向目录内代表文件/目录页；本地校验对文件类 source 要求 `is_file()`；补目录/任务 Links 测试。

### S4 平台 PR `classification="unknown"`（facts 缺 `files`）被生命周期静默忽略，且可能误报 `platform_value="none"`

- 位置：`scripts/view_model.py:943-950`（`files` 为 None/空 → `unknown`）；`:1893-1896`（`merged_code` 只取 `classification=="code"`）；`:1911-1963`（依赖 `merged_code`/`merged_all` 分支；doc 声称 `done` 且无 code PR 时冲突写 `platform_value="none"`）。
- 证据：旧 facts 或 files 调用缺失字段时，mapped merged PR 可能是 `unknown`：PR 节点只标 `missing:["files"]`（`:2749-2750`），task 生命周期不采信它（`merged_code` 为空），也不会标记 task 级 `missing`；若任务卡写 `done`，会产生 `platform_value:"none"` 的冲突，掩盖“平台已有 merged PR 但 files 未知”的事实。
- 影响：与 §6.5 fail-loud / 不伪造冲突不一致：把“缺数据”当成“平台无记录”。
- 建议：对 mapped merged `unknown` PR 在 task 上记录 `missing:["pr_files"]`（或 `classification`），不要把 `platform_value` 写成 `none`；或在 PR 级别保留 `platform_evidence` 仅标记不确定。补缺 `files` facts 单测。

### S5 fixture facts 与扩展后 collector 的实际输出不一致（`team_head`、`team_github`）

- 位置：`scripts/collect_report_facts.py:565-593`（facts 无 `team_head` 字段）、`:279-296`（meta 复用 primary 返回完整 `merged_prs/open_prs` 列表）；`scripts/view_model.py:1053`；`tests/fixtures/view/qt_status.facts.json:204-207,216`；`tests/fixtures/view/team_status.facts.json:267-274,283`。
- 证据：
  - collector 从未写入 `team_head`，真实 product 项目的 `facts` 无该键 → `view_model.py:1053` 对 product（`repo != team_repo`）得到 `meta.team_head = None`；而 PLAN §3.1 顶层示例为 `"team_head": "main@ddb4980"`，两个 fixture 手动加入了 `team_head`（`:216`、`:283`），使测试/golden 与真实运行不一致；`validate_view_model()` 也未校验 `team_head`（`:3024-3029`）。
  - meta 的 `collect_team_github(..., primary=github)` 会返回 `primary["merged_prs"]/["open_prs"]` 全量 9 条完整对象，但 `team_status.facts.json:267-274` 只有 3 条 `{number:...}` 精简项；与 `tests/test_view_model.py:450-468` 断言的复用行为不一致。当前 `view_model` 不读取 `team_github`，所以 golden 不受影响，但 fixture 不再代表 collector 输出（PLAN §8.2“字段与 collector 扩展后一致”）。
- 影响：真实运行与 golden 契约漂移；后续 S3/渲染/审计若读取 `team_head`/`team_github` 会踩坑；`team_head=null` 没有 `missing` 标记。
- 建议：在 collector 最小扩展中采集 team repo `branch@sha`（或明确将 `team_head` 标为可选并写 `missing` + 校验器类型检查）；同步更新 fixture 的 `team_github` 为 collector 复用 shape（或明确 fixture 裁剪规则）；补一条将 collector 输出喂给 `build_view_model` 的契约测试。

### S6 测试覆盖不足：生命周期规则表多数分支与 A7 全局 URL 断言未覆盖；A5 的 `-k` 选不到 schema 负例

- 位置：`tests/test_view_model.py:89-415`（只覆盖 rule 1 done+release、rule 4 planning、meta approved ready、missing gate/evidence、链接负例与 golden）；`:400-415`（函数名 `test_validate_view_model_reports_corruption` 不含 `schema`/`deterministic`/`snapshot`）。
- 证据：PLAN §8.1 要求 `test_view_model.py` 覆盖 PR→任务映射（引用/文件/doc_only vs code）、release→PR 映射、生命周期规则表与冲突、meta 批准规则；当前未测：
  - rule 2（merged code PR 无 release）、3a/3b/3c（open PR + gate/review/checks 各分支）、doc `doing/review/gate` 缺 `platform_evidence`、doc `done` 无平台合并的冲突；
  - meta：doc 声称 approved 但无 merged PR、open design PR、实现 PR open/merged、ADR-only PR、PR #7 的 `files_truncated`/无 `files`；
  - product slice 引用 PR 映射、release 仅靠 tag/name 引用映射；
  - A7：遍历所有节点断言 `sources[].url` 符合 repo/branch 模式且本地 source 存在；`A5` 命令 `pytest ... -k "schema or deterministic or snapshot"` 在当前 S1 只会选到 determinism 测试，corruption 用例被 deselect。
- 影响：关键生命周期分支回归无保护；A5/A7 验收命令与测试命名不完全对齐。
- 建议：补表驱动生命周期/映射单测与全量 source URL 断言；重命名/新增带 `schema` 的测试以匹配 A5 命令；将真实文档回归（PLAN-001-summary/GATE A5/PLAN-VIEW S4a）纳入 fixture 驱动测试。

### S7 fixture 文档相对于真实文档做了会掩盖缺陷的裁剪

- 位置：`tests/fixtures/view/qt_repo/docs/reports/GATE-T-002.md:1-20`（删去真实 `GATE-T-002.md:94` 的 A5 行）、`tests/fixtures/view/qt_repo/docs/plans/`（缺 `PLAN-001-summary.md`）、`tests/fixtures/view/team_repo/docs/plans/`（缺 `PLAN-VIEW-001.md`）。
- 证据：上述三处分别直接导致 M2、M1、S2 的缺陷在 fixture 测试中不可见；PLAN §8.2 以真实文档结构为准（“保留关键结构”），§10 RV-01 依赖 fixture 及时发现文档格式变化。
- 影响：fixture 变成“只验证实现已处理的结构”，真实 smoke 前缺陷不可见。
- 建议：在 fixture 中保留这些真实结构（可裁剪正文但保留关键表格/标题/限制行），或建立从真实 docs 裁剪的明确规则并由测试断言关键结构存在。

## 6. nit

- N1 `.gitignore:15` 的 `*.jsonl` 匹配 `tests/fixtures/view/qt_repo/tests/fixtures/au_500ms.jsonl`，该 fixture 是以 force-add 方式入库的（`git check-ignore --no-index -v` 命中 `.gitignore:15:*.jsonl`）。已跟踪文件可正常更新，但后续新增/重建 `.jsonl` fixture 会被静默忽略；建议加 `!tests/fixtures/view/**/*.jsonl` 或改用不被忽略的扩展名。
- N2 `meta.generated_at` 被直接赋值为 `as_of`（`scripts/view_model.py:2969-2971`）；PLAN §3.1 示例与 §4.8 说明 `generated_at` 是生成时刻（测试可固定）。建议接受显式参数或注明测试/回放模式固定值，避免真实 CLI 输出语义混淆。
- N3 风险节点按 `(num, id)` 排序（`scripts/view_model.py:1711`），PLAN §3.6 写“risk `R<n>` 表内顺序”；当前 R-001..R-008 连续无差异，若 RISKS.md 表顺序非数字序会出现与文档顺序不一致。
- N4 slice 的 open code PR 一律映射为 `lifecycle="review"/status="pr_open"`（`scripts/view_model.py:1868-1880`），未复用任务级 3b（review blocked/checks 失败 → doing）；若 slice PR 处于 blocked 状态会显示 review。建议与任务规则对齐或明确 slice 规则。
- N5 代码质量：`view_model.py` 3265 行单文件承担解析/映射/节点/校验，模块边界符合 PLAN §4.3，但 `_map_product_platform` 与 `_map_meta_platform` 的 release/slice 状态逻辑、`_compute_product_task_state`/`_compute_meta_task_state` 的 3a–3c 有重复；`self.pending_summary`（`:1097`）与 `_add_missing`（`:1184-1187`）未被使用；`index_data["adrs"]` 解析后未使用。建议提取共享 helper、清理死代码，降低后续 S2/S3 修改回归风险。
- N6 module source 的 `type` 对 `src/**` 使用 `"doc"`（`scripts/view_model.py:2684-2689`），语义上源码/测试不应标 `doc`（可用 `test`/预留类型或 `url`）；`validate_view_model` 未校验 `source.exists` 必须是 bool（`check_links=False` 时为 `None`）也不校验 URL 形状（`:3178-3197`）。

## 7. questions

- Q1 平台不可用边界：当 `facts.get("github")` 缺失/为 null 时，`ViewBuilder` 目前不报错，而是生成 `platform_status="unavailable"` 的 doc 视图（`scripts/view_model.py:1064-1069, 2910`），任务节点也不会统一标 `platform_evidence`；PLAN §3.5 要求平台不可用 fail-closed（CLI exit 3、不生成 view）。请确认：是否由 S3 CLI 独占此检查，还是 `build_view_model` 在非 replay 模式下也应拒绝构建（或给所有 task 标 missing）？
- Q2 多归属策略（对应 M3）：一个 PR/release 同时匹配多个任务/计划时，预期是“确定性主归属 + 关联记录”还是“无法确定归属 → 不关联、归入 platform 并记 missing”？需 planner/me 确认规则后再固化实现与测试。
- Q3 `S4a`/`S4b` 这类带字母后缀的 slice 是否纳入 PLAN §3.3 的稳定 ID 规则（如 `PLAN-VIEW-001/S4a`）？这决定 S2 的修复方式与 `PLAN-VIEW-001` fixture 的期望。
- Q4 测试/CI 证据：本分支没有附本地测试输出或 CI 结果（team repo 当前无 `.github/workflows`，见 PLAN §2.1），reviewer 按角色未运行 `pytest`；请在进入 gate 前由 gatekeeper 在干净环境执行 `python -m pytest tests/test_view_model.py -q`（及真实 docs smoke：`qt-snapshot-recorder`、`agent-team-os`），并把输出写入 `evidence/VIEW-001/`。另请确认 fixture 是否应改为保留真实 `GATE-T-002.md:94`、`PLAN-001-summary.md`、`PLAN-VIEW-001.md` 结构（见 S7）。

## 8. 结论

**`blocked`**

- must-fix 3 条（M1、M2、M3）必须在进入 gate 前关闭：
  1. M1：真实产品 repo 的 `PLAN-001-summary.md` 抢占 `PLAN-001.md`，T-001 的 slice 依赖/里程碑/决策在真实输入上丢失（fixture 未覆盖）。
  2. M2：真实 `GATE-T-002.md` 会把未检查的 `A5` 误标为 `pass`/`fact`（fixture 裁剪掩盖）。
  3. M3：多任务 PR / 共享 release·commit 触发 `duplicate node id` 崩溃，多归属策略未实现。
- should-fix 7 条（S1–S7）、nit 6 条（N1–N6）、questions 4 条（Q1–Q4）；建议一并修复 S1–S4、S5 并补齐真实文档 fixture 回归。
- 本结论是独立评审意见，不是 approval；最终审批/合入由人完成。
