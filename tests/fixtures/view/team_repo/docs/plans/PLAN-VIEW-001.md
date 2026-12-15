# PLAN-VIEW-001 动态派生项目状态视图（Markmap + 10 行文本 + JSON）

Status: proposed（待人批准）
Approved-in: TBD
Date: 2026-12-15
Owner: planner
Reviewer: reviewer
Gate: gatekeeper
Deciders: leader（范围/计划）、me（技术取舍/合入）
Branch: `docs/project-view-plan`
Links: `docs/adr/ADR-VIEW-001-dynamic-markmap-view.md`

## 1. 目标与非目标

### 1.1 目标

从既有事实与文档派生可逐层展开的项目状态视图（Markmap + 10 行文本 + JSON），不新增固定 map 文档。

## 9. 实施切片（S1–S4）

| Slice | 内容 | 主要文件 | Owner | Reviewer | Gate | 依赖 | 覆盖验收 |
|---|---|---|---|---|---|---|---|
| S1 view model builder | collector 最小扩展；新增 `view_model.py`（文档解析、ID/层级/分桶/排序、位置/依赖/验收/模块、生命周期与冲突、sources/链接校验）；`projects.yaml` 增加 `kind`/`view` 配置；fixtures 与单测 | `scripts/collect_report_facts.py`、`scripts/view_model.py`、`projects.yaml`、`tests/test_view_model.py`、`tests/fixtures/view/**` | developer | reviewer | gatekeeper | 无（G1 批准后） | A2, A3, A4, A5, A7 |
| S2 Markmap/text renderer + runtime outputs/links | 新增 `view_render.py`：Markmap Markdown、离线 HTML、10 行文本/`--node`/`--since` delta、JSON canonical、链接校验呈现、可选 LLM 润色校验器（默认关） | `scripts/view_render.py`、`tests/test_view_render.py`、`tests/fixtures/view/expected/**` | developer | reviewer | gatekeeper | S1 | A1, A5, A6, A7, A11 |
| S3 CLI + 日报/leader 集成 + 飞书（orchestrator/tools） | 新增 `scripts/project_view.py` CLI；`scripts/run_report.py` 复用同 facts 生成 10 行摘要/delta；`orchestrator_tools.py` 增加 `view` 子命令 | `scripts/project_view.py`、`scripts/run_report.py`、`scripts/orchestrator_tools.py` | developer | reviewer | gatekeeper | S1, S2；飞书子切片依赖 `PLAN-BRIDGE-001` S1+S2 | A4, A6, A9, A10, A12 |
| S4a 测试/验收/证据 | 补齐并固化验收 fixture/快照与离线测试；在干净环境复跑 A1–A11；真实 smoke 与主观验收记录 | `evidence/VIEW-001/**`、`tests/fixtures/view/**` | gatekeeper | reviewer | gatekeeper | S1–S3 | A1–A11 证据, A12, A13 |
| S4b 文档/索引/决策回填 | 更新 README、CLAUDE、INDEX、DECISIONS、skills、bridge README | `README.md`、`CLAUDE.md`、`INDEX.md`、`DECISIONS.md` | planner | reviewer | gatekeeper | S1–S3（内容依赖；S4a 证据可并行补齐） | A12 |

## 11. 需要人决定的问题

| ID | 问题 | 选项 | 默认建议 | 影响 |
|---|---|---|---|---|
| VIEW-001/D1 | 视图结构来源：是否允许额外的人工视图配置？ | A. 完全从现有 docs + 代码/PR 自动派生；B. 允许可选视图配置/override 文件 | A | 决定派生可靠性与维护成本 |
| VIEW-001/D2 | 飞书 @bot 视图入口：走 orchestrator/tools 还是 bridge 快路径？ | A. 跟随 PLAN-BRIDGE-001 orchestrator/tools 新增 view tool；B. bridge 快路径 | A | 决定飞书能力上线时间 |
| VIEW-001/D3 | 视图产物与日报：是否允许提交固定视图快照到 repo？ | A. 全部视图产物 runtime-only；B. 允许提交快照归档 | A | 决定仓库是否出现派生快照文件 |
