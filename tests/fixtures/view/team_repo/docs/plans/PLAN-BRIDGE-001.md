# PLAN-BRIDGE-001 薄 Transport + Orchestrator Agent 与 Team Repo 工程门禁

Status: proposed（待人批准）
Approved-in: TBD
Date: 2026-12-15
Owner: planner
Reviewer: reviewer
Gate: gatekeeper
Branch: `docs/bridge-orchestrator-plan`
Links: `docs/adr/ADR-BRIDGE-001-thin-transport-orchestrator.md`

## 1. 目标与非目标

### 目标

保留 `scripts/feishu_bridge.py` 作为 transport 层，用只读 orchestrator agent 取代关键词语义路由。

## 6. 实施拆分

| Slice | 内容 | 主要文件 | Owner | Reviewer | Gate | 依赖 | 覆盖验收 |
|---|---|---|---|---|---|---|---|
| S1 Orchestrator 角色与 runner 权限硬化 | 新增 orchestrator role 与权限单测 | agents/orchestrator/* | developer | reviewer | gatekeeper | 无 | A4, A5 |
| S2 确定性工具 + dispatch + bridge 瘦身 | 新增 orchestrator_tools.py 与 dispatch | scripts/orchestrator_tools.py | developer | reviewer | gatekeeper | S1 | A1, A2 |
| S3 Team repo GitHub Actions 门禁 | 新增 CI/agent-review/pr-notify workflows | .github/workflows/ci.yml | developer | reviewer | gatekeeper | 无（与 S1/S2 文件不重叠，可并行 worktree） | A9, A10 |
| S4 文档与索引更新 | 更新 README/CLAUDE/TEAM/DECISIONS | README.md | planner | reviewer | gatekeeper | S2、S3（内容依赖；可先草稿） | A12 |

## 8. 需要人决定的问题（最多 3 条）

| ID | 问题 | 选项 | 默认建议 | 影响 |
|---|---|---|---|---|
| D1 | 聊天入口收到修改代码/文档/流程请求时是否自动派发 developer？ | A. 只回复流程指引；B. 自动派发 | A | 决定聊天入口权限边界 |
| D2 | orchestrator 的 delegate 范围 | A. 仅 reporter；B. 允许其他角色 | A | 决定复杂度与权限风险 |
| D3 | Team repo GitHub Secrets 与门禁强度 | A. advisory；B. required checks | A | 决定 A9–A11 验证方式 |

## 10. 审批与完成定义

- 本文与 `docs/adr/ADR-BRIDGE-001-thin-transport-orchestrator.md` 提交后，通过 GitHub PR review/merge 完成 G1 批准；chat-only 回复不算审批。
