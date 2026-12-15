# PLAN-REVIEW-001 LLM Reviewer 流水线

Status: proposed（待人批准）
Approved-in: TBD
Date: 2026-12-15
Owner: planner
Reviewer: reviewer
Gate: gatekeeper
Branch: `docs/reviewer-pipeline-plan`
Links: `docs/adr/ADR-REVIEW-001-llm-reviewer-pipeline.md`

## 1. 目标与非目标

### 目标

wrapper 驱动只读 reviewer，输出严格结构化 REVIEW，并做确定性后处理与质量闭环。

## 12. 实施拆分（批准后）

| Slice | 内容 | Owner | Reviewer | Gate | 依赖 | 主要文件 | 验收 |
|---|---|---|---|---|---|---|---|
| S1 上下文收集与隔离工作区 | run_review.py CLI 骨架与 context collector | developer | reviewer | gatekeeper | 本计划批准；D1–D3 决定 | scripts/run_review.py | A1（部分 A8） |
| S2 Schema 校验、后处理、渲染与审计 | JSON 校验、verdict 归一化、审计 | developer | reviewer | gatekeeper | S1 | scripts/review_schema.py | A2、A3、A8、A9 |
| S3 权限硬化与 reviewer 角色更新 | profile 只读硬化与 run_agent.py 改造 | developer | reviewer | gatekeeper | 可与 S1/S2 并行 | agents/reviewer/profile.yaml | A4 |
| S4 输出通道（publish / PR 评论 / 飞书摘要） | 发布、评论、摘要与失败处理 | developer | reviewer | gatekeeper | S2；D2/D3 决定 | scripts/review_outputs.py | A5、A9 |
| S5 多轮闭环 + 质量评估 + 历史回放 | carry-over、seed suite 与 eval | developer | reviewer | gatekeeper | S1–S4 | scripts/eval_review_quality.py | A6、A7 |

## 14. 需要人决定的问题（最多 3 条）

### REVIEW-001/D1 reviewer 是否允许运行只读 pytest？

- 选项：A. 不允许（默认）；B. 允许只读 pytest。

### REVIEW-001/D2 REVIEW 文件是否自动写入产品 repo？

- 选项：A. 默认只写 runtime（默认）；B. 自动写 docs/reviews。

### REVIEW-001/D3 v1 是否自动发 PR 评论/飞书摘要？

- 选项：A. 飞书摘要默认自动，PR 评论默认关闭（默认）；B. 全部手工确认。

## 15. 批准后下一步

人批准 PLAN-REVIEW-001 + ADR-REVIEW-001 并确认 REVIEW-001/D1–D3。
