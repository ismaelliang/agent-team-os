# REVIEW-T-002

- Reviewer: reviewer
- Date: 2026-12-14
- Task: `tasks/T-002-workflow-demo.md`
- Range: `git diff 432ac97..HEAD`；commit `cda11ce`；7 files，+969 / -0
- Inputs: 任务卡；`docs/SPEC.md` §5/§6/§7/§10；`docs/adr/ADR-003-sampling-and-gaps.md`；`src/`；`tests/`；fixture
- Method: 静态审查。未运行 `pytest`，未运行 CLI（留给 gatekeeper）；A1/A2 的实跑证据仍待 gate。

## 1. 审查范围

| 文件 | 行数 | 审查重点 |
|---|---:|---|
| `pyproject.toml` | 18 | pytest 配置、打包/入口 |
| `src/qt_snapshot_recorder/__init__.py` | 29 | 导出面 |
| `src/qt_snapshot_recorder/models.py` | 277 | 字段契约、ISO/ns 转换、seq/mono 单调 |
| `src/qt_snapshot_recorder/grid.py` | 246 | 网格锚点、半开区间、休市排除、窗口校验 |
| `src/qt_snapshot_recorder/__main__.py` | 169 | A2 CLI 行为、退出码、JSON 摘要 |
| `tests/fixtures/au_500ms.jsonl` | 20 | 20 条确定性快照 + 1 个已知缺口 + 10:15–10:30 休市 |
| `tests/test_grid.py` | 210 | 验收覆盖度 |

## 2. 已核对且未发现缺陷的点

1. **500ms 网格与半开区间**：`grid.py:96-101` 强制窗口对齐绝对 epoch 网格（等价 exchange 时间 `.000/.500`）；`grid.py:157-178` 以 `[start, end)` 迭代并合并最大连续缺口；`grid.py:158-162` 按 `floor(exchange_ns / step) * step` 覆盖网格点。与 SPEC §7.2 一致。
2. **休市排除**：`derive_session_windows` 只生成 au session 候选窗口（`grid.py:210-239`），10:15–10:30 不落入任何窗口；`tests/test_grid.py:95-126` 的期望窗口与唯一缺口 `10:30:01.5–10:30:02.5` 自洽。
3. **seq/mono 单调性**：`models.py:223-240` 对输入顺序做严格递增校验；`audit_grid` 入口再次校验（`grid.py:150-152`），坏记录不会被静默跳过。fixture 的 `seq` 1..20、`recv_mono_ns` 每 500ms 递增，满足校验。
4. **ISO/纳秒转换**：`models.py:59-70` 用 `calendar.timegm` + 整数纳秒，无浮点；`parse_exchange_dt` 只接受显式 `+08:00`（`models.py:73-88`）；`validate()` 校验 `exchange_dt` 与 `quote.datetime` 为同一时刻（`models.py:180-186`）。测试覆盖了去偏移、非法日期、缺字段。
5. **CLI 代码路径（静态）**：`__main__.py:60-120` 在成功路径输出含 `records`、`gaps` 的 JSON；退出码 0/1/2 与 SPEC §10 的 `verify` 语义一致。实际可执行性见 M1。
6. **fixture/范围**：20 条记录、1 个 2 点缺口与任务卡一致；diff 只改产品 repo，未碰 `agent-team/`；仅 stdlib + pytest；commit message 说明了改动；未见 push 痕迹。
7. **A1 未执行**：按角色分工，`python -m pytest -q` 的结果以 gatekeeper 的 `evidence/T-002/` 为准。

## 3. must-fix

### M1 A2 命令在干净 checkout 中不可复现（blocking）

- 位置：`pyproject.toml:15-18`、`src/qt_snapshot_recorder/__main__.py:1`、`AGENTS.md:26-27`；任务卡 A2。
- 证据：仓库是 src-layout，根目录只有 `src/qt_snapshot_recorder/`；无顶层 `qt_snapshot_recorder` 包、无 `conftest.py`、无 `sitecustomize.py`、worktree 内无 `*.egg-info`（Glob 结果）。`pyproject.toml` 的 `pythonpath = ["src"]` 只对 pytest 生效，不影响 `python -m`。`README.md` 也没有安装/运行步骤。因此从 repo 根目录、未安装包、未设置 `PYTHONPATH` 的干净环境执行 A2：
  `python -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl`
  会得到 `No module named qt_snapshot_recorder`。fixture 使用相对路径，也说明预期 cwd 是 repo 根目录。
- 影响：gatekeeper 被要求在“干净环境”跑 A1/A2；A2 可能直接失败，或只能靠未记录的 `PYTHONPATH=src` 绕过，验收不可复现。这不否定 developer 本机自测，但验收命令必须是可重建的。
- 建议：二选一并写入 README/AGENTS 与 gate 前置步骤：
  1. `python -m pip install -e .`（无网络环境用 `--no-build-isolation`，需预装 `setuptools>=68`），然后原命令即可运行；
  2. 明确记录 `PYTHONPATH=src python -m qt_snapshot_recorder ...` 为验收命令（改任务卡需 planner/leader 批准）。
  另建议补一条 CLI 冒烟测试（见 S2），把该问题变成 CI 可发现项。

### M2 `symbol` 与 SPEC §5.1 的 `instrument_id` 不一致，且 T-001 兼容性声明不成立（blocking）

- 位置：`src/qt_snapshot_recorder/models.py:28-36`（`SNAPSHOT_FIELDS` 含 `symbol`）、`models.py:118`、`models.py:4-6`（docstring 声称“便于后续直接读取 T-001 的 snapshots.jsonl”）、`models.py:195-199`（缺字段报错）；fixture 全部使用 `symbol`。
- 证据：SPEC §5.1 的字段表（`docs/SPEC.md:72`）定义的是 `instrument_id`，全文没有 `symbol`。T-001 的 `snapshots.jsonl` 不会含 `symbol`，`from_dict` 会抛 `snapshot record missing fields: symbol`，CLI 以 exit 1 结束——与 docstring 的兼容性声明相反。developer 的 handoff（`bus/messages.jsonl:2`）也承认“字段名按任务接口用 `symbol`（对应 SPEC 的 `instrument_id`）”，但任务卡并没有定义 `symbol`；任务卡 Scope 明确要求“字段与 `docs/SPEC.md` §5.1 对齐的最小集”。
- 影响：直接复用到 T-001 数据会失败；字段名偏差会扩散到 fixture、CLI 输出和后续代码。当前 A1–A3 不受影响，因此如果只为 T-002 demo，可以降级；但它不能被当作已满足 §5.1 契约。
- 建议：优先改名为 `instrument_id` 并同步 fixture/tests/CLI；或同时接受 `instrument_id` 与 `symbol`（前者优先）并在代码/文档注明 T-002 本地别名；若坚持 `symbol`，删除 T-001 兼容性声明，并请 planner/leader 在 `DECISIONS.md` 记录偏差。若 `me` 明确接受该别名，M2 可降为 should-fix。

## 4. should-fix

### S1 派生窗口为空时 `verify` 静默通过

- 位置：`src/qt_snapshot_recorder/__main__.py:78-84`；`src/qt_snapshot_recorder/grid.py:229-246`。
- 证据：未传 `--sessions-file` 时窗口由 fixture 裁剪而来；若所有记录都落在 `closed` 时段（如只有 12:00 的记录），`derive_session_windows` 返回 `[]`，`audit_grid` 返回 `[]`，CLI 以 exit 0 输出 `records>0, gaps=[]`。所有窗口外的记录也被静默忽略。
- 影响：一次“没有审计任何网格点”的运行会被当成通过，违反“失败要响”。T-002 fixture 不受影响，但这是 A2 默认路径的边界风险。
- 建议：派生模式在 `windows == []` 时返回非 0 或明确告警；在 summary 中增加 `audited_points`/`records_outside_windows`；如果接受 full-session 审计，要求 `--sessions-file` 或新增 `--full-sessions`。

### S2 CLI/A2 没有测试覆盖

- 位置：`tests/test_grid.py`（全文件无 `__main__`/`main`/`subprocess` 调用）。
- 证据：A2 是命令行验收，但 pytest 只测函数；argparse 接线、JSON 的 `records`/`gaps` 键、退出码都没有回归保护。M1 这类导入问题本来可以由一条 CLI 测试发现。
- 建议：新增一条 `subprocess` 测试，按验收命令运行并断言 exit 0 + JSON 含 `records`/`gaps`；再补缺文件（exit 2）、坏 JSON（exit 2）、契约违反（exit 1）各一条。

### S3 半开边界、off-grid、夜盘和 ISO 往返缺少测试

- 位置：`tests/test_grid.py:48-55`（无缺口用例的最后一条记录在 `end` 前 500ms，未覆盖“快照正好落在 end 必须被排除”）、`tests/test_grid.py:58-92`（无 off-grid 用例）、`tests/test_grid.py:95-126`（无夜盘跨午夜用例）。
- 证据：当前实现对上述语义是正确的，但没有测试钉住：a) `exchange_ns == end_ns` 的快照不能覆盖窗口内网格点；b) `start_ns+100ms` 的 off-grid 快照应覆盖 `floor` 点；c) `start_ns-100ms` 不应覆盖；d) `derive_session_windows` 对 23:00/01:00 的夜盘跨日行为；e) `format_exchange_ns(parse_exchange_dt(x))` 往返和 9 位小数。
- 建议：补上述 5 个断言。它们属于任务重点（半开区间/网格锚点），不是风格问题。

### S4 `json.loads` 接受 `NaN`/`Infinity`

- 位置：`src/qt_snapshot_recorder/models.py:258`。
- 证据：Python `json.loads` 默认接受 `NaN`/`Infinity`；SPEC §5.3 要求非有限值在录制时编码为 `null` 并记录到 `quote_nonfinite_fields`，序列化使用 `allow_nan=False`。因此含 `NaN` 的非法 fixture 会通过 `validate()` 并在审计中被静默接受。
- 建议：`json.loads(line, parse_constant=...)` 抛 `FixtureInputError`，并补一条测试。该问题不阻塞 T-002 fixture，但违反“契约不符要报错”。

## 5. nit

- N1 `--gap-reason` 暴露 `unknown` 且仍 exit 0（`__main__.py:149-157`）。SPEC §7.3 规定 `unknown` 不允许通过（audit exit 3）。T-002 的 `verify` 未实现归因，但建议移除 `unknown` 选项或在选中时返回非 0，避免被误用为“通过”。
- N2 fixture 的 `recv_mono_ns` 与 `recv_wall_ns` 在 15 分钟休市期间不同步（seq 2→3：mono +0.5s，wall +900.5s，见 `tests/fixtures/au_500ms.jsonl:2-3`）。若是有意模拟 suspend 需注释；否则后续 clock/latency 复用会被误导。
- N3 `_session_ns` 用 `int(moment.timestamp())`（`grid.py:50-53`）以浮点截断；默认时段是整秒，当前无影响，但自定义带小数秒的 `day_sessions` 会被静默截断不足 1 秒。建议改用与 `models.py` 一致的整数运算。
- N4 `load_session_windows` 只捕获 `JSONDecodeError`（`__main__.py:31-36`）；非法 UTF-8 会以 `ValueError` 被归为 contract violation（exit 1），按语义应属于输入错误（exit 2）。低风险。
- N5 CLI 路径对同一批记录做了三次 `validate_sequence`（`__main__.py:63`、`derive_session_windows`、`audit_grid`），每条记录会重复解析 ISO/quote 时间；T-002 数据量无影响，T-001 的 6 万+行可考虑一次校验后复用结果。

## 6. 结论

`blocked`

M1（A2 在干净环境不可复现）和 M2（字段名偏离 SPEC §5.1 / T-001 兼容性声明不成立）未关闭前，不建议进入 gate。S1–S4 建议在本轮一并修掉；若 `me` 明确接受 `symbol` 别名并把安装/`PYTHONPATH` 步骤写入 gate 约定，M2/M1 可降级，届时结论可转为 `pass-with-issues`。

本结论是评审意见，不是 approval。
