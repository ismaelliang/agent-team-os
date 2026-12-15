# ADR-001 时间语义：exchange / wall / monotonic

Status: proposed（待 PLAN-001 批准）
Date: 2026-12-14
Owner: planner
Deciders: leader（批准）、me（技术取舍）
Links: `docs/SPEC.md`

## Decision

采用 O2：每条记录同时保存交易所时间、本地接收墙钟时间、本地单调时钟时间与时钟状态。
