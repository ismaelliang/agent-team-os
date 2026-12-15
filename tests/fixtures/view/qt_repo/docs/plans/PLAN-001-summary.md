**状态**：待 leader 批准（v1，2026-12-14）

**目标**：用 tqsdk 录制 au 主连 500ms 全字段快照；exchange/wall/mono 三时钟 + 原始 JSONL + 日切 Parquet + 500ms 网格审计；最终 systemd 7×24。

**5 个 slice**
- S1 录制核心：认证/订阅/全字段/三时钟/JSONL/尾部恢复
- S2 日历与缺口：trading_day/session、500ms 网格、休市排除
- S3 日切与对账：Parquet + manifest + sha256 + 换月 fixture
- S4 韧性与部署：重连/healthcheck/systemd/runbook
- S5 验收证据：实盘 10 分钟、kill -9、服务器 30 分钟

**需要你决定（3 条）**
- D1 交易日历：周一至周五 + 手工 holidays（默认） vs 官方日历
- D2 时钟护栏：NTP 未同步拒绝启动（默认） vs 标记降级
- D3 换月验收：fixture 模拟（默认） vs 实盘观测一次

**回复**：批准 / 修改 / 拒绝

**完整计划**：见本群文件 `PLAN-001.md`
