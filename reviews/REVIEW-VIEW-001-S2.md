# REVIEW-VIEW-001-S2 — PLAN-VIEW-001 S2 渲染器评审

- Reviewer: reviewer（独立审查）
- Date: 2026-12-15
- Task: REVIEW-VIEW-001-S2
- 审查对象：worktree `feat/view-001-s2`，base `76bf484` .. head `80265f5`（commits `b4524db`、`80265f5`）
- 结论：**`blocked`**（1 条 must-fix、4 条 should-fix、6 条 nit、2 条 question；**本结论是评审意见，不是 approval**）

## 1. 审查范围

- `git diff --stat 76bf484..HEAD`：7 files changed, 3008 insertions(+)，全部为新增：
  - `scripts/view_render.py`（1709 行）
  - `tests/test_view_render.py`（1239 行）
  - `tests/fixtures/view/expected/{qt.markmap.md,team.markmap.md,qt.text,team.text,qt.delta.txt}`
- 输入：`docs/plans/PLAN-VIEW-001.md` §1.3、§3.2、§3.5–3.8、§4.5–4.8、§6、§7 A1/A5/A6/A7/A11、§8、§9 S2；`reviews/REVIEW-VIEW-001-S1-r2.md`；developer S2 修复摘要（`runs/20261215-210119-developer-VIEW-001-S2.json`）。
- 范围核对：
  - S1 文件未改：`tests/fixtures/view/expected/{qt,team}.view.json`、`scripts/view_model.py`、`projects.yaml` 不在 diff 内；
  - 未越界实现 S3：无 `scripts/project_view.py`、`scripts/run_report.py`、`scripts/orchestrator_tools.py` 改动；
  - 未改 `docs/plans/**`；未新增 `docs/maps/` 或固定 map 文档（`expected/*.markmap.md` 为 §8.2 允许的 golden 快照）；
  - `git status --porcelain` 干净；仅新建本 REVIEW 文件。
- 约束遵守：未运行 `pytest`/`compileall`（reviewer 角色约束）；仅做静态代码/测试/契约审查。

## 2. 验收覆盖核对（S2 范围）

| 验收 | 结果 | 核对依据 / 缺口 |
|---|---|---|
| A1 人机输出契约（渲染部分） | 基本满足，有 should-fix | `render_markmap` 默认 depth=2/fanout=10（`view_render.py:419-474`），溢出节点 `… +N 项（--node … --fanout N 展开）`，每层可见行 ≤ fanout（9 子项 + 1 溢出 = 10，`tests/test_view_render.py:194-251`）；图标+ID+短语+状态+来源链接（`:394-416`）；title ≤40 截断（`:396`、`:199-204`）；depth `all`/`node_id` 子树（`:254-274`）；`render_text` 首行 `as_of`/HEAD、root/team ≤10 行、T-002 下钻 ≤10 行、delta ≤10 行与无变化一行（`:482-488`、`:1171-1214`、`:333-386`、`:1083-1185`）；golden 与实现一致（`:425-453`）。缺口见 S1（图标映射偏离 PLAN §1.3）、S4（无生成产物路径入文本）；冲突仅显示 `⚠️（以平台为准）` 未带 doc→platform 值（N4）。 |
| A5 view JSON 确定性/渲染快照 | 满足 | `render_json` 复用 `view_model.serialize_view_model`（`:1222-1226`），测试断言排序缩进/roundtrip/确定性（`tests/test_view_render.py:456-467`）；qt/team markmap+text golden 字节断言（`:425-440`）；delta golden 确定性（`:443-453`）。 |
| A6 输出格式/路径（渲染部分） | 基本满足，真实 markmap 留证缺失 | 探测顺序 `--markmap-bin` → `MARKMAP_BIN` → `which` → `npx --no-install`，无 `-y`（`:1317-1336`，测试 `:654-676`）；调用带 `--no-open --offline`（`:1446-1452`）；离线校验拒绝外链 `<script src>`/`<link href>`（`:1339-1359`，测试 `:569-651`）；失败抛 `RenderError`、保留 `.md`、清理 `.tmp`、无坏 `.html`（`:1400-1522`，测试 `:569-634`）；HTML 注入 derived 注释 + `as_of`/HEAD meta（`:1362-1388`，测试 `:475-521`）；`output_paths` 校验 project/stamp 防穿越（`:1234-1244`）；`prune_runtime_views` 仅清理同项目精确时间戳组、错误收集不抛出（`:1251-1309`，测试 `:734-801`）。缺口见 S2（实测 markmap-cli 版本/离线参数未留证）。 |
| A7 链接与来源（渲染部分） | 满足 | `format_source_link` 仅渲染 http(s)、缺失 `exists=false` 加 `❓`、无合法 URL 不伪造（`:224-260`，测试 `:841-888`）；`/tree/` 目录链接与 `/blob/` 文件链接、PR/release/commit URL 均由 fixture 生成并断言（`:809-839`）；纯渲染器无网络/子进程（测试 `:891-911`）。 |
| A11 润色默认关闭与安全边界 | **有 must-fix（M1）** | 默认不调用 LLM、无网络/LLM import、仅 discovery 读 env（`:8-10`、`:1324-1336`，测试 `:959-969`、`:972-1010`）；合法润色只改 `title` + `provenance`/`original_title`/`source_refs`，不改 lifecycle/status/conflicts/sources，非法不部分应用（`:1661-1677`，测试 `:972-1075`）；secret scan 覆盖渲染输出（测试 `:928-956`）。**必须修复**：润色校验语料取全 view 而非节点 `current_title`+`source_excerpts`、数字/状态词用子串匹配，可放行跨节点编造事实（见 M1）；A11 显式列出的「超 40 字符」拒绝无测试（S3）。 |

## 3. 4 个已修失败核对（非降断言）

依据 developer 摘要与当前测试代码：

1. `test_markmap_lines_have_icon_id_links_and_titles`：改为按行首 `<图标> <节点ID> ·` 解析节点，避免 `待定:`/`依赖:` 列表中的 ID 被误当行节点（`tests/test_view_render.py:294-322`）。新增「所有非溢出行的首段必须是合法 node id」断言，随后按该节点 sources 校验链接；**未降低断言强度**。合理。
2. `test_render_html_failures_keep_md_and_no_bad_html[no-output]`：`mkstemp` 预创建空文件，原实现把空输出落入 invalid-HTML；现拆分为空内容 → `produced no HTML output`、非空无 `<html>` → `invalid HTML`（`scripts/view_render.py:1488-1496`）。两个分支均有测试（`tests/test_view_render.py:589-592`、`:599-605`）。合理。
3. `test_polish_valid_apply_and_default_off`：`_source_refs_for_node` 改为先全部 URL、再全部本地 path（去重保序，`scripts/view_render.py:1549-1558`）；PLAN §3.8 未规定顺序，测试与实现一致。合理（顺序假设已在摘要记录）。
4. `test_polish_validator_rejects_invalid_proposals`：原测试引用未导入的 `PolishError` 且对合法全量 proposals 断言抛异常（与 §3.8 矛盾）；改为断言 `vr.PolishError` 且对 `valid[:-1]`（缺 ID）拒绝并校验输入未变（`tests/test_view_render.py:1017-1025`、`:1070-1075`）。属于纠正错误测试，**不是降断言**；但整体润色拒绝测试仍缺「超 40 字符」与跨节点编造用例（见 S3/M1）。合理。

**小结：4 个修复均合理，未见删除测试或降低验收断言。**

## 4. 问题清单

### must-fix

#### M1 润色校验语料取整个 view 且 token 用子串匹配，可放行跨节点编造事实/状态（违反 PLAN §3.8 规则 3、A11）

- 位置：`scripts/view_render.py:1530-1534`（`_view_corpus` 序列化整个 view）、`:1574-1575`（`corpus = _view_corpus(view)`）、`:1624-1650`（数字 `num not in corpus`、状态词 `word.lower() not in corpus_lower` 均为全文本子串判断）；`validate_polish` 签名 `:1561` 无 `current_title`/`source_excerpts` 入参。
- 证据：
  - PLAN §3.8 规则 3（`docs/plans/PLAN-VIEW-001.md:389`）明确要求「不得引入原 `current_title` 与 `source_excerpts` 中不存在的数字、代号、SHA、PR 号、生命周期/状态词」；规则 1 输入为 `{id, kind, current_title, source_excerpts}`（`:385`）。
  - 当前实现把整个序列化 view（含所有其他节点、时间戳、URL）当语料，因此：给 `T-001` 的 title 写 `"au 录制器 released v0.1.0"` 会被接受——`released`/`done` 等状态词与 `v0.1.0` 数字均出现在 `T-002`/release 节点中；`"已完成 done"` 对任意节点都会通过（corpus 含 `done`）。这正是规则 3「防止编造事实或状态」要拦的跨节点/跨生命周期编造。
  - `_NUMBER_RE.findall(title)` + `num not in corpus` 是子串匹配：`999` 被拒（测试 `tests/test_view_render.py:1059-1060`），但 `"1"`/`"2"`/`"2026"` 等几乎总能命中 as_of/URL/其他 ID，编造小数字不会被拦；`_view_corpus` 也不包含任何 source 摘录，来自文档摘录的合法数字/代号反而可能被误拒（与 §3.8 允许 `source_excerpts` 矛盾）。
  - 测试只覆盖「全 view 都不存在的 token」（`T-999`、`999`、`deadbeefcafe`、`#999`、`rejected`，`tests/test_view_render.py:1058-1068`），没有覆盖「仅存在于其他节点」的 token，因此现有测试全绿掩盖了该缺口。
- 建议：
  1. 校验语料按节点构造：`current_title` + 该节点 `source_excerpts`（可为 `validate_polish(view, proposals, excerpts=None)` 可选入参，由 S3 从该节点 `sources` 指向的本地文档截取 ≤120 字符/条传入；缺省时至少只取该节点序列化内容，而非整份 view）。
  2. 数字/代号/SHA/PR/状态词改为「从语料提取 token 集合做精确比对」，不用 `in corpus` 子串匹配；并避免 `_HEX_RE`/`_ID_TOKEN_RE` 把普通英文词（如 `acceded`、`T-shirt`）误判为 SHA/代号。
  3. 补测试：`T-001` 标题含 `v0.1.0`/`done`/`merged`（仅存在于 `T-002`/PR 节点）应拒绝；含 `source_excerpts` 中出现的数字/代号应接受。

### should-fix

#### S1 生命周期图标偏离 PLAN §1.3，代码注释引用不存在的 S2 任务卡

- 位置：`scripts/view_render.py:39-49`（`doing: "🔄"`、`blocked: "🛑"`；注释称 `the S2 task card explicitly fixes this mapping`）；`tests/test_view_render.py:141-151`（测试只断言 `vr.LIFECYCLE_ICONS` 等于自身，无法发现与 PLAN 不一致）。
- 证据：PLAN §1.3（`docs/plans/PLAN-VIEW-001.md:54`）规定 `doing` 🔨、`blocked` ⛔；仓库中不存在 VIEW-001-S2 任务卡（`docs/tasks/` 无该文件，`find . -iname "*VIEW*"` 仅 plans/adr/fixtures），`runs/20261215-210119-developer-VIEW-001-S2.json` 的 brief 也未给出该映射。另 §4.7 用 `🔄` 表示 delta 变化行（`docs/plans/PLAN-VIEW-001.md:515`），`doing` 复用 `🔄` 会与 delta 语义混淆。
- 建议：按 PLAN §1.3 改为 🔨/⛔ 并同步更新 golden 与测试（测试应从显式期望表断言而非取模块常量）；若确认要改映射，须由 planner 更新 PLAN §1.3 后再改，并删除无依据的 task card 注释。

#### S2 S2 切片交付项「实测 markmap-cli 版本/离线参数并留证」缺失

- 位置：`scripts/view_render.py:1446-1452`（固定追加 `--no-open --offline`）；本次 diff 无 `evidence/VIEW-001/` 或其他 markmap 版本/命令输出记录；developer 摘要仅记录 pytest，未记录 markmap 实测。
- 证据：PLAN §4.6.1（`docs/plans/PLAN-VIEW-001.md:486`）「本机 … `markmap-cli` 当前未安装，S2 必须实测并记录版本/命令/离线标志」；§9 S2 行（`:661`）「实测 markmap-cli 版本/离线参数并留证」；§7 A6 要求真实/桩路径证据。测试全部用 stub（`tests/test_view_render.py:523-566`、`:569-634`），未验证真实版本是否支持 `--offline`/`--no-open` 及其输出是否通过 `validate_offline_html`。
- 建议：在本机/CI 安装 `markmap-cli` 后执行真实 `markmap --help` 与一次 fixture md → offline HTML，将版本、命令、输出校验结果写入 `evidence/VIEW-001/`（或 PR 描述并留档）；若当前环境确实无法安装，在 PR/摘要中显式记录"未实测，交由 gatekeeper 环境验证"，并按 §8.2 由 gatekeeper 补证，不留下无记录状态。

#### S3 A11 测试缺口：缺少「title 超 40 字符」拒绝用例与 stderr/错误路径 secret scan

- 位置：`scripts/view_render.py:1608-1611` 有长度检查，但 `tests/test_view_render.py:1012-1075` 无任何 `len(title) > 40` 的拒绝断言（`:324-330` 只测渲染截断）；secret scan（`tests/test_view_render.py:928-956`）只扫正常成功的渲染输出，未扫描 `RenderError`/stderr 路径；而 `render_html` 会把 markmap 子进程 stderr/stdout 原文拼入 `RenderError`（`:1470-1477`）。
- 证据：PLAN A11（`docs/plans/PLAN-VIEW-001.md:610`）显式列出「非法输出（…超 40 字符…）拒绝」与「对 `.view.json/.md/.html`/stderr 做 secret scan」。
- 建议：补 `len(title) == 41`（及 40 边界通过）测试；补失败路径测试（stub stderr 含 canary 时，确认 RenderError/外层输出按约定脱敏或做 secret scan 断言；至少在 S3 CLI 层把 stderr 扫描纳入测试）。

#### S4 `render_text` 无生成产物路径入参，无法满足 §4.7「完整 HTML/JSON 路径在第 9/10 行（若生成）」

- 位置：`scripts/view_render.py:706-710`（`_viewhint_line` 只输出 `--format html` 命令）、`:1171-1176`（`render_text(view, node_id, since, max_lines)` 无路径参数）。
- 证据：PLAN §4.7（`docs/plans/PLAN-VIEW-001.md:498`）要求文本 10 行「至少包含定位、任务清单/状态、待决定/阻塞、下钻命令提示；完整 HTML/JSON 路径在第 9/10 行（若生成）」；A1（`:600`）含「展开路径」。S3 CLI 生成 `.html/.view.json` 后，调用现有 `render_text` 无法把路径放进 10 行内（追加会变 11 行，替换需侵入渲染器）。
- 建议：给 `render_text` 增加可选 `paths: dict | None`（如 `{"html": "...", "json": "..."}`），由 `_viewhint_line` 在提供时优先输出相对路径 + 降级命令提示，并保持总行数 ≤10；补相应测试。

### nit

- **N1** `tests/test_view_render.py:569` 参数化列表无 `"external-script"`，但 `:585-588` 保留了该分支（死分支）；与 `:617-634` 的独立用例重复。建议删除或加入参数化。
- **N2** `tests/test_view_render.py:1111`（`cur["root_id"] if False else None`）、`:1122-1131` 与 `:1141-1142` 为无效/永真断言（`base_children`/`new_ids` 只为满足引用）；`:225` 注释「11 shown/overflow for 12 total」与实际（9 子项 + 1 溢出）不符。建议清理。
- **N3** `validate_offline_html`（`scripts/view_render.py:1344-1358`）：属性正则 `\b{attr_name}\s*=` 会误匹配 `data-src=`/`data-href=`（`-` 后存在词边界）导致离线 HTML 被误拒；且只检查 `<script src>`/`<link href>`，未检查内联 `<style>` 的 `@import url(http...)`/`url(https://...)`、`<img>/<iframe>` 外链。PLAN §4.6.3 的确定性规则确为 script/link，但与 §4.5「自包含离线资源（无外链 CDN）」有残余风险。建议属性名加边界 `(?<![\w-])`，并按需扩展 style/资源外链检查或将限制写入文档。
- **N4** 10 行文本/下钻的冲突只显示 `⚠️（以平台为准）`（`scripts/view_render.py:533-535`、`:776-778`），不像 Markmap 用 `_conflict_inline` 给出 `doc→platform`（`:282-288`）；PLAN §4.7 示例 `T-002 ⚠️ 任务卡 Status=ready vs 平台 v0.1.0 已发布（以平台为准）` 及 §1.3「冲突（文档 vs 平台）」。建议在宽度允许时补 `ready→done` 这类紧凑双值。
- **N5** `render_html` 失败时不清理同 stamp 的旧 `html_path`（仅在成功路径 `os.replace`，`:1504-1506`）；返回的 `command` 指向已被删除的 `.html.tmp`（`:1514-1522`），不利于复现/证据引用。建议失败时移除同 stamp 旧 html（或明确重试策略），并在返回 `command` 中把临时输出路径替换为最终 `html_path`。
- **N6** `render_markmap` 的 `visit` 递归（`:441-473`）没有 cycle/visited 保护（`_tree_order` 有 `seen`），畸形 view（children 成环）会 `RecursionError` 而非 `ValueError`。建议加 `visiting/seen` 或校验树结构。

### questions

- **Q1** 润色输入的 `source_excerpts` 由谁生成、何种 schema？当前 S1 view model 无 `excerpt` 字段，S2 校验器也未接收摘录；建议明确 S3 CLI 从节点 `sources[].path` 本地文档截取 ≤120 字符/条并传给 `validate_polish/apply_title_polish`（或约定写入 view 节点字段），并同步 PLAN §3.2/§3.8 口径。
- **Q2** 真实 `markmap-cli` 验证的责任边界：PLAN §4.6.1 写「S2 必须实测并记录版本/命令/离线标志」，§8.2 写「真实 markmap-cli 离线渲染验证在 gatekeeper 环境执行并留证」。请 me/gatekeeper 明确是由 developer 在本 PR 补证后进入 gate，还是由 gatekeeper 在验收阶段执行并回填 `evidence/VIEW-001/`；若开发环境无法安装 markmap，应显式记录而非静默跳过。

## 5. 结论

- **`blocked`**：存在 1 条 must-fix（M1 润色校验语料/匹配范围偏离 PLAN §3.8 规则 3 与 A11，可放行跨节点编造事实/状态）；另 4 条 should-fix、6 条 nit、2 条 question。
- 说明：本结论仅为 reviewer 的问题清单与阻断意见，**不是 approval**；最终是否合入由人通过平台 review/merge 决定。
