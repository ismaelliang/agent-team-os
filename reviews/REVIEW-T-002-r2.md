# REVIEW-T-002-r2

- Reviewer: reviewer
- Date: 2026-12-14
- Task: `tasks/T-002-workflow-demo.md`
- Range: `git diff cda11ce..febfee0`；commit `febfee0dde9ae600e91191f6f6f847a68cdbb217`（10 files，+377 / -39）
- Inputs: 上一轮 `reviews/REVIEW-T-002.md`；任务卡；`docs/SPEC.md` §5.1/§7.3/§10；`README.md`；`AGENTS.md`；`pyproject.toml`；`src/`；`tests/`；fixture；worktree 内构建/测试残留物
- Method: 静态审查 + 只读查看 developer 自测残留物（`.pytest_cache/`、`src/qt_snapshot_recorder.egg-info/`）。按角色约束未运行 `pytest`、未修改代码；A1/A2 的实跑证据仍以 gatekeeper 为准。

## 1. 审查范围

| 文件 | 变更 | 复审重点 |
|---|---|---|
| `pyproject.toml` | +7 | readme / test extra / console script / src-layout 打包 |
| `README.md`、`AGENTS.md` | +14 / +3 | 安装与 A2 验收步骤是否可复现 |
| `.gitignore` | +3 | 安装产物是否隔离 |
| `src/qt_snapshot_recorder/models.py` | +30/-39 | `instrument_id` 改名、T-001 兼容性声明、NaN/Inf 拒绝 |
| `src/qt_snapshot_recorder/grid.py` | +13/-1 | 空窗口 fail-loud、`_session_ns` 整数运算 |
| `src/qt_snapshot_recorder/__main__.py` | +27 | 空窗口退出码、单 `instrument_id` 校验、summary 字段 |
| `tests/test_cli.py`（新增） | +186 | CLI/A2/A3/A6 回归 |
| `tests/test_grid.py` | +93 | 半开边界、off-grid、夜盘、ISO 往返、负向用例 |
| `tests/fixtures/au_500ms.jsonl` | +20/-20 | 仅字段改名，值未变 |

## 2. must-fix 关闭判定

### M1 干净 checkout 中 A2 可复现 —— 已关闭（静态 + 本地自测证据；实跑由 gate 复核）

- **配置修复**：`pyproject.toml:2-3` 为 setuptools src-layout；`pyproject.toml:9` 声明 `readme`；`pyproject.toml:13-14` 声明 `test` extra；`pyproject.toml:16-17` 新增 `qt-snapshot-recorder` console script；`pyproject.toml:19-20` 仍为 `packages.find where=["src"]`。这正是 `python -m pip install -e .` 后可 `python -m qt_snapshot_recorder` 的标准打包方式，不再依赖 pytest 的 `pythonpath`。
- **文档修复**：`README.md:15-21` 和 `AGENTS.md:25-31` 都把 `python -m pip install -e .`（离线 `--no-build-isolation`）写成 A2 前置步骤，并明确“`python -m` 不得依赖 `PYTHONPATH`”。上一轮 M1 的两个建议选项（安装步骤 or 显式 `PYTHONPATH`）已选第一种并落到文档。
- **产物隔离**：`.gitignore:10-12` 忽略 `*.egg-info/`、`build/`、`dist/`；`git status --porcelain` 为空，而 worktree 内存在 `src/qt_snapshot_recorder.egg-info/`，说明安装产物未被提交。
- **回归保护**：`tests/test_cli.py:175-186` 的 `test_verify_without_pythonpath_after_editable_install` 用 `source_path=False` 移除 `PYTHONPATH` 后跑子进程，正是 A2 的可执行断言。
- **developer 自测旁证**（非 gate 证据）：`src/qt_snapshot_recorder.egg-info/PKG-INFO` 含 README 与 `Provides-Extra: test`，`entry_points.txt` 含 console script，时间戳 12:42；`.pytest_cache/v/cache/nodeids`（12:43）包含上述 8 条 `test_cli` 用例且 `lastfailed` 为 `{}`。即该环境确实完成过 editable install，且移除 `PYTHONPATH` 的 CLI 用例未失败。
- **残余条件**：developer 的 worktree 不是干净 checkout，最终 A2 仍须 gatekeeper 在全新 clone 中执行并以 `evidence/T-002/` 记录；若先跑 pytest 后安装，上述用例会 skip（`-ra` 可见），gate 应把“该用例被 skip”视为 A2 未验证。

### M2 `instrument_id` 与 SPEC §5.1 一致 —— 已关闭

- **契约对齐**：`docs/SPEC.md:72` 明确定义 `instrument_id`；`models.py:28-37`（`SNAPSHOT_FIELDS`）、`models.py:124`（dataclass 字段）、`models.py:139-142`（非空校验）、`models.py:206-214`（`from_dict`）、`models.py:218-226`（`to_dict`）全部改为 `instrument_id`。
- **fixture/CLI/测试同步**：fixture 全部 20 行使用 `instrument_id`（如 `tests/fixtures/au_500ms.jsonl:1`），值未变；CLI summary 输出 `instrument_id`（`__main__.py:133`）并由 `tests/test_cli.py:83` 断言；`tests/test_grid.py:23`、`38` 同步改名。
- **无残留**：全仓 `\bsymbol\b` 仅命中 `docs/SPEC.md:112,115,384`（配置/订阅语义，非快照记录字段）和负向测试 `tests/test_grid.py:282`；无快照字段残留。
- **不实声明已删除**：`models.py:3-7` 现明确“T-002 不实现完整 §5.1，不能直接校验 T-001 的 snapshots.jsonl；完整契约由 T-001 实现”，与 `models.py:194-214` 的行为一致。
- **负向保护**：`tests/test_grid.py:280-287` 断言旧 `symbol` 字段不再被接受（报 `missing fields: instrument_id`），防止回退。

## 3. 上一轮 should-fix 状态

| 项 | 状态 | 证据 |
|---|---|---|
| S1 空窗口静默通过 | **部分关闭** | 库层 `grid.py:156-160` 抛 `ValueError`；CLI `__main__.py:109-117` 非 0；用例 `tests/test_grid.py:216-219`、`tests/test_cli.py:154-164`。残余见 R-S1。 |
| S2 CLI/A2 无测试 | **已关闭** | `tests/test_cli.py` 覆盖 exit 0 + JSON 键（78-94）、缺文件 2（109-113）、坏 JSON 2（116-123）、契约违反 1（126-135）、空 sessions 文件 2（138-151）、A6（154-164）、安装后 A2（179-186）。 |
| S3 边界测试缺失 | **已关闭** | 半开 `end`（`tests/test_grid.py:222-235`）、off-grid floor（238-253）、夜盘跨午夜（256-272）、ISO 纳秒往返（275-277）。 |
| S4 NaN/Infinity | **部分关闭** | 字面量 `NaN`/`Infinity` 已由 `models.py:60-62,263-270` 拒绝并有测试（290-297）；溢出为 `inf` 的数值仍可通过，见 R-S4。 |
| N3 `_session_ns` 浮点截断 | **已关闭** | `grid.py:51-55` 改整数运算并保留微秒；夜盘测试 `tests/test_grid.py:256-272` 钉住跨日行为。 |
| N4 非 UTF-8 sessions 文件 | **已关闭** | `__main__.py:31-34` 归类为 `FixtureInputError` → exit 2。 |
| N1/N2/N5 | 未处理，见 §5 | 与上轮相同。 |

## 4. 新增/残余 should-fix

### R-S1 有窗口时，窗口外记录仍被静默忽略（S1 残余）

- 位置：`src/qt_snapshot_recorder/grid.py:236-246`（只保留有记录的候选窗口，窗口外记录不进入审计）；`src/qt_snapshot_recorder/__main__.py:97-98`（派生窗口）、`__main__.py:131-143`（`records` 统计全量）。
- 证据：若 fixture 同时含 12:00 与 13:30 的记录，`derive_session_windows` 只产出 13:30 窗口；12:00 记录不参与审计、不出现在任何提示中，而 summary 的 `records` 仍计入它。只有“所有记录都在时段外”（窗口为空）才 fail-loud（`__main__.py:109-117`），部分记录越界仍静默。
- 影响：A2 摘要可能显示 `records` 与实际被审计的记录数不一致；违反“失败要响”的边界语义。
- 建议：summary 增加 `records_outside_windows`（>0 时告警/非 0），或在派生模式要求全部记录落在窗口内。

### R-S4 数值溢出为非有限值仍不会被拒绝（S4 残余）

- 位置：`src/qt_snapshot_recorder/models.py:60-62`、`models.py:263-270`；`validate()` 不扫描 quote 数值（`models.py:159-179`）。
- 证据：`parse_constant` 只拦截字面量 `NaN`/`Infinity`/`-Infinity`；JSON 中的 `1e999` 由 `parse_float` 解析为 `inf`，不触发 `parse_constant`，也不触发任何校验。SPEC §5.3（`docs/SPEC.md:135-136`）只允许有限值。
- 建议：给 `json.loads` 传 `parse_float` 钩子（`math.isfinite` 失败即抛 `FixtureInputError`），或解析后递归扫描；补一条 `1e999` 用例。对 T-002 现有 fixture 无影响。

### R-S5 文档的安装命令不含 pytest，A1 在干净环境不可复现

- 位置：`README.md:18-19`、`AGENTS.md:28-29`；`pyproject.toml:13-14`。
- 证据：pytest 只声明在可选 extra `test` 中，但文档只写 `python -m pip install -e .`；严格照文档在干净环境执行后，`python -m pytest -q`（A1）会因缺少 pytest 失败。
- 建议：改为 `python -m pip install -e ".[test]"`（离线 `--no-build-isolation`），或显式注明 pytest 为前置依赖。不阻塞 A2。

## 5. nit

- N1（carry）：`--gap-reason unknown` 仍可选且 gaps 非空时 exit 0（`__main__.py:174-182`；`grid.py:30-40`）。SPEC §7.3（`docs/SPEC.md:230`）规定 `unknown` 不允许，audit 退出码 3。T-002 的 `verify` 不是 `audit`，但建议移除该选项或在选中时非 0。
- N2（carry）：fixture 休市期间 mono 与 wall 不同步（`tests/fixtures/au_500ms.jsonl:2-3`：mono +0.5s，wall +900.5s）。若为有意模拟 suspend 请加注释，否则会误导后续 clock/latency 复用。
- N5（carry）：一次 CLI 运行对每条记录做三次 `validate_sequence`（`models.py:281-284`、`grid.py:206`、`grid.py:154`，外加 `__main__.py:120` 触发）。20 条无影响，T-001 的 6 万+行应改为校验一次后复用。
- N6（新）：`grid.py:54` 硬编码 `- 8 * 3600`，与 `models.py:75` 重复；`models.EXCHANGE_TZ/EXCHANGE_OFFSET` 已存在，建议统一常量，避免时区假设变更时两处漂移。
- N7（新）：`README.md:23` 写“空 session windows → 1”，但空 sessions **文件**（`[]`）实际 exit 2，派生窗口为空才 exit 1；建议区分措辞。
- N8（新）：`tests/test_cli.py:175-178` 的安装后用例在未安装时静默 skip；gate 卡片应明确“先 install 再 pytest，该用例 skip 即视为 A2 未验证”。

## 6. 结论

`pass-with-issues`

- 未发现 blocking 问题：M1、M2 均已按上一轮建议关闭；S2/S3 与 N3/N4 关闭；S1/S4 仅余非阻塞边界（R-S1、R-S4）。
- Gate 前置条件（建议写入 `reports/GATE-T-002.md`）：全新 clone/worktree；不设置 `PYTHONPATH`；`python -m pip install -e ".[test]"`（离线 `--no-build-isolation`）；`python -m pytest -q`；`python -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl`；确认 `test_verify_without_pythonpath_after_editable_install` 实际执行而非 skip。
- R-S1、R-S4、R-S5 可作为 gate 前修复或记录为 gate 已知限制，由 `me` 决定。

本结论是评审意见，不是 approval。
