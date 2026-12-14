---
name: daily-report
description: 生成 human-agent team 的日报/周报/月报。以 GitHub PR/merge/review/CI/release、任务卡、门禁、git 为权威事实；飞书群消息与 agent runs 只作上下文。输出到产品 repo `docs/reports/{daily,weekly,monthly}/` 并可通过飞书 @ 人 + 文件/链接。Use when asked for 日报、今日总结、daily report、周报、月报。
---

# Daily / Weekly / Monthly Report

## 何时使用

- 用户说：日报、今日总结、今天做了什么、daily report、周报、月报、进度总结。
- 定时任务：每天 18:30、每周五 17:30、每月 1 日 09:00（Asia/Shanghai）。

## 事实 vs 上下文（硬规则）

| 类型 | 来源 | 用法 |
|---|---|---|
| **权威事实** | GitHub PR merge/review/checks、`merged_by`/`merge_commit_sha`、commit SHA、tag/release、CI 日志；产品 repo `docs/reports/GATE-*`、`docs/reviews/REVIEW-*`、`docs/tasks/*.md` Status；`git log` | “做了什么、是否完成、谁批的” |
| **项目目标** | 产品 repo `docs/INDEX.md`、`docs/SPEC.md`、`docs/adr/`、`docs/process/`、`docs/plans/PLAN-*`、`docs/tasks/*.md`、`docs/KNOWLEDGE.md`、`docs/RISKS.md`；team `CHARTER.md`、`BOARD.md` | “完成了大目标的哪一段、还差什么” |
| **上下文** | 飞书群消息、`runs/*.json`（agent 运行记录）、`bus/messages.jsonl` | “讨论了什么、为什么这么定、阻塞” |
| **人类审批事实** | GitHub review/merge 记录 | 只用平台事实；聊天/飞书“批准”不算 |

- 报告是**派生快照**，不是新的真相源；不改 `BOARD.md` / 产品 repo `docs/` 下的事实源 / 审批账本。
- 项目文档（tasks / plans / KNOWLEDGE / RISKS / GATE / REVIEW / evidence / daily reports）位于产品 repo `docs/`；team repo 只保留 agent/流程与团队报告（PROGRESS/DELIVERY）。
- 每条结论必须带证据（PR 号 / commit SHA / 文件路径 / `raw_url`）；commit hash 用 **7 位短 SHA**（如 `96d5e63`），不要用 40 位全长。
- 平台不可用时 fail closed；不要用旧缓存编报告。
- 飞书群只发 **@ + 链接/文件**；**不写 merge 命令**。

## 命令

```bash
# 1) 收集确定性事实（只读平台 + 本地）
python scripts/collect_report_facts.py \
  --project qt-snapshot-recorder --period day [--date 2026-12-14]

# 输出：runs/reports/REPORT-<period>-<date>.facts.json

# 2) 生成报告 + 可选发飞书
python scripts/run_report.py \
  --project qt-snapshot-recorder --period day [--date 2026-12-14] --send-feishu
```

- `--period`：`day` / `week` / `month`。
- `date` 默认今天（Asia/Shanghai）；周报取所在 ISO 周，月报取所在自然月。
- 输出（产品 repo `docs/` 下）：
  - `docs/reports/daily/DAILY-YYYY-MM-DD.md`
  - `docs/reports/weekly/WEEKLY-YYYY-Www.md`
  - `docs/reports/monthly/MONTHLY-YYYY-MM.md`
- `run_report.py` 会调用 `linkify_ids.py`（使用产品 repo `docs/id_links.yaml`）并自动把 40 位 commit SHA 截成 7 位短 SHA。

## 流程

1. 运行 `collect_report_facts.py`，读 `facts.json`。
2. 读项目目标：产品 repo 的 `docs/INDEX.md`、`docs/SPEC.md`、`docs/process/`、`docs/plans/PLAN-*`、`docs/tasks/*.md`、`docs/KNOWLEDGE.md`、`docs/RISKS.md`，以及 team 的 `CHARTER.md`、`BOARD.md`。
3. 读上下文：`feishu_context`、`runs`、`bus_context`；只作“讨论/决策/阻塞”，不冒充审批。
4. 按 `references/report-template.md` 写报告：
   - 今日结论（最多 3 条）
   - 权威事实（已合并 PR、发布、门禁、打开中的 PR）
   - 大目标进度（对照里程碑：完成/进行中/未开始）
   - 今日讨论与决策（上下文，带消息/runs 来源）
   - 待办 / 阻塞 / 风险
   - 明日建议
   - 证据索引
5. 明确标注 `✅事实` / `💬上下文` / `❓待确认`；**代号写成 Markdown 链接**（项目代号→产品 repo `docs/INDEX.md#...`；G0–G3→team `GATES.md#g0..g3`）；使用 `T-xxx/Dn` / `T-xxx/Sn` 命名空间。`run_report.py` 会调用 `linkify_ids.py` 自动补链；commit hash 用 7 位短 SHA。
6. 发飞书：`@人 + 报告文件/链接`（`feishu_notify.py` + `feishu_file.py`）；不写 merge 命令。
7. 报告写完不修改源事实；需要更正时重跑 collector 覆盖生成。

## 周报 / 月报

- 同一 skill：`--period week|month`。
- 周报：本周合并 PR/交付、门禁通过率、未完成项、风险、下周建议。
- 月报：对照 `CHARTER.md` 大目标与里程碑、交付物、质量指标（PR、commit、gate pass、review 轮次）、趋势对比、遗留风险、下月计划。
- 周报/月报只做聚合与对比；事实仍引用原始 PR/SHA/GATE/链接。

## 反模式

- 把 agent 的“我完成了”当事实 → 只认平台 merge/commit/gate。
- 把飞书“批准/merge”当审批 → 只认 GitHub review/merge。
- 改写事实/补造进度 → 没证据就标 `❓待确认`。
- 在群里发 merge 命令 → 群只做 @ + 链接/文件。
- 把整段群聊或长日志塞进报告 → 只放摘要 + 指针。
- 裸写代号不链接 → 用 `docs/id_links.yaml` + `linkify_ids.py` 自动补链。
- 写 40 位全长 commit SHA → 用 7 位短 SHA（`run_report.py` 会自动截断）。
- 把项目文档写回 team repo → 项目文档归产品 repo `docs/`。
