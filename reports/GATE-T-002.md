# GATE-T-002 — T-002 独立门禁报告

- date: 2026-12-14
- gatekeeper: gatekeeper
- task: `tasks/T-002-workflow-demo.md`
- owner: developer
- commit: `febfee0dde9ae600e91191f6f6f847a68cdbb217` (`febfee0`)
- branch: `feat/T-002`（干净 clone 中 detached HEAD）
- source repo: `/home/lyc/ai-usage/qt-snapshot-recorder`
- clean clone: `/tmp/t002-gate`
- isolated venv: `/tmp/t002-gate-venv`（Python 3.12.13，pytest 9.2.0，qt-snapshot-recorder 0.1.0）
- fixture sha256: `3b374559392f0578733e01e1f858f8a368b1b78267a928849e1bd871be90ed3c`
- **结论：`pass`**（这是门禁证据，不是 approval；合入/发布由 me / leader 决定）

## 1. 结论摘要

T-002 在干净 clone 的 `febfee0` 上通过 A1/A2/A3/A4/A6 的可执行检查，未发现阻断项：

- **A1**：`python -m pytest -q` → exit 0，**28 passed，0 failed，0 skipped**。
- **A2**：`pip install -e '.[test]'` → exit 0；未设置 `PYTHONPATH` 时
  `python -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl`
  → exit 0，stdout 为合法 JSON（含 `records`、`gaps`）；A2 回归测试
  `test_verify_without_pythonpath_after_editable_install` **实际执行并通过，未 skip**。
- **A3**：10:15–10:30 休市未计入任何审计窗口；已知缺口被识别为
  10:30:01.500–10:30:02.500，`missing_points=2`。独立 stdlib 复核一致。
- **A4**：运行时仅标准库；pytest 只在 `test` extra 中；`[project].dependencies = []`。
- **A6**：空 session windows（`[]`）→ exit 2 + 明确 stderr，未静默 exit 0。
- 门禁未修改代码、未 push、未提交；clone 的 tracked tree 保持干净。

## 2. 检查项 / 命令 / 结果 / 证据

以下命令均在 `cwd=/tmp/t002-gate`、`PYTHONPATH=<unset>` 下执行；`python` 指
`/tmp/t002-gate-venv/bin/python`（安装命令另见证据文件中的完整解释器路径）。

| 检查项 | 命令 | 结果 | 证据 |
|---|---|---|---|
| Clone / checkout | `git clone ... /tmp/t002-gate`；`git checkout febfee0`；`git rev-parse HEAD` | HEAD=`febfee0…b217`；`status --porcelain` 为空 | `evidence/T-002/01-clone-check.txt` |
| A2 安装 | `python -m pip install -e .[test]` | exit 0；editable location=`/tmp/t002-gate` | `evidence/T-002/02-pip-install.txt` |
| A1 全量测试 | `python -m pytest -q` | exit 0；**28 passed；0 skipped** | `evidence/T-002/03-pytest.txt` |
| A2 定点回归 | `python -m pytest -q -v tests/test_cli.py::test_verify_without_pythonpath_after_editable_install` | collected 1；**1 passed；0 skipped** | `evidence/T-002/04-a2-focused-test.txt` |
| A2 verify CLI | `python -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl` | exit 0；stderr 空；`records=20`、`gaps=1` | `evidence/T-002/05-verify.txt` |
| A3 独立复核 | `python evidence/T-002/tools/independent_gap_check.py` | PASS；1 个缺口 / 2 点；休市 0 条记录 | `evidence/T-002/09-independent-gap-check.txt` |
| A6 空窗口 | `python -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl --sessions-file /home/lyc/ai-usage/agent-team/evidence/T-002/inputs/empty_sessions.json` | **exit 2**；stderr 非空 | `evidence/T-002/08-a6-empty-sessions.txt` |
| A4 依赖 | `pyproject.toml` + `src/`、`tests/` import 检查 | 运行时 stdlib；pytest 仅测试依赖 | `evidence/T-002/11-a4-dependency-check.txt` |
| Fixture 哈希 | `python -c "hashlib.sha256(...)"` | 7419 bytes / 20 行 / sha256 见上 | `evidence/T-002/06-fixture-sha256.txt` |
| 版本 | venv `importlib.metadata` + `pip show` | Python 3.12.13 / pytest 9.2.0 / 包 0.1.0 / pip 25.0.1 | `evidence/T-002/07-versions.txt` |
| 运行后 clone 状态 | `git status --porcelain`；`git diff --stat` | tracked tree 无变化；仅有 gitignored 缓存 | `evidence/T-002/10-clone-status-after.txt` |

## 3. 环境与隔离说明

- 共享 conda 环境 `qt2026` 中已存在 developer 的 editable 安装，指向
  `/home/lyc/ai-usage/qt-snapshot-recorder/.worktrees/T-002`。若直接在该环境执行
  `pip install -e`，会覆盖 developer 的环境。因此门禁创建独立 venv
  `/tmp/t002-gate-venv`（未使用 `--system-site-packages`），在 clone 内执行同一
  `pip install -e .[test]`。
- 该 venv 无法回退到 conda 里的包；`test_verify_without_pythonpath_after_editable_install`
  的子进程使用 venv 解释器且移除 `PYTHONPATH`，只能通过 `/tmp/t002-gate` 的
  editable 安装解析包，A2 的独立性成立。
- 统一通过 `evidence/T-002/tools/run_in_venv.py` 执行验收命令：固定 cwd、显式移除
  `PYTHONPATH`、记录 exit code 与完整 stdout/stderr。
- 门禁只读源码；未修改代码、未提交、未 push。源 repo 未配置远端，clone 的
  origin 是本地路径。

## 4. 失败项与复现命令

无失败项。

复现整套门禁（在任意干净目录）：

```bash
git clone /home/lyc/ai-usage/qt-snapshot-recorder /tmp/t002-gate
git -C /tmp/t002-gate checkout febfee0
python -m venv /tmp/t002-gate-venv
python -m pip --python /tmp/t002-gate-venv/bin/python install -e '/tmp/t002-gate[test]'
python /home/lyc/ai-usage/agent-team/evidence/T-002/tools/run_in_venv.py /tmp/t002-gate -m pytest -q
python /home/lyc/ai-usage/agent-team/evidence/T-002/tools/run_in_venv.py /tmp/t002-gate -m pytest -q -v tests/test_cli.py::test_verify_without_pythonpath_after_editable_install
python /home/lyc/ai-usage/agent-team/evidence/T-002/tools/run_in_venv.py /tmp/t002-gate -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl
python /home/lyc/ai-usage/agent-team/evidence/T-002/tools/run_in_venv.py /tmp/t002-gate -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl --sessions-file /home/lyc/ai-usage/agent-team/evidence/T-002/inputs/empty_sessions.json   # 期望 exit 2
python /home/lyc/ai-usage/agent-team/evidence/T-002/tools/independent_gap_check.py
```

注：若 `/tmp/t002-gate` 或 `/tmp/t002-gate-venv` 已存在，先删除再重跑；本次开始时
`/tmp/t002-gate` 不存在，无需删除。

## 5. 范围与已知限制

- T-002 是“走通 agent 工作流”的最小模块，**不是 T-001 交付**；未做 tqsdk 接入、
  实时录制、Parquet/manifest、崩溃恢复、日切对账与部署验收。
- T-002 无事件日志，缺口原因统一为 `feed_silence`；缺口语义归因不在门禁职责内。
- 交易日历/节假日未纳入；窗口来自 T-002 内置 au 时段模板对 fixture 的裁剪，属于
  T-002 便利行为。
- 门禁 venv 的 pytest 为 9.2.0（`pytest>=8` 的解析结果）；developer 本地环境为
  8.3.5。本次门禁不声称验证了 8.3.5。
- A5 的“不 push”：源 repo 没有配置远端；本次门禁未执行任何 push。
- 本报告是证据，不是 approval。commit 变更后必须重跑全部门禁，不能只跑失败项。

## 6. 证据清单

- `evidence/T-002/01-clone-check.txt` — clone、checkout、HEAD、干净状态、commit 范围
- `evidence/T-002/02-pip-install.txt` — venv 隔离说明、`pip install -e .[test]` 输出、安装元数据
- `evidence/T-002/03-pytest.txt` — A1 全量 pytest（28 passed / 0 skipped）
- `evidence/T-002/04-a2-focused-test.txt` — A2 回归测试实际执行（1 passed）
- `evidence/T-002/05-verify.txt` — 无 PYTHONPATH 的 verify 输出（A2/A3）
- `evidence/T-002/06-fixture-sha256.txt` — fixture 大小与 sha256
- `evidence/T-002/07-versions.txt` — Python / pytest / 包 / pip 版本
- `evidence/T-002/08-a6-empty-sessions.txt` — A6 空窗口 fail-loud（exit 2）
- `evidence/T-002/09-independent-gap-check.txt` — 独立 stdlib 缺口复核
- `evidence/T-002/10-clone-status-after.txt` — 运行后 clone 状态
- `evidence/T-002/11-a4-dependency-check.txt` — A4 依赖检查
- `evidence/T-002/inputs/empty_sessions.json` — A6 负例输入
- `evidence/T-002/tools/run_in_venv.py` — 门禁执行包装器（固定 cwd、移除 PYTHONPATH）
- `evidence/T-002/tools/independent_gap_check.py` — 不 import 被测包的独立复核脚本
