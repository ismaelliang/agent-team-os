# 06 · market-recorder 实操记录（2026-12-17）

本次把 `market-recorder`（行情录制 verification playground）作为 human-agent team 流程的第一个演练场。所有原始证据都在 `/home/lyc/try-pstack/market-recorder/evidence/` 或北京服务器，凭据未复制/打印。

## 1. 原型与实跑

### 本地 WSL2 原型

- 新增 `tools/live_session.py`（监督 recorder + tq_feed + clock_probe，进程异常重启、状态 JSON、结束自动分析）与 `tools/monitor_server.py`（监控页 `/`、`/api/status`、`/health`）。
- `tools/tq_feed.py` 加 `--seq-start` + 中断写 meta；`tools/clock_probe.py` 加 `--append`；`tools/analyze.py` 加 `data_status`、`NO LIVE DATA` 报告。
- 09:18:58 启动本地真实录制至 11:30 计划（六交易所订阅）；监控页 `http://localhost:8787/` 经 wslview 在 Windows 浏览器打开。
- 本地 WSL 时钟不稳：NTP offset 约 -508ms、RTT≈259ms、大幅跳变；因此本地数字只验证流程/界面，不作性能结论。

### 北京轻量服务器（真实测量环境）

- 服务器：`ssh beijing-lighthouse`（ubuntu，`/home/ubuntu/market-recorder`，venv `~/venv-marketrec`，凭证 `~/QT2026/credential.yaml`）。
- 同步修复后的 `tq_feed.py`/`analyze.py`/`clock_probe.py`/`live_session.py`/`monitor_server.py`。
- 09:02–09:05 短对比（五商品交易所，CFFEX 未开盘）：
  - `tqsdk_single`：596 条，p50 107.3ms、p95 159.8ms、p99 192.8ms、max 266.5ms
  - `tqsdk_batch`：588 条，p50 120.7ms、p95 173.0ms、p99 232.0ms、max 338.4ms
  - 0 缺失/0 重复；证据 `evidence/tqsdk_single_beijing_0903/`、`evidence/tqsdk_batch_beijing_0903/`
- 09:23:28 启动长时真实录制 `tools/live_session.py --out-dir evidence/live_20261217 --until 11:30`（北京服务器）；监控 server `0.0.0.0:8787` 已运行；公网访问当时被腾讯云轻量防火墙挡住（需放行 TCP 8787）。
- 之前 15:14 收盘前 CFFEX.T 91 条真实盘中：p50≈60ms、p95≈80ms、90/91 条 <100ms；2 条收盘后陈旧快照（~885s）已由新 tq_feed 跳过规则处理；batch 当次 0 条（已收盘）→ 报告标注 NO LIVE DATA。
- 时钟结论：北京服务器 NTP 采样 RTT≈14.7ms、offset 范围约 -5~+3.4ms、线性斜率仅 -0.16~-0.22ms/min（无累积漂移）；chronyd RMS offset 0.41ms、系统时间快 NTP 约 70µs、频率 6.142ppm slow 被持续补偿。对比 WSL2 offset 数百 ms~1.9s 跳变。

## 2. Verification skill 生成与证明

- 执行 `/pstack:create-verification-skill`，在 `market-recorder/.claude/skills/verify-market-recorder/` 生成：
  - `SKILL.md`（Launch/Doctor/Drive/Evidence/Cleanup/Helpers）
  - `scripts/control-marketrecorder`（doctor、recorder-start/send-tick/send-bad/recorder-stop、scenario、analyze、summary、monitor-start/monitor-probe/monitor-stop）
  - `features/README.md` + `record-ticks.md`、`mock-scenarios.md`、`latency-analysis.md`、`live-session-monitor.md`
- 已实际证明：
  - `doctor` → `DOCTOR ok`
  - `record-ticks`：READY port=47127 pid=80309；发 2 有效 tick + 1 malformed；落盘 2 行；`STOPPED records=2 malformed=1`；PID 退出
  - `scenario --scenario loss`：`stored=495 sent=495 missing_vs_sent=0 p50=5.183ms p99=6.1016ms SLO=MET`
  - `analyze` 生成 summary/report/svg 成功
  - `monitor-start/probe/stop`：`/health` ok、`/` 200 html、`/api/status` 正常
  - 证据：`market-recorder/evidence/verify/20261217-150002-verify/`（无残留进程）
- 未验证：`live-session-monitor` 的真实盘中 TqSdk 录制（需交易时段+凭证），已在 Gotchas 注明。
- 人反馈：create-verification-skill 生成/展示文字和代码过多；结论是双层产物——agent-facing skill 留路径，人只看一屏 overview（feature 树 + 状态表 + 证据摘要）。

## 3. test-as-data 待办

- 增加真实 API feature（交易时段/凭证前提，非开市报告不可达）。
- 增 replay runner + 真实录制 fixture（来源 `evidence/tqsdk_single_beijing_0903/records.jsonl` 或 live 证据裁剪，带 provenance），验证 recorder/analyze 真实数据形状；runner 与 fixture 归 verifier/verification 资产，dev 禁改。

## 4. nat-workflow 流程模型

见 [workflow-model/](./workflow-model/README.md)：TLC 13 states / 21 steps、10 chart states / 14 arrows，4 条规则成立；坏变体 8 步 stale-evidence merge 反例。原始交互式 viewer 在 `~/statechart-runs/nat-workflow/out-2/viewer.html`。

## 5. 本项目暴露的流程/仓库问题

- `/home/lyc/try-pstack` 仅是 `master` 上全 untracked 的 git 仓库：缺 trunk 基线、缺 `.gitignore`（evidence 原始数据/密钥）、未用 worktree/PR 栈。
- 建议按 `04-git-worktree-evidence.md` 整理容器布局并提交基线，再开始后续 verify/replay/feature 的 PR 栈。
