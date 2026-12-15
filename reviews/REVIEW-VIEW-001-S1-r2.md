# REVIEW-VIEW-001-S1-r2 — PLAN-VIEW-001 S1 第 2 轮复审

- Reviewer: reviewer（独立审查）
- Date: 2026-12-15
- Task: REVIEW-VIEW-001-S1（第 2 轮）
- 复审对象：base `fe50563` .. head `79d5a46`（分支 `feat/view-001-s1`；前序 `b12c49c`、`c304f70`，修复 commit `79d5a46`）
- 结论：**`pass-with-issues`**（上一轮 must-fix M1–M3 均已关闭；无新 must-fix；2 条 should-fix、4 条 nit、2 条 question；**本结论是评审意见，不是 approval**）

## 1. 审查范围

- Base: `fe50563`；Head: `79d5a46`
- 全量 diff：`git diff --stat fe50563..HEAD` → 43 files changed, 13341 insertions(+), 13 deletions(-)
- 修复 commit：`git show --stat 79d5a46` → 11 files changed, 2601 insertions(+), 231 deletions(-)
  - `scripts/view_model.py`（+745/-? 重写式修复）
  - `scripts/collect_report_facts.py`（+10：`collect_team_head` 与 `team_head` 字段）
  - `.gitignore`（+1：`!tests/fixtures/view/**/*.jsonl`）
  - `tests/test_view_model.py`（+1106 行，现 1676 行）
  - fixtures：`PLAN-001-summary.md`、`GATE-T-002.md` A5 限制行、`T-001-au-recorder.md`（`docs/adr/` 目录链接）、`PLAN-VIEW-001.md`（team fixture）、`team_status.facts.json`、`expected/qt.view.json`、`expected/team.view.json`
- 审查输入：`reviews/REVIEW-VIEW-001-S1.md`（上一轮）、`docs/plans/PLAN-VIEW-001.md`、全量 diff 与修复 commit diff、当前 `scripts/view_model.py`、`scripts/collect_report_facts.py`、`tests/test_view_model.py`、fixtures/golden；并对照真实产品 repo `docs/plans/PLAN-001.md`/`PLAN-001-summary.md`、`docs/reports/GATE-T-002.md`、`docs/tasks/T-001-au-recorder.md` 与真实 team 文档 `docs/plans/PLAN-BRIDGE-001.md`、`PLAN-REVIEW-001.md`、`PLAN-VIEW-001.md`（静态对照）。
- 约束遵守：未运行 `pytest`（reviewer 角色约束）；未修改代码/其他文件；未 commit/push；仅新建本 REVIEW 文件（上一轮 REVIEW 未改动）。
- 范围检查：`git diff --name-only fe50563..HEAD` 仅包含 S1 范围内的文件（`scripts/view_model.py`、`scripts/collect_report_facts.py`、`projects.yaml`、`.gitignore`、`tests/test_view_model.py`、`tests/fixtures/view/**`）；未改 `docs/plans/**`、未新增 `view_render.py`/`project_view.py`/`run_report.py` 修改（未越界实现 S2/S3）。

## 2. 上一轮 must-fix M1–M3 关闭核对

### M1 `PLAN-001-summary.md` 抢占主 PLAN — **已关闭**

- 修复方式（非测试绕过）：
  - 新增 `is_summary_plan()`（`scripts/view_model.py:1150-1153`），对 `-summary`/`-摘要` 后缀的 stem 明确排除；产品 plan 发现（`:1456-1463`）与 meta work item 发现（`:1645-1650`）均过滤 summary。
  - 产品 plan 绑定改为候选评分（`:1456-1504`）：`Task:` 头精确匹配 100 分 > stem `PLAN-<n>` 精确匹配 60 分 > 头部提及任务 ID 30 分，含 slice 表 +5、含 Task 字段 +2；并列时按 rel 字典序；每个 task 选最高分。summary 既被排除也拿不到高分。
  - 真实文档核对：`PLAN-001.md` 头部有 `Task: \`docs/tasks/T-001-au-recorder.md\``，得分 100+2+5；`PLAN-001-summary.md` 无 `Task:`、无 slice 表/决策/里程碑，且被 `is_summary_plan` 排除。真实产品 docs 会选中 `PLAN-001.md`。
- Fixture/测试：`tests/fixtures/view/qt_repo/docs/plans/PLAN-001-summary.md` 保留真实 19 行摘要；`test_qt_plan_summary_does_not_shadow_main_plan`（`tests/test_view_model.py:710-737`）断言只绑定 `PLAN-001.md`、summary 不出现在序列化结果中、T-001 的 S1–S5 依赖/里程碑 M1–M3/D1–D3 正确。Golden 中无 `PLAN-001-summary`；T-001 slices/milestones 已核对（golden：`T-001/S1..S5`、`T-001/M1..M3`、`T-001/D1..D3`、`T-001/A1..A8`）。

### M2 GATE 验收按“全文提及”误标 A5 — **已关闭**

- 修复方式（非测试绕过）：
  - 新增 `parse_gate_item_results()`（`scripts/view_model.py:308-365`）：只接受①显式结果行（`通过 A1/...`、`未通过 A4`、`A4 失败` 等，忽略纯提及）与②markdown 表格中首列严格为 `A<n>` 且结果单元格为 `pass`/`fail` 的行。
  - Acceptance 节点改为 `results.get(num)` 判定（`scripts/view_model.py:2798-2811`）；只有显式 `pass`/`fail` 才给 `provenance="fact"` 并挂 GATE source，否则保持 `pending`/`doc`。
  - 真实 `GATE-T-002.md` 核对：`GATE-T-002.md:17` 的 `通过 A1/A2/A3/A4/A6` 命中 → 仅 A1/A2/A3/A4/A6 pass；`:94`（fixture 对应 `:24`）的 `A5 的“不 push”` 行不命中任何显式结果；真实 §2 表格首列是 `A2 安装` 等而非 `A<n>`，不会误入表格分支。A5 保持 `pending`/`doc`。
- Fixture/测试：fixture `GATE-T-002.md:12` 保留 `通过 A1/A2/A3/A4/A6`，`:14-20` 为显式结果表，`:24` 保留 A5 限制行；`test_gate_acceptance_parses_explicit_results_not_mentions`（`tests/test_view_model.py:740-787`）断言 A5 pending/doc 且仅 doc source，并覆盖 fail GATE 下显式行优先、提及忽略。Golden 中 `T-002/A5` 为 `pending`/`doc`（仅 doc source），A1/A2/A3/A4/A6 为 `pass`/`fact`。

### M3 多任务/多计划/多 release 重复节点崩溃与归属策略 — **已关闭**

- 修复方式（策略一致：歧义→不关联、归 platform、标 `missing`）：
  - 产品 PR：同时命中多个 task 时 `ambiguous_tasks=matched`、`matched_tasks=[]` 并 `continue`，不再 append 到任何 task 或 slice（`scripts/view_model.py:2065-2069`）。
  - meta PR：`file_tasks`（plan/ADR 文件）/`ref_tasks`（code PR 别名引用）取并集，>1 即歧义、不挂任何 task（`scripts/view_model.py:2295-2301`）；同一 plan 的 PLAN+ADR 文件仍合并为同一 task（`doc_files = [plan_rel] + adr_rels`，`:2286-2289`；测试 PR #7）。
  - release：提交匹配或 tag/name 匹配 >1 task 即歧义（`:2094-2097`、`:2339-2342`）。
  - 节点创建兜底：PR/release 节点若已存在则复用并补充 missing（`:3008-3015`、`:3040-3045`）；同 commit 多 release 由 `commit_canonical_owner` 保证 `COMMIT:<repo>@<sha7>` 只创建一次（`:2019-2025`、`:3080-3109`）。
  - 歧义 PR/release 未进入任何 task 的 prs/releases，因此出现在 platform 桶，节点 `missing` 含 `ambiguous_task_mapping`，`sources[].meta.ambiguous_tasks` 记录候选（`:2988-2989`、`:3066-3067`、`_create_platform_bucket:3176-3207`）。
- 测试：`test_multi_task_pr_is_ambiguous_not_crashing`（`:790-815`）、`test_meta_multi_plan_pr_ambiguous_and_same_plan_plan_adr_maps`（`:818-857`）、`test_duplicate_release_commit_and_ambiguous_release_dedup`（`:860-907`）覆盖三类场景及同 plan PLAN+ADR 保留映射；golden 与 build 校验一致。

## 3. 上一轮 S1–S7 / N1–N6 / Q1–Q4 处理核对

| 项 | 处理状态 | 证据 / 备注 |
|---|---|---|
| S1 `parse_slice_deps` 静默丢依赖 | **已修（有 1 条残留，见 F1）** | `scripts/view_model.py:431-505`：显式无依赖白名单、不确定词 `待定/视情况/?` 返回 missing、残余 `S<digit>` 标 `missing:["depends_on"]`、保留 `dep_raw`；测试 `:910-961`。 |
| S2 `S4a`/`S4b` 静默跳过 | **已关闭** | `slice_key_sort`（`:423-428`）、`parse_plan_slices` 支持 `S\d+[a-z]?`（`:683-727`）、`parse_index` slices 支持后缀（`:582-600`）、milestone slice_refs 正则支持后缀（`:1584`、`:1732`）；fixture `PLAN-VIEW-001.md` 保留 S4a/S4b 与依赖；测试 `:964-1015` 断言 5 个 slice/依赖/planning/blockers；golden 含 `PLAN-VIEW-001` 全部 slice。 |
| S3 目录 source `/blob/` URL 与 exists 不区分文件/目录 | **已关闭** | `github_source_url()` 按 `is_dir` 生成 `/tree/`（`:929-936`）；`LinkChecker.doc()` 支持尾部 `/`、显式 `is_dir`、本地 `is_dir()` 自动判断，并分别以 `is_dir()`/`is_file()` 校验（`:986-1052`）；evidence 目录显式 `is_dir=True`（`:2890-2897`）；task Links 保留尾部 `/`（`:852-862`、`:2680-2682`）；validator 校验本地 URL 为 `blob/` 或 `tree/`（`:3498-3502`）。测试 `:1018-1069`。Golden T-001 `docs/adr` 与 T-002 evidence 已为 `/tree/`。 |
| S4 `classification=unknown` 被静默忽略/误报 `none` | **已关闭** | mapped PR unknown 时 task 记 `missing:["pr_files"]`（`:2127-2129`、`:2373-2374`）；doc `done` + merged unknown 时 conflict 为 `platform_value="merged:files_unknown"` 并带 PR evidence（`:2183-2196`）；PR 节点标记 `files` missing（`:3004-3005`）。测试 `:1072-1124` 覆盖产品与 meta。 |
| S5 fixture facts 与 collector 输出漂移（`team_head`/`team_github`） | **已关闭** | collector 新增 `collect_team_head()` 并写入 `team_head`（`scripts/collect_report_facts.py:304-312`、`:590`）；`view_model` 读取并处理缺失（`scripts/view_model.py:1223-1230`、meta.missing `:3251-3257`、validator 校验 team_head/meta.missing `:3303-3329`）；`team_status.facts.json` 的 `team_github` 已扩为 collector 复用 shape（9 条完整 PR 对象），qt/team facts 均含 `team_head`；测试 `:1145-1174`、`:1579-1676`（含 collector `main()` 离线 mock 输出与 fixture key-set 对齐并喂给 builder）。 |
| S6 测试覆盖不足 / A5 `-k` 不匹配 | **已关闭** | 新增生命周期规则 2/3a/3b/3c、doc `doing/review/gate/done/blocked/unknown`、meta 规则、release tag/name 映射、全量 source URL/本地存在断言、schema 负例等（`tests/test_view_model.py:1177-1676`）；corruption 测试重命名为 `test_schema_validation_reports_corruption`（`:483`），与 A5 `-k "schema or deterministic or snapshot"` 对齐（`:458` 为 snapshot/determinism）。 |
| S7 fixture 裁剪掩盖缺陷 | **已关闭（2 条 fixture 保真 nit，见 F3/F4）** | 新增 `PLAN-001-summary.md`、GATE A5 限制行、`PLAN-VIEW-001.md` fixture、T-001 `docs/adr/` 链接；测试 `test_fixtures_preserve_real_document_structures`（`:692-707`）。 |
| N1 `.gitignore` 忽略 jsonl fixture | **已关闭** | `.gitignore:16` 新增 `!tests/fixtures/view/**/*.jsonl`。 |
| N2 `meta.generated_at` 语义 | **已关闭** | `build_view_model(..., generated_at=...)` 显式参数（`:1212-1218`、`:3249`），默认说明固定为 `as_of`；测试 `:1162-1174`。 |
| N3 risk 节点顺序 | **已关闭** | 保留 RISKS.md 表顺序（`order` 字段 `:1881-1911`、`:1933-1946`，sort_key `:2636`）；测试 `:1564-1576`。 |
| N4 slice open PR checks 失败规则 | **已关闭** | `_update_slice_states()` 对 open code PR 有 failing checks 置 `doing/fixing_must_fix`（`:2033-2050`）；测试 `:1278-1296`、`:1442-1450`。 |
| N5 死代码/重复 | **已关闭** | 删除 `pending_summary`、`_add_missing`、`index_data["adrs"]` 解析；共享 `_update_slice_states()`。 |
| N6 module source type / validator 类型与 URL 校验 | **已关闭** | module source 非 tests 改为 `type="url"`（`:2941`），tests 保持 `test`；validator 校验 `exists` 为 bool（或 None）、URL 为 GitHub URL、repo 匹配、本地 URL 为 blob/tree（`:3487-3502`）；测试 `:269-270`、`:1517-1550`。 |
| Q1 平台不可用 fail-closed | **已关闭（S3 需映射退出码 3；见 F5）** | 新增 `PlatformUnavailableError`（`:28-29`），`facts.github` 缺失/非法时 `__init__` 直接 raise（`:1239-1246`）；测试 `:1127-1142`。 |
| Q2 多归属策略 | **已关闭（与建议一致）** | 歧义不关联、归 platform、标 `missing:["ambiguous_task_mapping"]`（见 §2 M3）；测试已覆盖。 |
| Q3 `S4a`/`S4b` 稳定 ID | **已关闭** | 采用 `S<n>[a-z]?` 后缀规则，ID `<task>/S4a`；fixture 与测试固化（`:983-1014`）。 |
| Q4 测试/真实 smoke 证据 | **待 gatekeeper** | 分支仍无 pytest 输出/CI 记录；reviewer 按角色未运行 pytest。进入 gate 前需 gatekeeper 在干净环境跑 `python -m pytest tests/test_view_model.py -q`（及后续 S2 测试）并做真实 docs smoke（qt/agent-team-os），写入 `evidence/VIEW-001/`。 |

## 4. 新发现问题

### must-fix

无。

### should-fix

#### F1 `parse_slice_deps` 回归：显式“无依赖”单元格若含括号说明中的 `S<n>` 引用，会被解析成依赖

- 位置：`scripts/view_model.py:446-505`（尤其 token 提取 `:481-491` 在无依赖判定 `:496-499` 之前；`:431-443` 的 `_dep_text_is_no_dependency` 仅在 `deps` 为空时调用）。
- 证据（静态推演）：旧实现开头有 `if not text or text.startswith("无"): return [], []`；修复后该早退被移除。对单元格 `无（与 S1/S2 文件不重叠）`：
  1. `；` 切分后整段保留（无“并行”）；
  2. 区间正则不匹配 `S1/S2`，token 正则 `S(\d+)([a-z]?)(?![A-Za-z0-9])` 分别匹配 `S1`、`S2` → `deps={"1","2"}`；
  3. `deps` 非空，不再调用 `_dep_text_is_no_dependency()` → 返回 `(["T-xxx/S1","T-xxx/S2"], [])`，既无依赖边错误也无 `missing`。
  - 同理 `无依赖（不依赖 S1/S2）` 会得到错误依赖。
- 为什么不是当前阻断：当前真实文档与 fixture 的同类单元格恰好受保护——`PLAN-BRIDGE-001.md:527` 的 `无（与 S1/S2 文件不重叠，可并行 worktree）` 含“并行”被 `:466-469` 整段丢弃；`PLAN-VIEW-001.md:660` 的 `无（G1 批准后）` 不含 `S` 数字；`PLAN-REVIEW-001.md:596-600` 已核对。golden 中所有 slice 依赖/`missing` 均正确。
- 影响：符合 RV-01（文档结构漂移）的轻微措辞变化（去掉“可并行”或改写为 `无依赖（不依赖 S1/S2）`）就会产生静默错误依赖边，违背 PLAN §3.4.4“解析失败不猜测”。
- 建议：在 token 提取前先识别显式无依赖前缀（如 `^无(依赖)?($|[\s（(])` 或 `_dep_text_is_no_dependency` 的前缀规则），命中即返回 `[], []`（或保留对 `S<n>` 的缺失标记）；同时收紧 `_dep_text_is_no_dependency` 中“任意位置出现 `并行`/`批准` 即无依赖”的宽规则，避免 `S1O 并行` 被静默吞掉；为 `无（与 S1/S2 文件不重叠）`、`无依赖（不依赖 S1/S2）` 加回归测试。

#### F2 `parse_gate_item_results` 表格回退扫描任意单元格，可能把非结果单元格里的 `pass` 当成显式结果；中文结果词未识别

- 位置：`scripts/view_model.py:355-364`（结果列解析失败时回退遍历 `row[1:]`）、`:300-305`（`_parse_acceptance_result_token` 仅识别前缀 `pass`/`fail`，且 `failed` 因 lookahead `(?![A-Za-z0-9-])` 不匹配；中文 `通过/未通过/失败` 不识别）。
- 证据（静态推演）：
  - `| A5 | 未检查 | pass 条件待验证 |`（表头含 `结果`）：结果列 `未检查` 解析为 `None` → 回退扫描 `row[1:]` 命中 `pass 条件待验证`（`pass` 后为空格，满足 lookahead）→ 返回 `{5: "pass"}`；随后 `T-002/A5` 会被标为 `status="pass"`/`provenance="fact"` 并挂 GATE 来源——正是 M2 要避免的“非显式结果被当显式 pass”。
  - `| A1 | 通过 |` → `通过` 不被识别；若同一行其它单元格无 `pass/fail`，A1 保持 `pending`（保守但不满足“显式逐项通过”）。
- 为什么不是当前阻断：真实 `GATE-T-002.md` 无首列 `A<n>` 的表格行（§2 表首列为 `A2 安装` 等），其逐项结果来自 `:17` 的 `通过 A1/A2/A3/A4/A6` 文本行；fixture 表格结果列为英文 `pass`。两者均不受影响，golden A5 为 pending。
- 建议：仅在识别到结果列时读取该列并对单元格做严格匹配（`pass|fail|通过|未通过|failed` 等完整 token，而非前缀扫描其它列）；无结果列的表只接受首列 `A<n>` 后紧随的结果单元格或明确的 `A<n> pass/fail` 形式；补“非结果列含 `pass` 字样”“中文结果词”的用例。

### nit

- **F3（fixture 保真）** `tests/fixtures/view/qt_repo/docs/reports/GATE-T-002.md:14-20` 的逐项结果表仍是合成的 `| A1 | pass |` 形式，而真实 `qt-snapshot-recorder/docs/reports/GATE-T-002.md` §2 表格首列是检查项名（如 `A2 安装`、`A1 全量测试`），真实逐项结果实际来自 `:17` 的 `通过 A1/...` 文本行（fixture `:12` 已保留）。因此真实文档路径由文本行覆盖，表格分支仅由合成表覆盖；可考虑在 fixture 中同时保留真实 §2 表头/行形态（或注明裁剪规则），避免后续解析器改动只对合成表成立。
- **F4（fixture 保真）** `tests/fixtures/view/team_repo/docs/plans/PLAN-REVIEW-001.md:22-26` 的 slice 首列无加粗，真实 `agent-team-os/docs/plans/PLAN-REVIEW-001.md:596-600` 为 `| **S1 ...** |`；`parse_plan_slices` 的检测 regex 允许 `\*{0,2}` 且 `raw = .strip("*")` 可处理加粗，行为一致，仅属 fixture 结构保真 nit。
- **F5（死分支）** Q1 改为 `PlatformUnavailableError` 后 `platform_status="unavailable"` 不再由 `ViewBuilder` 产生（`scripts/view_model.py:1239-1246` 已提前 raise），但 `_create_platform_bucket():3188` 仍保留 unavailable 分支、`validate_view_model():3324` 仍允许 `"unavailable"`。可保留为 S3 扩展点，但建议注释说明或清理，避免后续误以为存在 doc-only 视图路径。
- **F6（canonical commit 归属）** `commit_canonical_owner` 在全部 releases（含 ambiguous/未映射 release）上按 `(published_at, tag)` 取第一个（`scripts/view_model.py:2019-2025`）。若一个 ambiguous platform release 排序早于一个 task-mapped release 且共享同一 `commit_sha`，`COMMIT` 节点会挂到 platform release 下（`:3082`），任务 release 下没有 commit 子节点。无崩溃/重复、结果确定；可考虑优先在已映射 releases 中选 canonical owner，或把该策略写进注释。

### questions

- **Q-r2-1**（对应 F1）：请确认依赖单元格语义——以 `无`/`无依赖` 开头但括号内解释提到 `S<n>`（如 `无（与 S1/S2 文件不重叠）`）是否应一律视为“无依赖”？若是，按 F1 修复并在测试中固化；若存在“无依赖但列出参考 slice”之外的合法写法，请给出格式约定。
- **Q-r2-2**（延续 Q4）：分支仍无本地测试输出/CI 结果（team repo 尚无 workflows）；reviewer 静态核对未发现阻断性缺陷，但请在 gate 前由 gatekeeper 在干净环境执行 `python -m pytest tests/test_view_model.py -q`（当前 S1 唯一测试文件）并对真实 `qt-snapshot-recorder`（含 `PLAN-001-summary.md`、真实 `GATE-T-002.md` 限制行）与 `agent-team-os`（当前三份 PLAN）做真实 docs smoke，将命令输出与 view 摘要写入 `evidence/VIEW-001/`。

## 5. 验收覆盖（A2/A3/A4/A5/A7 的 S1 model 部分）

| 验收项 | 状态 | 证据 / 说明 |
|---|---|---|
| A2 T-001 `planning`/`doc`/无业务 PR/blockers D1–D3/A1–A8/S1–S5 依赖与 M1–M3；T-002 `done`+conflict+modules+PR#1/#2+release+evidence | **checked（fixture + 真实文档静态核对）** | `tests/test_view_model.py:170-307`、`:710-737`；golden `expected/qt.view.json`（T-001 slices/deps/milestones/decisions、T-002 A5 pending）；真实 `PLAN-001.md`/`PLAN-001-summary.md` 选择逻辑静态核对通过。真实 smoke 待 gatekeeper（Q-r2-2）。 |
| A2 真实产品文档不丢 PLAN slices/依赖/里程碑/决策（M1） | **checked（fixture/静态）** | `is_summary_plan` + 评分绑定（`scripts/view_model.py:1150-1153`、`:1456-1504`）；fixture 含 summary 且测试断言主 plan 胜出；真实文档头部/表格核对无误。 |
| A3 T-002 conflict 字段/evidence；PLAN-BRIDGE conflict；删 GATE/evidence → missing；不存在路径/锚点 → `exists=false`+`link_issues`；GATE `fail` 逐项结果不波及未列项 | **checked** | `tests/test_view_model.py:231-307`、`:380-449`、`:740-787`、`:1352-1374`；M2 显式结果解析已核对真实 GATE 与 fixture。残留 F2 为表格边缘路径（非当前文档）。 |
| A4 meta work items PLAN-BRIDGE/REVIEW/VIEW、PR #7/#8 文件批准、ADR-only、slices S1–S4/S1–S5 与 S4a/S4b、歧义多 plan、同 plan PLAN+ADR、planning 状态与 blockers | **checked** | `tests/test_view_model.py:310-372`、`:818-907`、`:964-1015`、`:1377-1514`、`:1552-1561`；fixture `team_repo/docs/plans/PLAN-VIEW-001.md` 与 golden。 |
| A4 配置/collector 兼容 | **checked（model/配置部分）** | `tests/test_view_model.py:530-685`、`:1579-1676`；collector `team_head` 产出、meta 复用 team GitHub、fixture key-set/形状对齐；CLI `--project all`/exit 2 属 S3 范围未检查。 |
| A5 节点必填字段/枚举/唯一 ID/parent-children/order/position/depends_on/sources/provenance/conflicts/missing/blockers/as_of/head、title≤40、确定性、golden、schema | **checked** | `scripts/view_model.py:3286-3557`（新增 team_head/generated_at/source exists/URL 形状校验）；`tests/test_view_model.py:457-522`；测试名匹配 `-k "schema or deterministic or snapshot"`；golden 两项目已更新并由 `test_deterministic_serialization_and_golden_snapshot` 比对。 |
| A5 `--format json` stdout `json.loads` | **unchecked（S3 CLI 范围）** | S1 无 CLI；`serialize_view_model` 已被 `json.loads` 校验（`:476`）。 |
| A7 本地 `sources[].path` 存在、INDEX 锚点、`exists=false`+`link_issues`+`missing`、PR/release/commit/GATE/evidence 链接 | **checked（fixture）** | `tests/test_view_model.py:407-449`、`:1517-1550`；golden 无 `exists=false`；静态扫描 golden 所有本地 source 路径存在且 URL 类型与文件/目录一致（blob/tree）。 |
| A7 GitHub URL 约定/目录 `/tree/`/不联网 | **checked（静态 + 单测）** | `github_source_url`（`:929-936`）、`LinkChecker.doc`（`:986-1052`）、validator（`:3498-3502`）；`view_model.py` 仅 import `json/re/pathlib/typing`，无网络/环境变量/子进程；`collect_team_github` 测试用 `NoNetworkSession`。 |
| A7 `--strict-links` 缺失退出码 5 | **unchecked（S3 CLI 范围）** | S1 无 CLI。 |

## 6. 硬约束与范围复核

- 未修改 `docs/plans/**`；未新增固定 map 文档；fixture/golden 仅在 `tests/fixtures/view/**`。
- 未发现密钥/token：对新 diff 与 fixtures 做 `grep -rnE "ghp_|github_pat_|sk-|LARK_APP_SECRET"`，仅命中测试中的扫描字样与 collector 既有读取环境变量代码，无凭证值。
- `scripts/view_model.py` 无网络/环境变量/子进程/文件写入；collector 新增仅 `git -C <team_dir>` 只读命令。
- 测试命名与 A5 验收命令对齐；`.gitignore:16` 使 jsonl fixture 可被正常跟踪。

## 7. 结论

**`pass-with-issues`**

- 上一轮 3 条 must-fix（M1、M2、M3）均已通过实现层面关闭，并有 fixture/golden/单测覆盖，不是测试绕过：
  1. M1：summary 排除 + 主 plan 评分绑定；fixture 保留 summary 且断言主 plan/slices/依赖/里程碑/决策。
  2. M2：GATE 逐项显式结果解析；真实 GATE A5 限制行不再误标，fixture 保留并断言 A5 pending/doc。
  3. M3：多任务/多 plan/多 release 歧义统一“不关联 + platform 桶 + `ambiguous_task_mapping`”，同 plan PLAN+ADR 保留映射；节点级去重防 `duplicate node id`。
- 本轮无 must-fix；新增 2 条 should-fix（F1 `parse_slice_deps` 无依赖前缀回归、F2 GATE 表格回退扫描误判风险），建议在进入 gate 前修复或由 planner/me 确认接受（当前真实文档与 fixture 均未触发）。
- nit 4 条（F3/F4 fixture 保真、F5 死分支、F6 canonical commit 归属）、questions 2 条（F1 语义确认、gatekeeper 测试/真实 smoke 证据）。
- 本结论是独立评审意见，不是 approval；最终审批/合入由人完成。
