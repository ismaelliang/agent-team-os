# Decision Log

> ADR 正文放产品 repo `docs/adr/`（planner 维护）。本文件只做索引。
> 2026-12-14：ADR-001..005 正文已产出（见 Links）；状态保持 `proposed`，待 leader 批准 `docs/plans/PLAN-001.md` 后改为 `accepted`。

| ADR | 标题 | Status | Date | Owner | 正文 |
|---|---|---|---|---|---|
| ADR-001 | 时间语义：exchange / wall / monotonic | proposed | 2026-12-14 | planner | `../qt-snapshot-recorder/docs/adr/ADR-001-time-semantics.md` |
| ADR-002 | 原始存储：JSONL + 日切 Parquet | proposed | 2026-12-14 | planner | `../qt-snapshot-recorder/docs/adr/ADR-002-storage-layout.md` |
| ADR-003 | 采样语义：事件驱动原始 + 网格审计 | proposed | 2026-12-14 | planner | `../qt-snapshot-recorder/docs/adr/ADR-003-sampling-and-gaps.md` |
| ADR-004 | 主连换月与订阅 | proposed | 2026-12-14 | planner | `../qt-snapshot-recorder/docs/adr/ADR-004-rollover.md` |
| ADR-005 | 部署与进程守护 | proposed | 2026-12-14 | planner | `../qt-snapshot-recorder/docs/adr/ADR-005-deployment.md` |

## 待批决策（PLAN-001 §5）

| ID | 决策 | 默认 | 状态 |
|---|---|---|---|
| D1 | 交易日历/节假日数据源（SPEC Q1） | 周一至周五 + `calendar.holidays` 手工表 | 待 leader |
| D2 | NTP 未同步时是否拒绝启动（SPEC Q6） | 拒绝启动（退出码 3） | 待 leader |
| D3 | 换月验收方式（SPEC Q4） | fixture 模拟 + 运行期监控 | 待 leader |

## 决策记录格式

- Context：为什么现在要决定
- Options：至少两个备选
- Decision：选哪个、为什么
- Consequences：代价、风险、后续
- Links：SPEC / task / evidence
