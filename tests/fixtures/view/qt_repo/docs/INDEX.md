# qt-snapshot-recorder — 项目总计划 & 代号索引

> Fixture 最小索引（离线测试用）；结构对齐真实 `docs/INDEX.md`。

## 项目目标

- **T-001**：au 500ms 快照录制器（主交付；当前 `planning`，等待 PLAN-001 + T-001/D1–D3 批准）
- **T-002**：走通 agent 工作流的最小可验证模块（演示模块；`v0.1.0` 已发布；**不是** T-001 交付）

<a id="t-001"></a>
## T-001 · au 500ms 快照录制器

- 任务卡：[tasks/T-001-au-recorder.md](tasks/T-001-au-recorder.md)
- 计划：[plans/PLAN-001.md](plans/PLAN-001.md)
- 当前状态：`planning`；S1–S5 未开始。

### Slices（T-001）

<a id="t-001-s1"></a>
- **T-001/S1 录制核心** — 配置校验、TqApi 认证/订阅、全字段采集、三时钟、JSONL
<a id="t-001-s2"></a>
- **T-001/S2 日历/时段/缺口审计** — trading_day/session 推导、500ms 网格、休市排除
<a id="t-001-s3"></a>
- **T-001/S3 日切/Parquet/manifest** — 幂等 finalize、sha256/行数对账、换月事件
<a id="t-001-s4"></a>
- **T-001/S4 韧性/健康/部署件** — 重连、healthcheck、systemd、runbook
<a id="t-001-s5"></a>
- **T-001/S5 验收证据** — 实盘 10 分钟、kill -9、服务器 30 分钟、evidence 包

### Decisions（T-001，`plans/PLAN-001.md` §5）

<a id="t-001-d1"></a>
- **T-001/D1 交易日历 / 节假日数据源** — 周一至周五 + 手工 holidays vs 接官方交易日历
<a id="t-001-d2"></a>
- **T-001/D2 时钟护栏强度** — NTP 未同步拒绝启动 vs 仅标记并降级 health
<a id="t-001-d3"></a>
- **T-001/D3 换月验收方式** — fixture 模拟 rollover + 运行期监控 vs 实盘观测一次

<a id="t-002"></a>
## T-002 · 走通 agent 工作流：最小可验证模块

- 任务卡：[tasks/T-002-workflow-demo.md](tasks/T-002-workflow-demo.md)
- 门禁：[reports/GATE-T-002.md](reports/GATE-T-002.md) · 评审：[reviews/REVIEW-T-002.md](reviews/REVIEW-T-002.md)
- 说明：T-002 是流程演示模块，不是 T-001 交付。

### Decisions（T-002，G0 文档 §7）

<a id="t-002-d1"></a>
- **T-002/D1 快照标识字段** — `instrument_id` vs `symbol` 别名
<a id="t-002-d2"></a>
- **T-002/D2 审计窗口来源** — 按 fixture 跨度派生 vs 强制 `--sessions-file`
<a id="t-002-d3"></a>
- **T-002/D3 缺口原因** — `feed_silence` vs `unknown` + fail

## ADRs

<a id="adr-001"></a>
- **ADR-001 时间语义**：exchange / wall / monotonic — [ADR-001-time-semantics.md](adr/ADR-001-time-semantics.md)
<a id="adr-002"></a>
- **ADR-002 原始存储**：JSONL + 日切 Parquet — [ADR-002-storage-layout.md](adr/ADR-002-storage-layout.md)
<a id="adr-003"></a>
- **ADR-003 采样语义**：事件驱动原始 + 网格审计 — [ADR-003-sampling-and-gaps.md](adr/ADR-003-sampling-and-gaps.md)
<a id="adr-004"></a>
- **ADR-004 主连换月与订阅** — [ADR-004-rollover.md](adr/ADR-004-rollover.md)
<a id="adr-005"></a>
- **ADR-005 部署与进程守护** — [ADR-005-deployment.md](adr/ADR-005-deployment.md)

## Risks（项目）

<a id="r-001"></a>
- **R-001** tqsdk 免费行情连接不稳定
<a id="r-002"></a>
- **R-002** 服务器时钟漂移
<a id="r-003"></a>
- **R-003** 夜盘跨日/节假日归属错误
<a id="r-004"></a>
- **R-004** 主连换月导致 symbol 变化
<a id="r-005"></a>
- **R-005** 磁盘增长/未清理
<a id="r-006"></a>
- **R-006** Bridge 掉线/重启丢消息
<a id="r-007"></a>
- **R-007** agent 越权/误改共享文件
<a id="r-008"></a>
- **R-008** 把休市误判为数据缺口

> 详细风险登记：[RISKS.md](RISKS.md)

## Knowledge（项目）

<a id="k-001"></a>
- **K-001** TqSdk 环境与登录
<a id="k-002"></a>
- **K-002** au 主连与底层合约
<a id="k-003"></a>
- **K-003** 500ms 行情与休市
<a id="k-004"></a>
- **K-004** 本地时钟
<a id="k-005"></a>
- **K-005** QT2026 的 tqsdk 资产
<a id="k-006"></a>
- **K-006** 期货夜盘与交易日

> 详细知识：[KNOWLEDGE.md](KNOWLEDGE.md)
