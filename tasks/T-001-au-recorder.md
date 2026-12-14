# T-001 au 500ms 快照录制器

Status: planning
Owner: planner（规划）→ developer（实现）
Reviewer: reviewer
Gate: gatekeeper
Worktree: `../qt-snapshot-recorder/.worktrees/T-001`

## Goal

订阅 tqsdk 的 au 主连行情，以 500ms 为语义节奏录制**全字段原始快照**，记录交易所时间、本地接收墙钟时间、本地单调时钟时间与订阅元数据；原始数据 append-only 落 JSONL，日切生成 Parquet 与 manifest；最终在服务器上 7×24 运行并通过验收。

## 已确认决策（人类）

1. 第一批只做 **au 单品种最小闭环**。
2. 每条快照录制 **Quote 全字段 + 本地时间 + 订阅元数据**。
3. 落盘形态：**原始 JSONL（append-only）+ 日切 Parquet + manifest/checksum**。
4. 部署：**先本地跑通，产出 systemd/Docker 部署件与 runbook，再上服务器**。

## Scope

- 品种：`KQ.m@SHFE.au`（主连）；记录其 `underlying_symbol`。
- 采样：事件驱动原始记录（tqsdk 每 500ms 更新），另做 500ms 网格审计。
- 字段：Quote 全部 72 字段 + `recv_wall_ns` / `recv_mono_ns` / `recv_iso` / `seq` / `session` / `trading_day` / `underlying_symbol` / `connection_id`。
- 存储：`data/raw/<symbol>/trading_day=YYYY-MM-DD/*.jsonl`；`data/parquet/...`；`manifest.json`。
- 运行：单进程；TqApi `wait_update` 循环 + 写线程/队列；SIGTERM 优雅退出。
- 验收：见下。

## Non-goals

- 不下单、不连实盘账户、不做策略/PnL。
- 不做多品种/多市场（留扩展点）。
- 不做 tick 级逐笔（tqsdk Quote 是 500ms 快照，不是逐笔）。
- 不做长期数据湖/查询服务。

## Acceptance（必须可执行）

- **A1 实时性**：交易时段连续运行 ≥10 分钟，`recv_wall_ns` 与交易所时间差的中位数 ≤ 2s（本机网络条件下），且每 500ms 网格有记录或显式缺口。
- **A2 完整性**：每条记录包含 Quote 全字段 + 本地时间 + `underlying_symbol` + `seq`；字段缺失即失败。
- **A3 时间语义**：`recv_mono_ns` 严格递增；`recv_wall_ns` 与 NTP 状态一起记录；时钟异常要标记。
- **A4 缺口审计**：按交易时段生成 500ms 网格；休市/节假日不计缺口；每个缺口有 start/end/reason。
- **A5 崩溃恢复**：`kill -9` 后重启，JSONL 最多丢最后一条不完整行；启动时截断并记录 `.corrupt` 证据；已写数据不重复/不覆盖。
- **A6 日切与对账**：同一交易日 JSONL 行数 == Parquet 行数；manifest 的 sha256 与文件一致；换月事件被记录。
- **A7 运行与部署**：systemd 服务开机自启、崩溃自动重启；`healthcheck` 在数据新鲜度 <5s 时返回 0；30 分钟服务器验收通过。
- **A8 回放测试**：用固定 fixture 回放，输出确定；网格审计、去重、日切、崩溃恢复测试全绿。

## Deliverables

- `docs/SPEC.md`、`docs/adr/ADR-001..005.md`
- `src/qt_snapshot_recorder/`、`tests/`
- `config/recorder.example.yaml`
- `deploy/systemd/`、`deploy/runbook.md`
- `reports/PLAN-001.md`、`reviews/REVIEW-T-001.md`、`reports/GATE-T-001.md`、`reports/DELIVERY-001.md`
- `evidence/T-001/`：实盘 10 分钟运行、崩溃恢复、服务器 30 分钟验收

## Open questions（默认值，待 planner 与人确认）

1. **事件驱动 vs 固定网格**：默认事件驱动原始 + 网格审计（原始优先，不伪造行情）。
2. **日切键**：默认 `trading_day`；夜盘归属下一交易日；周末/节假日按最小规则，后续接交易日历。
3. **换月**：默认记录 `underlying_symbol` 变化并写换月事件；是否自动切订阅由 ADR-004 决定。
4. **保留策略**：默认 raw 30 天、parquet 365 天；可配置。
5. **服务器**：默认 Linux + systemd + chrony；容器化作为备选。

> planner 默认值与影响分析见 `../qt-snapshot-recorder/docs/SPEC.md` §13；
> 其中交易日历（Q1）、时钟护栏（Q6）、换月验收（Q4）对应 `reports/PLAN-001.md` D1–D3，待 leader 决定。

## Links

- Team: `../agent-team/TEAM.md`, `../agent-team/PROTOCOL.md`
- Knowledge: `../agent-team/KNOWLEDGE.md` K-001..K-006
- QT2026 reference: `/home/lyc/QT2026/.cursor/skills/tqsdk-trading-and-data/`
- Planner outputs（2026-12-14，待 leader 批准）：
  - SPEC: `../qt-snapshot-recorder/docs/SPEC.md`
  - ADR-001..005: `../qt-snapshot-recorder/docs/adr/`
  - Plan: `../agent-team/reports/PLAN-001.md`
