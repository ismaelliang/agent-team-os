# Shared Knowledge

> append-only。每条带来源与日期；不确定的标 `confidence: low`。
> 只有 planner 可以追加；其他角色通过消息提议。

## K-001 TqSdk 环境与登录

- date: 2026-12-14
- source: 本地探针（qt2026 conda env）
- confidence: high
- fact: `tqsdk 3.10.1`，Python 3.12；`TqApi(auth=TqAuth(user, pass), web_gui=False)` 登录约 2.4s；行情来自 `wss://free-api.shinnytech.com`。
- implication: 录制器启动时要记录登录耗时与连接事件；断线重连要有独立日志。

## K-002 au 主连与底层合约

- date: 2026-12-14
- source: 本地探针
- confidence: high
- fact: `KQ.m@SHFE.au` 的 `underlying_symbol` 为 `SHFE.au2702`；Quote 有 72 个字段；`dict(quote)` 可用；Quote 没有 `trading_day` 属性。
- implication: 录制时同时记录 `instrument_id` 与 `underlying_symbol`；换月要检测 `underlying_symbol` 变化。日切不能依赖 Quote 的 `trading_day`，需要按交易时段推导。

## K-003 500ms 行情与休市

- date: 2026-12-14
- source: 本地探针（10:15 休市前后）
- confidence: high
- fact: au 行情时间戳落在 500ms 网格（如 `10:30:20.500000`）；10:15–10:30 为休市，最后快照停在 `10:14:59.5`，10:30 恢复。
- implication: 验收的“缺口”判定必须排除休市/节假日；不能把休市误报为丢包。

## K-004 本地时钟

- date: 2026-12-14
- source: `timedatectl` + HTTP `Date` 头对比
- confidence: high
- fact: 本机 `Asia/Shanghai` 时钟与百度/阿里 HTTP Date 一致；`timedatectl` 显示 NTP synchronized。
- implication: 录制记录 `recv_wall_ns` + `recv_mono_ns`；服务器部署前必须确认 NTP/chrony，状态文件记录同步状态与 offset（如可得）。

## K-005 QT2026 的 tqsdk 资产

- date: 2026-12-14
- source: `/home/lyc/QT2026`
- confidence: high
- fact: QT2026 有 `scripts/test_tqsdk.py`（认证+单快照）、`.cursor/skills/tqsdk-trading-and-data/`（API 参考）、`docs/superpowers/specs/2026-08-06-live-tick-feature-feed-design.md`（quote/bar SHM 与主连换月约定）。
- implication: 录制器直接复用其认证方式与主连注意事项；不要重复造 tqsdk 封装。

## K-006 期货夜盘与交易日

- date: 2026-12-14
- source: 领域规则 + 待验证
- confidence: medium
- fact: au 夜盘 21:00–次日 02:30，交易日归属下一交易日；日盘 09:00–10:15、10:30–11:30、13:30–15:00。
- implication: 原始文件按 `trading_day` 分区；夜盘跨午夜但同属一个交易日。需要交易日历/周末规则；节假日待用 tqsdk 日历或人工校验。
- open: 确认 tqsdk 是否提供交易日历 API；若无，先实现“周末 + 已知节假日表”的最小版本。
