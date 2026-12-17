# 03 · Verification skill、test-as-data 与 replay

## create-verification-skill 的定位

- **meta 层**：不规定项目该做什么，而是读项目代码与真实入口，为项目生成一套"怎么证明行为正确"的验证 skill。
- 生成物是给下一个 agent 冷启动读的（project-local skill）：
  - `SKILL.md`：frontmatter（name/description）+ Launch / Doctor / Drive / Evidence / Cleanup / Helpers
  - `features/README.md` + 每个 feature 一个文件（四个 H2：Sub-features、How to get to it (user POV)、Driving it with `<harness>`、Gotchas）
  - `scripts/`：helper/harness（可执行、在 skill 正文写明调用）
  - 由工程约定 commit 进 repo（是测试基础设施）
- 路径映射：Cursor `.cursor/skills/verify-<app>/` → Claude Code `.claude/skills/verify-<app>/`。
- 证明标准：真实进程/UDP/HTTP/CLI；mocks 只在外部系统边界；记录动作+结果状态+副作用；不可达路径报告 precondition（不算通过）；cleanup 不删证据。
- 生成后必须亲自按自己的说明跑通一个 feature（launch → doctor → drive one → evidence → cleanup → 确认证据仍在）。

## 生成后是合作调整

- 自动生成只是初版；一轮只证明了一个 feature。人看的是 overview（feature 树 + 状态表 + 证据摘要），对具体节点提出增删或改判据；agent 再改 skill/runner/fixture 并重跑证明。
- 已有 skill 的维护走 `/pstack:maintain-verification-skill`：只改 verification skill 自己的目录（`SKILL.md`、`features/`、harness scripts）；只读源码 + live pass 验证每个 feature；产出 clean / changed（一个已证明的 PR）/ blocked；不改产品代码，发现产品回归只报告。
- 从头生成或彻底重写才用 `/pstack:create-verification-skill`。

## test-as-data：fixture + runner + oracle

```mermaid
flowchart LR
  FIX[fixture：以前录到的真实 records.jsonl<br/>+ provenance（run_id / commit / sha256）] --> RUN[runner：replay_feed<br/>重定时间基 + UDP 发送]
  RUN --> REC[真实 recorder]
  RUN --> META[feed_meta.json<br/>sent_seqs / planned_delay_ns]
  REC --> OUT[records.jsonl]
  META --> ANA[真实 analyze.py]
  OUT --> ANA
  ANA --> ORACLE[期望/不变量：stored 条数、missing=[], duplicate=[]、延迟范围]
```

| 部分 | 内容 | 归属 | 谁能改 |
|---|---|---|---|
| **fixture** | 从真实证据裁的小样本（保留真实 symbol/price/volume/timestamps，剔除陈旧条）；带来源路径、run_id、commit/文件 sha256 | verifier | dev 禁改 |
| **runner** | 通用 replay 工具：读 fixture、按原节奏/倍速发 UDP、时间戳重定基 `market_ts_ns = 发送时刻 - 计划延迟`、写兼容 analyzer 的 meta | verification harness（skill scripts 或 `tools/` 若是产品功能） | 只改 runner 不改数据 |
| **oracle** | 期望结果/不变量/阈值（落盘数、无缺失重复、延迟分布与 plan 对齐、per-symbol 计数） | 独立数据/规则 | dev 禁改 |

- 好处：新增场景 = 新增数据，不用写新测试代码；重复离线可复现且数据形状真实（真实 tick、多品种、价格变化、bid/ask）。
- 保留合成 mock（`normal/spike/loss`）用于可控边界与 SLO 断言；replay 真实录制数据补充真实形状。
- 真实数据有两种来源：
  1. **真实 API live**：TqSdk 凭证 + 交易时段（日盘 09:00–11:30 / 13:30–15:00 CST；CFFEX 09:30–11:30 / 13:00–15:15 CST）；非开市/无凭证标 `verified-unreachable` / `NO LIVE DATA`，不能算通过。
  2. **历史录制重放**：离线、确定性、保留真实数据形状。
- 修改 feature map 要更新对应 feature 文件与 README 索引，并重新 live pass 证明。

## 本次生成的 verification skill（market-recorder）

位置：`/home/lyc/try-pstack/market-recorder/.claude/skills/verify-market-recorder/`

- `SKILL.md`：三种 launch（recorder CLI / live_session / monitor_server）、doctor、drive、evidence、cleanup、helper 表
- `scripts/control-marketrecorder`：`doctor`、`recorder-start/send-tick/send-bad/recorder-stop`、`scenario`、`analyze`、`summary`、`monitor-start/monitor-probe/monitor-stop`
- features：`record-ticks`、`mock-scenarios`、`latency-analysis`、`live-session-monitor`
- 已实跑：doctor ok；record-ticks 真跑（READY port=47127 → 2 有效 + 1 坏包 → 2 行落盘 → STOPPED records=2 malformed=1）；loss 场景、analyze、monitor-start/probe/stop 冒烟通过；证据：`market-recorder/evidence/verify/20261217-150002-verify/`。
- 未验证：live-session-monitor 的真实盘中 TqSdk 流程（需开市 + 凭证），已写入 Gotchas。
- 待补：真实 API feature（显式交易时段前提）、replay fixture + runner feature、人看 overview 生成器。
