# T-002 走通 agent 工作流：最小可验证模块

Status: ready
Owner: developer
Reviewer: reviewer
Gate: gatekeeper
Worktree: `../qt-snapshot-recorder/.worktrees/T-002`

## Goal

实现一个不依赖 tqsdk 的最小模块：`QuoteSnapshot` 数据类 + 500ms 网格缺口审计，附带确定性 fixture 和 pytest。**本项目只为走通 agent 工作流，不作为 T-001 交付**。

## Scope

- `src/qt_snapshot_recorder/__init__.py`
- `src/qt_snapshot_recorder/models.py`：`QuoteSnapshot` dataclass；字段与 `docs/SPEC.md` §5.1 对齐的最小集：`instrument_id`、`underlying_symbol`、`exchange_dt`、`recv_wall_ns`、`recv_mono_ns`、`seq`、`quote`；`validate()` 缺字段/非递增 seq 时抛错。
- `src/qt_snapshot_recorder/grid.py`：`audit_grid(snapshots, session_windows, step_ms=500)`；返回 gaps（start/end/reason）；休市窗口不计缺口。
- `tests/fixtures/au_500ms.jsonl`：20 条确定性快照，含 1 个已知缺口。
- `tests/test_grid.py`：至少 4 个用例（无缺口、单缺口、休市排除、seq 非递增报错）。
- `pyproject.toml`：最小 pytest 配置，`pythonpath = ["src"]`。
- CLI：`python -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl` 输出 JSON 摘要（records/gaps）。

## Non-goals

- 不接 tqsdk、不做实时录制、不做 Parquet/manifest、不做部署。
- 不修改 `agent-team/` 共享文档。
- 不提交凭证、不 push。

## Acceptance

- **A1** `python -m pytest -q` 全绿。
- **A2** 在干净 checkout 下可复现：`python -m pip install -e .` 后 `python -m qt_snapshot_recorder verify --fixture tests/fixtures/au_500ms.jsonl` 输出合法 JSON，含 `records` 与 `gaps`；不得依赖 pytest 的 `pythonpath` 或预先设置 `PYTHONPATH`。
- **A6** 空 session windows 必须 fail-loud（非 0 退出），不得静默 exit 0。
- **A3** fixture 中 10:15–10:30 休市不计为缺口；已知缺口被正确识别。
- **A4** 仅用 Python 标准库 + pytest，无网络依赖。
- **A5** 一个 worktree 内完成，commit 信息说明改了什么；不 push。

## Handoff

1. developer 在 worktree 完成实现 + 自测，commit。
2. reviewer 独立读 diff，输出 `reviews/REVIEW-T-002.md`（只提问题，不点通过）。
3. gatekeeper 在干净环境跑 A1/A2，输出 `reports/GATE-T-002.md` + `evidence/T-002/`。
4. reporter 写 `reports/PROGRESS-002.md`，发一屏卡片 + 文件到飞书群。
5. leader 在飞书回复“批准/修改/拒绝”；me 记录审批并决定是否合并。

## Links

- SPEC：`../qt-snapshot-recorder/docs/SPEC.md`
- Task board：`BOARD.md`
- Protocol：`PROTOCOL.md`
