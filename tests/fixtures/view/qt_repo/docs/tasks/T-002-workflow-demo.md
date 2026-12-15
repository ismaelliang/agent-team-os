# T-002 走通 agent 工作流：最小可验证模块

Status: ready
Owner: developer
Reviewer: reviewer
Gate: gatekeeper
Worktree: `.worktrees/T-002`

## Goal

实现一个不依赖 tqsdk 的最小模块：`QuoteSnapshot` 数据类 + 500ms 网格缺口审计，附带确定性 fixture 和 pytest。本项目只为走通 agent 工作流，不作为 T-001 交付。

## Scope

- `src/qt_snapshot_recorder/models.py`：`QuoteSnapshot` dataclass 与字段校验。
- `src/qt_snapshot_recorder/grid.py`：`audit_grid(snapshots, session_windows, step_ms=500)`。
- `tests/fixtures/au_500ms.jsonl` 与 `tests/test_grid.py`。

## Non-goals

- 不接 tqsdk、不做实时录制、不做 Parquet/manifest、不做部署。
- 不修改 `agent-team-os` 共享文档；不提交凭证、不 push。

## Acceptance

- **A1** `python -m pytest -q` 全绿。
- **A2** 干净 checkout 下 `pip install -e .` 后可复现 CLI JSON 输出。
- **A3** 10:15–10:30 休市不计为缺口；已知缺口被正确识别。
- **A4** 仅用 Python 标准库 + pytest，无网络依赖。
- **A5** 一个 worktree 内完成，commit 信息说明改了什么；不 push。
- **A6** 空 session windows 必须 fail-loud（非 0 退出），不得静默 exit 0。

## Links

- SPEC：`docs/SPEC.md`
