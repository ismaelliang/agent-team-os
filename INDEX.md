# Team 总计划 & 代号索引（INDEX）

> 这是**导航索引**，不是真相源：代码 + 测试 + GitHub PR/merge/commit 才是事实。
> 详细规格在任务卡 / SPEC / ADR / PLAN；本文件只回答“这个代号是什么、去哪看”。
> 位置：`agent-team-os` 的 `main`；产品 repo 文档在 `qt-snapshot-recorder`。

## 大目标

- 使命：`CHARTER.md`（两周内交付并部署 au 500ms 录制器；同时跑通 human-agent 团队工作流）。
- **T-001**：au 500ms 快照录制器（主交付，当前 `planning`，等待 PLAN-001 + D1–D3 批准）。
- **T-002**：走通 agent 工作流的最小可验证模块（演示模块，代码已合并、`v0.1.0` 已发布；不是 T-001 交付）。
- 项目注册：见 `projects.yaml`（daily-report PR #3 引入；支持多项目）。

## Gates（全局）

| ID | 名称 | 审批人 | 定义 |
|---|---|---|---|
| G0 | 目标与范围 | leader / me | `GATES.md` §1 |
| G1 | 方案设计 | me（+ leader 范围） | `GATES.md` §1 |
| G2 | 代码与证据 | reviewer + gatekeeper；关键 PR 由 me | `GATES.md` §1 |
| G3 | 发布 | me / leader | `GATES.md` §1 |

> 群只发 @ + 链接；review/merge 在 GitHub 网页完成；`merged_by` 是审批事实。

## Tasks

| ID | 标题 | 当前状态（以平台为准） | 文档 |
|---|---|---|---|
| T-001 | au 500ms 快照录制器 | planning；PLAN-001 待 leader 批准；S1–S5 未开始 | `tasks/T-001-au-recorder.md` |
| T-002 | 走通 agent 工作流：最小可验证模块 | 代码 PR #1/#2 已合并，`v0.1.0`；G0 PR #5 已合并；G1/G2 补审待做 | `tasks/T-002-workflow-demo.md` |

> 注意：`tasks/T-002-workflow-demo.md` 的 `Status: ready` 与平台事实冲突；以 PR/merge/GATE 为准。

## Slices（T-001）

| ID | 内容 | 文档 |
|---|---|---|
| T-001/S1 | 录制核心：配置、认证/订阅、全字段、三时钟、JSONL、尾部恢复 | `reports/PLAN-001.md` §2 |
| T-001/S2 | 日历/时段/缺口审计：trading_day/session、500ms 网格、休市排除 | 同上 |
| T-001/S3 | 日切/Parquet/manifest：幂等 finalize、sha256 对账、换月 fixture | 同上 |
| T-001/S4 | 韧性/健康/部署件：重连、healthcheck、systemd、runbook | 同上 |
| T-001/S5 | 验收证据：实盘 10 分钟、kill -9、服务器 30 分钟 | 同上 |

## Decisions

### T-001（`reports/PLAN-001.md` §5）

- **T-001/D1** 交易日历 / 节假日数据源：周一至周五 + 手工 holidays，还是接官方日历？
- **T-001/D2** 时钟护栏强度：NTP 未同步拒绝启动，还是标记并降级？
- **T-001/D3** 换月验收方式：fixture 模拟 + 监控，还是必须实盘观测一次？

### T-002（`../qt-snapshot-recorder/docs/process/T-002/G0-requirements.md` §7）

- **T-002/D1** 快照标识字段：`instrument_id`（推荐，与 SPEC §5.1 一致） vs `symbol` 别名
- **T-002/D2** 审计窗口来源：T-002 按 fixture 跨度派生 vs 强制 `--sessions-file`
- **T-002/D3** 缺口原因：`feed_silence`（demo） vs `unknown` + fail

> ⚠️ 旧文档里 T-001 和 T-002 都用了 `D1–D3`。今后统一写 `T-xxx/Dn`；`lookup_id.py D1` 会同时列出两处。

## ADRs（产品 repo）

| ID | 决策 | 文档 |
|---|---|---|
| ADR-001 | 时间语义：exchange / wall / monotonic | `docs/adr/ADR-001-time-semantics.md` |
| ADR-002 | 原始存储：JSONL + 日切 Parquet | `docs/adr/ADR-002-storage-layout.md` |
| ADR-003 | 采样语义：事件驱动原始 + 网格审计 | `docs/adr/ADR-003-sampling-and-gaps.md` |
| ADR-004 | 主连换月与订阅 | `docs/adr/ADR-004-rollover.md` |
| ADR-005 | 部署与进程守护 | `docs/adr/ADR-005-deployment.md` |

## Risks / Knowledge

- **R-001..R-008**：`RISKS.md`（tqsdk 稳定性、时钟漂移、夜盘/节假日、换月、磁盘、Bridge、agent 越权、休市误判）
- **R-009**（提议）：tqsdk schema 漂移 —— 见 `reports/PLAN-001.md` §4
- **K-001..K-006**：`KNOWLEDGE.md`（tqsdk 环境、au 主连、500ms/休市、本地时钟、QT2026 资产、夜盘/交易日）

## PR / Release / Reports

- 产品 PR #1–#6（已合并）：`https://github.com/ismaelliang/qt-snapshot-recorder/pulls`
- 产品 release `v0.1.0`：`https://github.com/ismaelliang/qt-snapshot-recorder/releases/tag/v0.1.0`
- team PR #1（弱规则）、#2（移除 merge-bot + 通知）、#3（daily-report skill，open）：`https://github.com/ismaelliang/agent-team-os/pulls`
- 计划：`reports/PLAN-001.md`
- 门禁：`reports/GATE-T-002.md`；评审：`reviews/REVIEW-T-002.md`、`reviews/REVIEW-T-002-r2.md`
- 日报样例：`reports/daily/DAILY-2026-12-14.md`（daily-report PR #3）

## 快速查代号

```bash
cd /home/lyc/ai-usage/agent-team
python scripts/lookup_id.py T-001
python scripts/lookup_id.py T-001/D1
python scripts/lookup_id.py T-002/D2
python scripts/lookup_id.py G1
python scripts/lookup_id.py S2
python scripts/lookup_id.py ADR-003
python scripts/lookup_id.py R-002
```

- 在 CC 里也可以直接说：“查一下 T-002/D2 是什么”。
- `lookup_id.py` 会在 team repo + 产品 repo 文档里搜代号，返回 `文件:行号 + 上下文 + GitHub 链接`。

## 团队成员怎么看到

- `agent-team-os` 是 private repo：把成员加为 collaborator（或迁到 org/team）；成员 clone 后读 `INDEX.md` / `CLAUDE.md`。
- 产品 repo 文档（SPEC/ADR/G0）需要产品 repo 的访问权限；INDEX 里给了 GitHub 链接。
- 更新规则：planner/reporter 单写者提 PR；G0/G1 等变更走平台审批；索引不替代代码/测试/PR 事实。
