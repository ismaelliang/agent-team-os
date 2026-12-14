# Task Board

> 单写者：reporter（或 `teamctl board sync`）。agent 不直接编辑本文件。

| Task | Title | Status | Owner | Reviewer | Gate | Latest artifact |
|---|---|---|---|---|---|---|
| T-001 | au 500ms 快照录制器 | planning | planner → developer | reviewer | gatekeeper | [docs/tasks/T-001-au-recorder.md](https://github.com/ismaelliang/qt-snapshot-recorder/blob/develop/docs/tasks/T-001-au-recorder.md) |

## 状态图例

`planning` → `ready` → `doing` → `review` → `gate` → `done`

异常：`blocked`（等待人/外部依赖）

## 本周期重点

1. planner 产出 SPEC / ADR / 计划卡（PLAN-001）。
2. leader 批准计划后，developer 开始 T-001 的 Slice 1。
3. gatekeeper 先搭好回放与验收门禁，再允许业务代码合入。
