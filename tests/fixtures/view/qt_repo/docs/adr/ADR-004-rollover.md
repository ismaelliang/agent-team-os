# ADR-004 主连换月与订阅

Status: proposed（待 PLAN-001 批准）
Date: 2026-12-14
Owner: planner

## Decision

保持 `KQ.m` 订阅，逐快照记录 `underlying_symbol`，变化时写 rollover 事件。
