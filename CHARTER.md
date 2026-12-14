# Team Charter

## 使命

在 2026-12-14 起的两周内，交付并运行一个 **au 单品种、500ms 快照、全字段原始录制、本地时间可审计** 的行情录制器，并把它部署到服务器；同时用这个项目跑通“AI 员工团队”的完整工作流。

## 非目标

- 不做交易、下单、策略、PnL。
- 不做多品种/多市场（作为后续扩展）。
- 不追求“agent 写代码比例”；追求可验证的交付。
- 不让 agent 接触实盘账户、生产凭证、真实资金。

## 工作原则

1. **Spec 先行**：先列待定问题，人机逐轮填清楚，再写代码。
2. **代码 + 测试是唯一真相**：文档是上下文，不是验收依据；feature spec 不必进 commit。
3. **一个任务、一个 owner、一个 worktree**：并行可以，互相踩文件不可以。
4. **独立评审**：reviewer 不与 developer 同一上下文；reviewer 只提问题，不点通过。
5. **证据优于声明**：每个“完成”都带命令、输出、SHA、产物路径。
6. **失败要响**：缺列、缺配置、契约不符、时间同步异常必须报错，禁止静默回退。
7. **人类最终责任**：agent 可以建议、生成、检查；最终批准必须由人完成。
8. **小步提交**：一个可独立验证的模块一个 commit，约 1–1.5k 行；CI 卡住就停。
9. **密钥不上桌**：凭证只在环境变量 / 本地 credential 文件，不进 repo、不进 prompt、不进群聊。

## RACI

R = 执行，A = 最终负责，C = 被咨询，I = 被告知。

| 活动 | me | leader | planner | developer | reviewer | gatekeeper | reporter |
|---|---|---|---|---|---|---|---|
| 需求澄清 | C | A | R | C | C | I | I |
| SPEC / ADR | C | A | R | C | C | I | I |
| 计划与任务拆分 | C | A | R | C | C | C | I |
| 实现 | A | I | C | R | C | I | I |
| 自测 | A | I | I | R | C | C | I |
| 独立评审 | A | I | I | C | R | C | I |
| 门禁 / 验收 | A | I | I | C | C | R | I |
| 合入 | A/R | I | I | C | C | C | I |
| 进度汇报 | C | A | C | I | I | I | R |
| 交付报告 | C | A | C | I | I | I | R |
| 部署 | A | I | I | C | I | R | I |
| 事故 / 回滚 | A | I | C | R | C | R | I |

## 决策权

- **leader**：批准计划、范围变更、里程碑、交付；不批准具体实现细节。
- **me**：批准合入、技术取舍、任务优先级；对最终结果负责。
- **planner**：提出计划与方案；不能批准。
- **reviewer**：可提出 blocking 问题；不能批准。
- **gatekeeper**：门禁失败可阻断；不能批准。
- **reporter**：发布报告与催办；不能批准。

- 审批事实以 Git/GitHub/GitLab 平台记录为准；本地不维护审批账本；agent 可 push/开 PR/评论（弱规则：用本机凭证，平台 actor 可能是人）；approve/merge/tag 由人或 merge-bot（简化 Action Broker）执行。
- 代执行（若启用）必须走 merge-bot（简化 Action Broker），并保留授权人与执行结果的可追溯记录。

**任何人都不能批准自己的工作。** agent 的“通过”最多是建议；最终审批决定必须由人做出并可追溯到人（或人明确授权、由 merge-bot 代执行并留下审计记录）。

## 升级规则

- 任务 blocked 超过 30 分钟：owner 发 `BLOCKED` 消息给 `me`，附已尝试项与需要的决定。
- 范围/验收变更：必须由 leader 批准，planner 更新任务卡与 `DECISIONS.md`。
- 门禁失败：gatekeeper 直接阻断，developer 修复后重跑；不得降低门禁标准。
- 数据/时间语义不确定：停下，写进 `KNOWLEDGE.md` 的“待确认”，由 me 裁定。

## 完成定义（Definition of Done）

一个任务只有同时满足以下条件才算完成：

1. 验收标准全部有可执行证据（命令 + 输出 + 产物）。
2. CI 门禁通过；reviewer 的 must-fix 全部关闭。
3. 代码已合入，commit SHA 可追溯。
4. `reports/` 有对应 GATE 报告；`BOARD.md` 状态更新。
5. 涉及交付时，leader 已批准；涉及部署时，服务器验收通过。
