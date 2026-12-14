# Agent Team OS

> 总计划/代号索引：`INDEX.md`；查代号：`python scripts/lookup_id.py <ID>`。

这是“AI 员工团队”的操作系统，不是产品代码。产品仓在 `../qt-snapshot-recorder`。

## 解决的问题

1. 群里放 bot，不等于每个 bot 常开一个 CLI。这里是 **一个 Bridge + 按任务拉起 CLI** 的团队运行层。
2. 多个 agent 需要共享同一套事实，又不能互相污染。这里用 **真相层级 + 单写者 + 上下文编译器**。
3. 每个 agent 像员工一样有角色、权限、记忆、汇报线。这里用 **profile + RACI + 工具白名单 + 独立 worktree**。
4. leader 不做具体事，只接收计划、进度、feat 提交、交付报告。这里用 **reporter + 审批卡 + 证据包**。

## 目录

| 路径 | 作用 |
|---|---|
| `TEAM.md` | 团队拓扑：人、agent、bot、Bridge、CLI 的关系 |
| `CHARTER.md` | 使命、原则、RACI、决策权、升级规则 |
| `PROTOCOL.md` | 消息信封、任务卡、报告模板、审批与交接协议 |
| `GATES.md` | 人工门禁 G0–G3、问题路由、角色权限、流程修改方法 |
| `BOARD.md` | 唯一的任务状态板（单写者） |
| `KNOWLEDGE.md` | 经确认的共享知识（append-only） |
| `DECISIONS.md` | ADR 索引 |
| `RISKS.md` | 风险登记册 |
| `agents/` | 5 个角色档案与私有记忆 |
| `tasks/` | 任务卡 |
| `reports/` | PLAN / PROGRESS / REVIEW / GATE / DELIVERY 报告 |
| `scripts/teamctl.py` | 本地团队总线与上下文编译器 |
| `bridge/` | 飞书 Bridge 设计、transport 与部署件 |
| `bus/` | 运行时消息与审批日志（gitignored） |

## 快速开始

```bash
# 1) 看团队拓扑与协议
sed -n '1,200p' TEAM.md
sed -n '1,240p' PROTOCOL.md

# 2) 看任务卡
cat tasks/T-001-au-recorder.md

# 3) 编译某个角色的上下文（不调用模型，只组装 brief）
/home/lyc/miniconda3/envs/qt2026/bin/python scripts/teamctl.py brief --role planner --task T-001

# 4) 本地发一条计划消息，模拟 leader 审批
/home/lyc/miniconda3/envs/qt2026/bin/python scripts/teamctl.py post   --from planner --to leader,me --type PLAN --task T-001   --artifact reports/PLAN-001.md --body "Plan v1 ready for approval" --approval

/home/lyc/miniconda3/envs/qt2026/bin/python scripts/teamctl.py pending
```

## 真相层级

1. **产品 repo 的代码与测试**：唯一可执行真相。
2. **team repo 的协议、任务卡、报告、证据**：共享上下文与审计记录。
3. **飞书群消息**：事件流、通知、审批入口，不是真相。
4. **agent 私有记忆**：个人笔记，不得作为决策依据。

## 硬性红线

1. 不提交密钥、凭证、真实账号。
2. 没有验收证据，不得宣称完成。
3. agent 不得自批；最终点通过必须是人。
4. 一个任务一个 owner、一个 worktree；共享文件单写者。
5. 缺配置、缺数据、契约不符必须报错，不得静默回退。
