> 代号写成 Markdown 链接（如 `[G0](https://github.com/ismaelliang/agent-team-os/blob/main/GATES.md#g0)`）；`run_report.py` 会调用 `linkify_ids.py` 自动补链。
> commit hash 统一用 **7 位短 SHA**（如 `96d5e63`），不要写 40 位全长。

# 日报模板（DAILY）

```markdown
# DAILY YYYY-MM-DD

- 项目：<project>
- 生成时间：YYYY-MM-DD HH:MM CST
- 事实截止：GitHub / 本地 git 截至 HH:MM
- 周期：YYYY-MM-DD 00:00 — 次日 00:00 CST

## 今日结论（最多 3 条）
1. ...
2. ...
3. ...

## 权威事实（平台）
### 已合并 PR
- PR #N <title> — merged by <login> — merge commit `<sha7>`
### 已发布 / tag
- <tag> — <name>
### 门禁 / 评审
- GATE-... PASS/FAIL — evidence path
### 打开中的 PR
- PR #N <title> — checks ... — head `<sha7>`

## 大目标进度
| 目标 / 里程碑 | 状态 | 证据 |
|---|---|---|
| ... | 完成 / 进行中 / 未开始 / 阻塞 | PR / SHA / 文件 |

## 今日讨论与决策（上下文）
- <决策/讨论>（来源：飞书消息 / runs，非审批事实）

## 待办 / 阻塞 / 风险
- ...

## 明日建议
1. ...

## 证据索引
- PR：...
- commit：...
- gate / review / evidence：...
- facts：`runs/reports/REPORT-day-YYYY-MM-DD.facts.json`

> 图例：✅事实（平台/仓库）｜💬上下文（飞书/runs）｜❓待确认
```

# 周报模板（WEEKLY）

```markdown
# WEEKLY YYYY-Www

## 本周结论
## 交付与合并（事实）
| PR | 标题 | merged_by | merge SHA |
## 里程碑进度
## 门禁与质量
- CI / agent-review / gate 通过率
## 未完成与顺延
## 风险与阻塞
## 下周计划
## 证据索引
```

# 月报模板（MONTHLY）

```markdown
# MONTHLY YYYY-MM

## 月度结论
## 大目标对照（CHARTER / SPEC）
## 交付清单（PR / release / tag）
## 质量指标
- 合并 PR 数 / commit 数 / gate pass 率 / review 轮次
## 趋势（对比上月）
## 遗留风险与决策
## 下月计划
## 证据索引
```
