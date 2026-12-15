# SPEC — au 500ms 快照录制器（T-001）

Status: draft for approval（待 leader 批准 PLAN-001）
Version: 1.0
Date: 2026-12-14
Owner: planner
Task card: `docs/tasks/T-001-au-recorder.md`
Plan: `docs/plans/PLAN-001.md`

## 1. 目标

订阅 tqsdk 的 au 主连 `KQ.m@SHFE.au`，以 500ms 为语义节奏录制全字段原始快照。

- 每条记录同时保存交易所时间、本地接收墙钟时间、本地单调时钟时间与订阅元数据；
- 原始数据 append-only 落 JSONL，按交易日日切生成 Parquet 与 manifest/checksum；
- 能对任意交易日做 500ms 网格缺口审计，休市不算缺口。

## 2. 非目标

- 不下单、不连实盘账户、不做策略/PnL。
- 不做多品种/多市场。

## 3. 最小快照字段（T-002 对齐）

`instrument_id`、`underlying_symbol`、`exchange_dt`、`recv_wall_ns`、`recv_mono_ns`、`seq`、`quote`。
