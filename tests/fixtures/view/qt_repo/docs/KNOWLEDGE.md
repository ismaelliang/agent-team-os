# Shared Knowledge

> Fixture 最小集合；append-only 条目结构对齐真实 `docs/KNOWLEDGE.md`。

## K-001 TqSdk 环境与登录

- date: 2026-12-14
- confidence: high
- fact: `tqsdk 3.10.1`，Python 3.12；`TqApi(auth=TqAuth(user, pass), web_gui=False)` 登录约 2.4s。

## K-002 au 主连与底层合约

- date: 2026-12-14
- confidence: high
- fact: `KQ.m@SHFE.au` 的 `underlying_symbol` 为 `SHFE.au2702`；Quote 有 72 个字段；没有 `trading_day` 属性。

## K-003 500ms 行情与休市

- date: 2026-12-14
- confidence: high
- fact: au 行情时间戳落在 500ms 网格；10:15–10:30 为休市。

## K-004 本地时钟

- date: 2026-12-14
- confidence: high
- fact: 本机 `Asia/Shanghai` 时钟与 HTTP Date 一致；NTP synchronized。

## K-005 QT2026 的 tqsdk 资产

- date: 2026-12-14
- confidence: high
- fact: QT2026 有 `scripts/test_tqsdk.py` 与 `.cursor/skills/tqsdk-trading-and-data/`。

## K-006 期货夜盘与交易日

- date: 2026-12-14
- confidence: medium
- fact: au 夜盘 21:00–次日 02:30，交易日归属下一交易日；日盘 09:00–10:15、10:30–11:30、13:30–15:00。
