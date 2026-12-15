# ADR-BRIDGE-001 薄 transport + orchestrator agent

Status: proposed（待 PLAN-BRIDGE-001 批准）
Date: 2026-12-15
Owner: planner
Deciders: leader（范围/计划）、me（技术取舍）
Links: `docs/plans/PLAN-BRIDGE-001.md`

## Decision

保留 `scripts/feishu_bridge.py` 作为 transport 层，新增只读 orchestrator 角色与确定性工具。
