# ADR-REVIEW-001 LLM Reviewer 流水线

Status: proposed（待 PLAN-REVIEW-001 批准）
Date: 2026-12-15
Owner: planner
Deciders: leader（范围/计划）、me（技术取舍/合入）
Links: `docs/plans/PLAN-REVIEW-001.md`

## Decision

wrapper 驱动独立只读 reviewer，输出严格 JSON 并渲染结构化 REVIEW；REVIEW 不是 approval。
