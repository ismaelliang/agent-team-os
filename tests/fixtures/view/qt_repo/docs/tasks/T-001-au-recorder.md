# T-001 au 500ms 快照录制器

Status: planning
Owner: planner（规划）→ developer（实现）
Reviewer: reviewer
Gate: gatekeeper
Worktree: `.worktrees/T-001`

## Goal

订阅 tqsdk 的 au 主连行情，以 500ms 为语义节奏录制全字段原始快照，并在服务器上 7×24 运行通过验收。

## Scope

- 品种：`KQ.m@SHFE.au`（主连）；记录其 `underlying_symbol`。
- 采样：事件驱动原始记录 + 500ms 网格审计。
- 存储：原始 JSONL + 日切 Parquet + manifest。

## Non-goals

- 不下单、不连实盘账户、不做策略/PnL。
- 不做多品种/多市场。

## Acceptance（必须可执行）

- **A1 实时性**：交易时段连续运行 ≥10 分钟，延迟中位数 ≤2s。
- **A2 完整性**：每条记录包含 Quote 全字段 + 本地时间 + `underlying_symbol` + `seq`。
- **A3 时间语义**：`recv_mono_ns` 严格递增；时钟异常要标记。
- **A4 缺口审计**：按交易时段生成 500ms 网格；休市/节假日不计缺口。
- **A5 崩溃恢复**：`kill -9` 后重启最多丢最后一条不完整行。
- **A6 日切与对账**：JSONL 行数 == Parquet 行数；manifest sha256 一致。
- **A7 运行与部署**：systemd 服务崩溃自动重启；healthcheck 数据新鲜度 <5s 返回 0。
- **A8 回放测试**：固定 fixture 回放输出确定；网格、去重、日切、恢复测试全绿。

## Open questions（默认值，待 leader 决定）

1. **D1 交易日历 / 节假日数据源**：默认周一至周五 + 手工 `calendar.holidays`。
2. **D2 时钟护栏强度**：默认 NTP 未同步拒绝启动。
3. **D3 换月验收方式**：默认 fixture 模拟 rollover + 运行期监控。

## Links

- SPEC：`docs/SPEC.md`
- Knowledge：`docs/KNOWLEDGE.md`
- Plan：`docs/plans/PLAN-001.md`
- ADR：`docs/adr/`、`docs/adr/ADR-001-time-semantics.md`
