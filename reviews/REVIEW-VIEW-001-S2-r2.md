# REVIEW-VIEW-001-S2-r2 — PLAN-VIEW-001 S2 渲染器第 2 轮评审

- Reviewer: reviewer（独立审查，第 2 轮）
- Date: 2026-12-15
- Task: REVIEW-VIEW-001-S2（r2）
- 审查对象：worktree `feat/view-001-s2`，base `76bf484` .. head `e67bc69`（commits `b4524db`、`80265f5`，修复 commit `e67bc69`）
- 结论：**`pass-with-issues`**（M1 已关闭；无 must-fix / blocking；2 条 should-fix、5 条 nit、2 条待确认 question；**本结论是评审意见，不是 approval**）

## 1. 审查范围与方式

- `git diff --stat 76bf484..HEAD`：7 files changed, 3368 insertions(+)，全部新增：
  - `scripts/view_render.py`（1894 行）
  - `tests/test_view_render.py`（1414 行）
  - `tests/fixtures/view/expected/{qt.markmap.md,team.markmap.md,qt.text,team.text,qt.delta.txt}`
- 修复 commit `e67bc69`：`git show --stat e67bc69` 显示 4 files changed, 490 insertions(+), 130 deletions(-)：`scripts/view_render.py`、`tests/test_view_render.py`、`tests/fixtures/view/expected/{qt,team}.text`。
- 输入：`reviews/REVIEW-VIEW-001-S2.md`（上一轮）、`docs/plans/PLAN-VIEW-001.md` §1.3/§3.8/§4.6/§4.7/§6/§7（A1/A5/A6/A7/A11）/§8/§9 S2、全量 `git diff 80265f5..e67bc69`、定向读取 `scripts/view_render.py` 与 `tests/test_view_render.py`、golden 快照。
- 范围核对：
  - S1 文件未改：`tests/fixtures/view/expected/{qt,team}.view.json`、`scripts/view_model.py`、`projects.yaml` 不在 `git diff --name-only 76bf484..HEAD`；
  - 未越界 S3：无 `scripts/project_view.py`、`scripts/run_report.py`、`scripts/orchestrator_tools.py` 改动；
  - 未改 `docs/plans/**`，无新增 `docs/maps/` 或固定 map 文档；无网络/LLM/凭证引入（`view_render.py` 仅 `subprocess` 调 markmap，新增的 `os.environ` 读取在 `_redact_secrets` 失败脱敏路径）；
  - `reviews/REVIEW-VIEW-001-S2.md` 未被修改（`git status --porcelain` 仅显示该文件未跟踪；本轮只新建本文件）；
  - 按 reviewer 角色约束未运行 `pytest`/`compileall`，仅静态代码、测试与契约审查（`git show/diff/log/status` + Read/Grep）。

## 2. 上一轮问题关闭核对

| 上一轮项 | 状态 | 核对依据 |
|---|---|---|
| **M1（must-fix）** 润色校验语料取全 view、子串匹配 | **已关闭** | 见下 §2.1 |
| **S1** 图标偏离 PLAN §1.3、无依据注释、测试自证 | **已关闭** | `view_render.py:39-49` `doing=🔨`、`blocked=⛔`，注释改为 `PLAN §1.3 生命周期图标；delta 变化行单独使用 🔄`；测试改为显式期望表（`tests/test_view_render.py:141-157`）并断言 `LIFECYCLE_ICONS == expected_lifecycle_icons`；合成 blocked 渲染断言改为 `⛔`（`tests/test_view_render.py:450`）；delta 仍独立使用 🔄（`qt.delta.txt:1`、`tests/test_view_render.py:1266-1267`）。markmap golden 未变是合理的：两个 fixture 均未渲染 doing/blocked 生命周期节点（Grep expected 目录仅命中 `qt.delta.txt`/`qt.text`/`qt.view.json` 的 status blocked）。 |
| **S2** 真实 markmap-cli 版本/离线参数实测留证 | **未关闭（待 gatekeeper/人决定，不作 must-fix）** | worktree 中无 `docs/evidence/`/`evidence/` 相关文件（Glob 无结果），`e67bc69` 未新增证据文件，测试仍全部为 stub（`tests/test_view_render.py:523-667`）。按本轮任务口径：此项与 Q2 一并记录为待 gatekeeper/人决定，不制造新 must-fix。 |
| **S3** 41/40 边界、失败路径 secret scan、stderr/stdout 脱敏 | **已关闭（有 nit）** | 40/41 字符边界：`view_render.py:1792-1795` + `tests/test_view_render.py:1164-1167`（41 拒绝、40 通过）；失败路径：`_redact_secrets`（`view_render.py:1411-1445`）在 `render_html` 异常/非 0 退出/读输出失败时对 stderr/stdout/异常文本脱敏（`:1569-1588`、`:1602`），测试 `tests/test_view_render.py:1020-1050` 断言 `RenderError` 含 `[REDACTED]`、不含 canary/`ghp_`/`github_pat_`/`sk-`/`LARK_APP_SECRET`，且 `.md` 保留、`.html` 不存在。残余 nit 见 N7/N8。 |
| **S4** `render_text` 增加 `paths` 参数、≤10 行 | **基本关闭，遗留边界转 SF1** | `render_text(..., paths=...)`（`view_render.py:1233-1286`）、`_viewhint_line` 优先输出完整 `html=`/`json=` 路径（`:742-757`）；路径行不被 100 列截断（`:818-821`、`:1281-1285`）；测试覆盖 html+json、仅 html、超长路径不截断、空 paths/空白值回退命令、非 dict 抛 `ValueError`、总行数 ≤10（`tests/test_view_render.py:390-420`）。但路径行仍是最低优先级 `viewhint`（drop=10），见 SF1。 |
| **N1** 死分支 `external-script` | **已关闭** | 参数化 `case` 列表与对应分支已移除 `"external-script"`（`tests/test_view_render.py:605-646`）；独立用例 `test_render_html_external_script_is_rejected` 保留（`:670-687`），覆盖未降低。 |
| **N2** 无效/永真断言与错误注释 | **已关闭** | 删除 `cur["root_id"] if False else None`、`base_children`/`new_ids` 及尾部永真断言（delta 测试 `tests/test_view_render.py:1253-1305` 区域内）；fanout 注释改为“每层最多 fanout 行：fanout-1 个子项 + 1 个溢出节点”（`tests/test_view_render.py:227`）。 |
| **N3** 离线校验属性边界与残余 | **部分关闭（残余见 N9）** | 属性正则加 `(?<![\w-])`（`view_render.py:1459`），新增 `data-src`/`data-href` 不误拒测试（`tests/test_view_render.py:705-712`）；`<style>` 外链与 `<img>/<iframe>` 仍未检查，属 PLAN §4.6.3 规定边界之外的残余。 |
| **N4** 10 行文本冲突只有 `⚠️（以平台为准）` | **已关闭（有 nit）** | 新增 `_compact_conflict_values`/`_conflict_marker`（`view_render.py:292-309`），`_task_line`/`_node_summary_line` 优先输出 `doc→platform`，超 100 字符回退简写（`:555-580`、`:824-850`）；golden 仅两处冲突行合理变化：`qt.text:4` 增加 `ready→done`、`team.text:4` 增加 `proposed/TBD→PR #8 merged`。残余 nit 见 N10。 |
| **N5** HTML 失败不清理旧 html、返回 command 指向 tmp | **已关闭** | 失败路径 `except BaseException` 删除同 stamp 旧 `html_path`（`view_render.py:1623-1629`），docstring 同步（`:1524-1526`）；成功返回 `final_cmd` 指向最终 `html_path`（`:1637-1652`）；测试 `tests/test_view_render.py:551-552`、新增 `tests/test_view_render.py:649-667`。 |
| **N6** `render_markmap` 无环保护 | **已关闭** | `visiting` 集合检测回边并抛 `ValueError`（`view_render.py:461-492`），测试覆盖 `depth="all"` 与默认 depth（`tests/test_view_render.py:1381-1391`）。 |
| **Q1** `source_excerpts` 由谁生成/schema | **API 已定义，producer 仍待 S3/PLAN** | `validate_polish(view, proposals, excerpts=None)` 与 `apply_title_polish` 接受按节点 ID 的 `excerpts: dict[str, list[str]]`，同时读取节点自身 `source_excerpts`（`view_render.py:1702-1720`、`:1735-1759`、`:1842-1862`）；校验 schema（非 dict/非 list[str] 报错，`:1752-1758`）。S3 从 `sources[].path` 本地文档截取 ≤120 字符/条并传入仍待实现/PLAN 口径确认。 |
| **Q2** 真实 markmap 验证责任边界 | **仍待决定** | 同 S2；无新增证据。 |

### 2.1 M1 逐项核对（已关闭）

- **按节点语料**：`_node_polish_corpus(node, pid, excerpts)`（`scripts/view_render.py:1702-1720`）仅取该节点 `title`（缺省回退 `current_title`）+ 节点 `source_excerpts` + 可选 `excerpts[pid]`，不再序列化整个 view（旧 `_view_corpus` 已删除）。
- **精确 token 集合**：`_polish_tokens`（`:1691-1699`）提取 numbers/ids/shas/prs/status_words 集合，`validate_polish` 对每个 pid 做集合差（`:1807-1831`）：
  - numbers：`\d+` 精确集合差（不再 `in corpus` 子串匹配）；
  - ids：`_ID_TOKEN_RE` + `_SHORT_ID_RE`；`_ID_TOKEN_RE` 收窄避免 `T-shirt` 误报，但引入 SF2；
  - shas：`_HEX_RE` 过滤 `_looks_like_sha_token`（7 位无数字纯字母 hex 如 `acceded` 视为普通词）；
  - prs：`#\d+` 精确集合；
  - status_words：`_status_words_in`（`:1681-1688`）按边界词匹配，避免 `pass` 命中 `pass-with-issues`/`approved` 命中 `approved_design`。
- **拒绝跨节点编造**：测试 `test_polish_uses_per_node_corpus_and_exact_token_sets`（`tests/test_view_render.py:1180-1245`）对 T-001 注入 `"发布 v0.1.0 done merged"`，断言拒绝 number `0`、status `done`/`merged`、ID `v0`；`apply_title_polish` 抛 `PolishError` 且 `qt == snapshot`（不部分应用，`:1201-1204`）。
- **合法 excerpts 接受**：同一测试传入 `excerpts={"T-001": ["S2 已合并 v0.1.0 done merged 2026-12-15"]}`，T-001 标题 `"已发布 v0.1.0 done merged"` 校验为空并成功应用（`:1206-1211`）；且 T-001 的 excerpt 不能授权 T-002（`:1213-1216`）。
- **节点自身 `source_excerpts` 字段**：合成 view 验证无 `excerpts` 参数时可用且不跨节点泄漏（`:1218-1245`）。
- **既有失败测试覆盖**：`tests/test_view_render.py:1152-1177` 仍覆盖 number 999、ID T-999、SHA deadbeefcafe、PR #999、status rejected 拒绝与不部分应用，未降低断言。

**其他测试改动核对**：新增测试（paths、stale html 清理、stderr 脱敏、41/40 边界、跨节点语料、`data-src` 不误拒、cycle）均断言了可观察行为，不是只取模块常量自证；删除的仅为 N1/N2 的死分支/死断言。未发现删除有效测试或降断言。

## 3. 新问题

### should-fix

#### SF1 `paths` 行优先级最低：`--since` 或 ≥3 任务视图下生成产物路径会被静默丢弃；`--node` 下钻忽略 `paths`

- 位置：`scripts/view_render.py:785`（`viewhint` `drop=10`，为所有固定行最低）、`:790-795`（预算裁剪先删 `drop` 最小项）、`:1273-1285`（`render_text` 预算与行截断）、`:1276-1279`（下钻走 `_node_drill_body`，不传 `paths`）；测试仅覆盖 qt 无 delta 场景（`tests/test_view_render.py:390-420`）。
- 证据（静态推演）：
  - qt fixture 带 `since` 时 delta 为 2 行（`tests/fixtures/view/expected/qt.delta.txt`），`render_text` body_budget = 9 - 2 = 7；`_root_text_body` 固定行 7 + 任务行 2 = 9 > 7，先删 `viewhint`（drop=10）变为 6+2=8 > 7，再删 `risks`（drop=20）后 5+2=7；即使调用方传入 `paths`，第 9/10 行的完整 HTML/JSON 路径也不会出现在 10 行文本中。
  - 任意含 3 个任务且 `goal/decpos/gates/platform/risks/drill` 均非空的项目（固定行 7 + 任务行 3 = 10 > body_budget 9），同样优先删除 `viewhint`，默认无 delta 也会丢路径。
  - `render_text(view, node_id="T-001", paths={...})` 走 `_node_drill_body`，`paths` 被静默忽略。
- 影响：PLAN §4.7（`docs/plans/PLAN-VIEW-001.md:498`）要求“完整 HTML/JSON 路径在第 9/10 行（若生成）”；S3 CLI 若在 delta 或多任务项目传 `paths`，文本会缺少产物路径且无任何提示。不阻塞 S2 纯库合并，但应在进入 S3 前定清。
- 建议：当 `paths` 非空时保证路径行保留（例如优先于 `risks`/`drill` 裁剪，或为路径行预留 1 行预算；若明确允许省略则在返回/文档中说明），并明确下钻模式是否忽略路径；补 `paths` + `since` 与 3 任务视图的测试。

#### SF2 `_ID_TOKEN_RE` 新增“必须含数字”约束，漏掉无数字的代号（`T-abc`/`ADR-XYZ`）

- 位置：`scripts/view_render.py:1660-1665`（`(?=[A-Za-z0-9/-]*\d)`）；测试 `tests/test_view_render.py:1169-1170` 只覆盖 `acceded T-shirt` 不误报。
- 证据：PLAN §3.8 规则 3（`docs/plans/PLAN-VIEW-001.md:389`）明确列“代号（`T-xxx`/`S/D/ADR/R/K/G`）”。旧正则 `[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+` 会匹配 `T-abc`；新正则因 `T-abc` 无数字被跳过，`_SHORT_ID_RE` 也不匹配（字母后不是数字），因此节点语料不含 `T-abc` 时，`validate_polish` 会接受标题编造 `T-abc`/`ADR-XYZ`。
- 影响：低危但属于本轮修复引入的规则放松；真实项目代号通常含数字（T-001/S2/ADR-009 仍被拦），故非 blocking。
- 建议：对已知项目前缀（如 `T-/S-/D-/ADR-/R-/K-/G-/PLAN-/VIEW-/REVIEW-/GATE-`）即使无数字也按代号处理，或明确将“无数字连字符大写词”排除并与 PLAN 对齐；补 `T-abc`/`ADR-XYZ` 拒绝用例（同时保留 `T-shirt` 不误报取舍说明）。

### nit

- **N7** `tests/test_view_render.py:1053-1063` 测试名/注释仍为 `env_reads_only_in_discovery`，但修复后 `_redact_secrets`（`scripts/view_render.py:1425-1445`）也读取 `os.environ`，模块 docstring 已更新（`:8-10`）；当前断言只检查 `discover_markmap_command` 之前的源码无 `os.environ`、之后出现，未约束新读取位置。建议改名并断言 `os.environ` 只出现在 `discover_markmap_command` 与 `_redact_secrets` 函数体内（或函数级静态检查）。
- **N8** `_SECRET_ENV_KEY_RE`/`_SECRET_ASSIGNMENT_RE`（`scripts/view_render.py:1411-1422`）只匹配 `TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|API_KEY|PRIVATE_KEY`，未覆盖 `*_PASS`（如 `TQ_PASS`/`DB_PASS`）与通用 `*_KEY`；若此类环境变量值进入 markmap stderr，字符串替换不会命中。PLAN A11 的 canary 清单（`ghp_`/`github_pat_`/`sk-`/`LARK_APP_SECRET`/`.env` 值）已覆盖，属加固建议：补充 `(?:^|_)PASS(?:_|$)`/常见 `KEY` 键，或在文档注明脱敏范围。
- **N9** N3 残余：`validate_offline_html`（`scripts/view_render.py:1448-1468`）仍只检查 `<script src>`/`<link href>`，不检查 `<style>` 内 `@import url(http...)`/`url(https://...)` 与 `<img>/<iframe>` 外链；PLAN §4.6.3 的确定性规则确为 script/link，但与 §4.5“自包含离线资源”存在残余风险，建议 S3/gate 阶段扩展或明确记录限制。
- **N10** `_compact_conflict_values`（`scripts/view_render.py:292-301`）省略冲突字段名；单冲突时 golden 直观，但同一节点多字段冲突会渲染为 `⚠️ a→b；c→d（以平台为准）` 无法分辨字段。建议多冲突时保留 `field: doc→plat` 紧凑形式（可在宽度超限时再降级）。
- **N11** 精确 token 集合比对下，复合 ID 若仅以拆分形式出现在语料中会被拒（如语料分别含 `T-001` 与 `D1`，标题写 `T-001/D1` 会因 `_ID_TOKEN_RE` 视为单个 token 而不在 corpus 集合中被拒，`scripts/view_render.py:1663`、`:1695`、`:1813-1816`）。偏保守 fail-loud，可接受；若 S3 真实润色出现误拒，可考虑按 `/` 分段回退比对。另：7 位纯字母 hex（如 7 位全 a–f SHA 前缀）会被 `_looks_like_sha_token` 当作普通词放行（`:1676-1678`），属规避 `acceded` 误报的取舍，可接受。

### questions（沿用/待决定）

- **Q1（沿用）** `source_excerpts` producer：S2 已定义 per-node `excerpts` 参数与 `source_excerpts` 字段；S3 CLI 需从节点 `sources[].path` 本地文档截取 ≤120 字符/条并按节点传入，且当前对 `excerpts` 中不属于 view 的多余 key 静默忽略（`scripts/view_render.py:1755-1758`）。请 planner/me 在 S3 前确认 schema 与是否要求 fail-loud。
- **Q2（沿用）** 真实 `markmap-cli` 版本/离线参数实测证据：本 worktree/commit 仍无 `evidence/VIEW-001/` 证据；PLAN §4.6.1 写“S2 必须实测并记录”，§8.2 写真实验证在 gatekeeper 环境执行。请 me/gatekeeper 明确由 developer 补证后进 gate，还是 gatekeeper 验收阶段执行并回填；按本轮要求不将其升级为 must-fix，但需在 gate 前有明确结论。

## 4. 验收覆盖核对（S2 范围）

| 验收 | 结果 | 核对依据 / 缺口 |
|---|---|---|
| A1 人机输出契约（渲染部分） | 满足（有 SF1 边界） | 图标与 PLAN §1.3 一致（`view_render.py:39-49`、`tests/test_view_render.py:141-157`）；fanout/depth/node/title ≤40 截断/来源链接既有测试未回归；10 行文本/下钻/delta 仍 ≤10 行；`paths` 参数可替换 `viewhint` 输出完整 HTML/JSON 路径（`:742-757`、`tests/test_view_render.py:390-420`）。缺口：预算紧张（delta/≥3 任务）与下钻时 `paths` 被忽略/丢弃（SF1）。 |
| A5 view JSON 确定性/渲染快照 | 满足 | `render_json` 未改；golden 字节断言未改；golden 变化仅 `qt.text:4`/`team.text:4` 冲突紧凑展示，与 N4 实现一致；`qt.markmap.md`/`team.markmap.md` 未变且 fixture 未含 doing/blocked 生命周期节点，合理。 |
| A6 输出格式/路径（渲染部分） | 主要满足，真实 markmap 证据仍缺（待决定） | 探测顺序/`--no-open --offline`/离线校验/失败保留 `.md`、清理 `.tmp` 与同 stamp 旧 `.html`、无坏 `.html`、返回 command 指向最终 html 均有实现与测试（`tests/test_view_render.py:509-712`）；离线校验属性边界已修（N3）。缺口：真实 markmap-cli 版本/离线参数实测证据仍未补（S2/Q2，待 gatekeeper/人决定，不制造 must-fix）。 |
| A7 链接与来源（渲染部分） | 满足 | 链接渲染代码本轮未改；`test_links_rendered_for_dirs_files_pr_release_and_facts`、`test_links_missing_sources_show_question_mark_and_no_fake_links`、`test_links_no_network_and_no_subprocess_for_pure_renderers` 保留；纯渲染器无网络/子进程断言未回归。 |
| A11 润色默认关闭与安全边界 | 满足（M1 关闭；有 nit） | 默认关闭/无 LLM import/无 import-time env read 保持；M1 语料范围与精确 token 比对已修复并覆盖跨节点/合法 excerpts/不部分应用；超 40 字符拒绝与 40 边界通过；失败路径 stderr/stdout 脱敏测试通过静态核对；secret scan 成功路径测试保留（`tests/test_view_render.py:989-1017`）。残余 nit：N7/N8；producer 见 Q1。 |

## 5. 结论

- **`pass-with-issues`**：上一轮 must-fix **M1 已关闭**；本轮无新增 must-fix、无 blocking 问题。剩余 2 条 should-fix（SF1 `paths` 行优先级/下钻忽略；SF2 无数字代号校验放松）、5 条 nit（N7–N11）与 2 条沿用 question（Q1/Q2）；上一轮 S2（真实 markmap-cli 实测留证）仍未补，按本轮口径记录为待 gatekeeper/人决定，不作为 must-fix。
- 说明：本结论仅为 reviewer 的问题清单与不阻断意见，**不是 approval**；最终是否合入由人通过平台 review/merge 决定。

## 6. 本轮证据（只读命令）

- `git show --stat e67bc69`（4 files changed, 490 insertions(+), 130 deletions(-)）
- `git diff 80265f5..e67bc69`（M1/S1–S4/N1–N6 修复内容）
- `git diff --stat 76bf484..HEAD` / `git diff --name-only 76bf484..HEAD`（7 files，全部为 S2 新增文件）
- `git log --oneline 76bf484..HEAD`（`b4524db`、`80265f5`、`e67bc69`）
- `git status --porcelain`（仅 `?? reviews/REVIEW-VIEW-001-S2.md` 与新文件 `?? reviews/REVIEW-VIEW-001-S2-r2.md`）
- `git log -1 --format='%H%n%B' e67bc69`（commit message，无 evidence 记录）
- Glob `**/*VIEW-001*`、`docs/evidence/**`（无 evidence 文件）
