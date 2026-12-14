# PLAN-001 T-001 au 500ms 快照录制器

Status: **待 leader 批准**（v1，2026-12-14）
Author: planner
Task: `tasks/T-001-au-recorder.md`
Spec: `../qt-snapshot-recorder/docs/SPEC.md`
ADRs: `../qt-snapshot-recorder/docs/adr/ADR-001..005.md`
Approval required: **yes**（leader：计划 + D1–D3）

## 1. 目标与范围

用 `KQ.m@SHFE.au` 录制 au 主连的 500ms 全字段快照：exchange / wall / mono 三时钟 + 订阅元数据；
原始 JSONL append-only，按 `trading_day` 日切出 Parquet + manifest；
独立 500ms 网格审计（休市不算缺口）；单进程 + systemd 7×24，最终服务器验收。

不做：下单/策略/PnL、多品种、逐笔、数据湖、自动删除历史数据。

## 2. 任务分解（5 个 slice）

| Slice | 内容 | Owner | Reviewer | Gate | 验收 | 依赖 |
|---|---|---|---|---|---|---|
| S1 录制核心 | 配置校验、TqApi 认证/订阅、全字段采集、三时钟、JSONL snapshots/events、seq、SIGTERM、尾部恢复 | developer | reviewer | gatekeeper | A2、A3（本地）、A5（单测）、A8（记录契约用例） | SPEC/ADR 批准；K-001/K-002 |
| S2 日历/时段/缺口审计 | trading_day/session 推导、500ms 网格、gaps.jsonl + summary、节假日表 | developer | reviewer | gatekeeper | A4、A8（10:15 休市/夜盘跨日/周末用例） | S1 |
| S3 日切/Parquet/manifest | finalize（幂等、revision/history）、Parquet schema、sha256/行数对账、`verify --manifest`、换月事件 fixture | developer | reviewer | gatekeeper | A6、A8（对账/换月用例） | S1、S2 |
| S4 韧性/健康/部署件 | 重连与停滞检测、health/healthcheck、systemd unit+timer、runbook、磁盘告警、保留配置 | developer | reviewer | gatekeeper | A7（本地 systemd）、A5（kill -9）、A3（NTP 路径） | S1–S3 |
| S5 验收证据 | 真实 fixture、pytest 全绿、实盘 10 分钟、崩溃演练、服务器 30 分钟、evidence 包（gatekeeper 独立复跑） | developer | reviewer | gatekeeper | A1、A5、A7、A8 端到端 | S1–S4 |

里程碑建议：

- **M1** S1+S2 完成 → 内部 gate（录制 + 审计可用）；
- **M2** S3+S4 完成 → 本地/准生产可跑；
- **M3** S5 证据齐 → reporter 出 DELIVERY-001，leader 批准交付。

工作区：`../qt-snapshot-recorder/.worktrees/T-001`；一个 slice 一个 commit（约 1–1.5k 行，AGENTS.md 红线 7）。

## 3. 架构决策（均已写 ADR，待批）

| ADR | 决策 | 备选（已否决/保留） |
|---|---|---|
| ADR-001 | exchange + wall + mono 三时钟 + NTP 状态；mono 严格递增；未同步默认拒绝启动 | 只记交易所时间；PTP |
| ADR-002 | 原始 JSONL（per_record fsync）+ 日切 Parquet + manifest（revision/history） | 纯 JSONL；流式 Parquet；SQLite |
| ADR-003 | 事件驱动原始 + 独立 500ms 网格审计；缺口归因 6 类；`unknown` 不允许 | 固定网格补行；记录端插空 |
| ADR-004 | 保持 `KQ.m`，逐快照记录 `underlying_symbol`，变化写 rollover 事件；换月用 fixture 验收 | 自判主力重订阅；双订阅 |
| ADR-005 | Linux + systemd + chrony；unit + healthcheck/finalize timer + runbook；Docker 备选不阻塞 | Docker 优先；cron |

## 4. 风险与缓解（Top 5）

| 风险 | 影响 | 缓解 |
|---|---|---|
| R-003 交易日历/节假日缺失（Q1） | 夜盘/节假日分区错 → A4/A6 假通过 | S2 fixture 覆盖周末跨日；`calendar.holidays` 可配置；Q1 交 leader 定 |
| R-008 休市误判为缺口 | 假告警/错误验收 | 时段表含 10:15–10:30；audit 只对 session 生成网格；A4 用例 |
| R-004 主连换月 | 换月附近数据接续不明 | 逐快照 `underlying_symbol` + rollover 事件；实盘换月监控，不承诺零缺口 |
| R-002 服务器时钟漂移 | 本地时间不可信 | 启动 NTP 检查（默认 fail-fast）+ 每条 `clock_status`；runbook 要求 chrony |
| R-001 tqsdk 连接不稳定 | 数据缺口 | 重连退避 + 连接事件 + 停滞检测 + 缺口归因 `reconnect` |

新增风险建议（请 me 登记 `RISKS.md`）：

- **R-009 tqsdk schema 漂移**（72 字段 [K-002] 随版本变化）：`quote_schema` 基线 + `schema_change` 事件；删除必需字段即失败。
- 注：磁盘增长已由 R-005 覆盖（约 100–200 MB/日 raw，量级估算）。

## 5. 需要 leader 决定什么（3 条）

1. **D1 交易日历/节假日数据源（Q1）**：接受“周一至周五 + 手工 `calendar.holidays`”作为 T-001 规则，还是本期就要求接入官方交易日历？——影响 A4/A6 的验收定义与交付时间。
2. **D2 时钟护栏强度（Q6）**：NTP 未同步时**拒绝启动**（默认，安全）还是仅标记并降级 health（可用性优先）？——影响服务器前置条件与 A7 验收。
3. **D3 换月验收方式（Q4）**：T-001 接受 fixture 模拟 rollover + 运行期监控，还是必须实盘观测一次换月后才交付？——后者交付时间不可控。

> 部署形态按任务卡默认执行：systemd 优先、Docker 备选、chrony 必查（ADR-005）；如 leader 要求容器化为 gate 条件，请明确。

## 6. 下一步（批准后）

1. leader 批准 PLAN-001 + D1–D3 → planner 更新任务卡 status `ready`、DECISIONS 状态；
2. reporter 更新 `BOARD.md`；
3. developer 从 S1 开始（worktree，先跑通真实连接与 schema 探针，回填 Q2/Q3/Q5）；
4. gatekeeper 先搭 `pytest`/`verify`/`audit` 门禁骨架，再允许 S1 合入。

## 7. 计划产物与证据

- 本计划：`reports/PLAN-001.md`
- SPEC：`../qt-snapshot-recorder/docs/SPEC.md`
- ADR-001..005：`../qt-snapshot-recorder/docs/adr/`
- 索引：`DECISIONS.md`
- 说明：本轮只产出规划文档，未写业务代码、未运行产品测试、未 commit；实现证据由 S1–S5 提供。
