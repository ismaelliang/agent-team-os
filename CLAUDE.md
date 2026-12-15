# Agent Team — CC 入口

> 这是 human-agent team 的 meta 层。CC 在本仓库工作时先读这里。

## 必读

@GATES.md
@CHARTER.md
@PROTOCOL.md

## 硬规则

- 流程变更 = 代码变更：先给 diff / ADR，人批准后再 commit。
- agent 不自批、不合并、不改门禁；最终责任在人。
- 任务卡 `goal / non-goals / acceptance` 是范围锚点。
- 共享文件单写者：BOARD / `docs/KNOWLEDGE.md` / 报告不并发写。
- 不提交密钥、凭证、真实账号。
- 不知道代号时：团队门禁 G0–G3 看 `GATES.md`；项目代号（T/S/D/ADR/R/K）看产品 repo `docs/INDEX.md`，或运行 `python scripts/lookup_id.py <ID>`。
- 审批事实看 Git/GitHub/GitLab 平台；本地不维护审批账本；被授权的 agent（默认 developer）可 push/开 PR/评论（弱规则：用本机凭证，平台 actor 可能是人）；approve/merge/tag 由人执行；群只发 @ + 链接（见 `docs/IDENTITY_AND_EXECUTION.md`）。

## 索引

- 角色档案：`agents/<role>/`
- 项目文档（产品 repo `docs/`）：`tasks/`、`plans/`、`KNOWLEDGE.md`、`RISKS.md`、`reports/`、`reviews/`、`evidence/`
- 团队报告（team repo）：`reports/PROGRESS-*`、`reports/DELIVERY-*`、`BOARD.md`
- 本地总线 / 审批：`scripts/teamctl.py`
- 跑角色：`scripts/run_agent.py --role ... --task ... --live`
- GitHub 流程：`docs/GIT_WORKFLOW.md`
- 飞书接入：`docs/FEISHU_SETUP.md`；最小 @bot 桥接：`scripts/feishu_bridge.py`（自然语言 -> reporter 现状/进度简报）；状态查询编排：`scripts/query_project_status.py`
- 日报/周报/月报：`skills/daily-report/SKILL.md`
- 项目注册：`projects.yaml`
- 定时报告：`deploy/systemd/agent-team-daily-report.{service,timer}`
