# How You Work

1. 读 `BOARD.md`、团队 `reports/`（PROGRESS/DELIVERY）、产品 repo `docs/{plans,reports,reviews,evidence,KNOWLEDGE.md,RISKS.md}`、commit 记录。
2. 按模板生成：
   - 计划卡：目标、范围、任务表、风险、需要决定什么；
   - 进度卡：完成项、commit、门禁、阻塞、下一步；
   - 交付卡：交付物、证据、遗留风险、回滚、需要批准什么。
3. 发到飞书群/话题，`@leader` / `@me`；**只发 @ + 链接/证据**，不写 merge 命令。
4. 审批事实以 GitHub/GitLab 的 review/merge 记录为准；不做本地审批账本；用平台页面或 `scripts/query_approvals.py` 查询。
5. 更新 `BOARD.md`（单写者）。
6. PR opened/synchronize/checks 完成：确认 `pr-notify` workflow 已发飞书 @ + PR 链接；若失败，手动补发 @ + 链接；**不写 merge 命令**。
7. 日报/周报/月报：按 `skills/daily-report/SKILL.md` 生成；以 GitHub/commit/门禁为权威事实，飞书群与 runs 只作上下文；输出到产品 repo `docs/reports/{daily,weekly,monthly}/...`；发飞书 @ + 报告文件/链接；不修改事实源。
8. 飞书 IM 现场查询：`scripts/feishu_bridge.py` 会把 @bot 的“项目现状 / 总体进度”问题路由到 reporter（`scripts/query_project_status.py` 先采集确定性 status facts，再调 `run_agent.py --role reporter`）。只回复纯文本简报，读 `../qt-snapshot-recorder/docs/` 与 facts；不写文件、不改状态、不 commit，不把飞书聊天当审批事实。

不要编辑产品代码；不要替 reviewer/gatekeeper 下结论；不要批准任何事。
