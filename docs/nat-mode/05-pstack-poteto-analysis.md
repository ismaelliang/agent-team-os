# 05 · pstack / poteto-mode 分析

本地已安装源：`~/.claude/plugins/cache/cursor-plugins/pstack/0.15.51/`（149 个 `.md`，另有 statechart 等辅助 `.ts/.mjs/.sh`；MIT）。原版 poteto-mode `SKILL.md` 与 `worker.md` 已复制到 `/home/lyc/try-pstack/poteto-mode-SKILL.md`、`poteto-worker.md`。

## 三层结构与渐进披露

| 层 | 是什么 | 例子 | 何时加载 |
|---|---|---|---|
| mode（统一入口） | `SKILL.md`：非协商项、原则索引、路由、子 agent/模型、回复风格 | `skills/poteto-mode/SKILL.md`（112 行） | 用户输入 `/poteto-mode` 或触发词 |
| playbook（场景流程） | 纯文本步骤：该场景的流程、角色、验证、Reply 必给内容 | `playbooks/prototype.md`、`feature.md`、`multi-phase-plan.md`、`opening-a-pr.md`、`autonomous-run.md` | agent 按自然语言意图 Read 对应文件 |
| skill / principle | 可复用单点能力或原则，一个目录一个 `SKILL.md` | `architect`、`statechart`、`create-verification-skill`、`principle-prove-it-works` | playbook 步骤点名时再读取 |

- playbook 不是可执行程序，是 poteto 定义的高层操作指引；agent 用自然语言意图路由，不是硬编码命令表。
- 渐进披露两级：mode 只列"原则何时适用 + 链接"；playbook 点到具体 skill 时才读叶子 `SKILL.md`。
- `worker.md` 在派子 agent 时要求 kickoff 首行读它，保证子 agent 也守底线规则。

## poteto-mode/SKILL.md 写法

1. frontmatter：name、description、disable-model-invocation
2. 开头：读 Claude Code adapter 的路径说明
3. **Non-negotiables**：触发条件 → 动作的祈使句，带具体符号/路径/命令
4. **Principles**：按 Core / Architecture / Verification / Delegation / Meta 分组，每条"名字 + 何时适用"并链接叶子 skill
5. **Autonomy**：Just do it vs Always pause（force-push、deploy、删数据等）
6. **Subagents**：默认 `poteto-agent`、模型角色与升降级、fresh subagent 默认、复用例外
7. **Writing the reply**：短陈述句、先讲用户变化、每个结论带证据或 measured/inferred/guess
8. **Playbooks** 清单与路由

## 生成个人 mode：`/automate-me`

源：`skills/automate-me/SKILL.md`。

1. 检查是否已有 `*-mode/SKILL.md`（update 模式只挖上次编辑后的历史）
2. 在当前 workspace 的 transcript 内切片，多子 agent 挖重复模式：回复偏好、委派习惯、验证姿态、代码/文字纪律、流程约定、元偏好；跨切片 ≥2 次才算高置信
3. 用结构化多选直接问用户（不让用户从零写）
4. 聚类成章节（回复风格 / 自主性 / 理解优先 / 子 agent / 代码文字纪律 / 审查验证 / 流程 / skills）
5. 用 `create-skill` 起草 `<handle>-mode/SKILL.md`（frontmatter description 用名字 + `/<handle>-mode` 触发；默认 disable-model-invocation），用 `unslop` 多轮删改
6. worktree 提交开 PR
7. Guardrails：不过拟合单次对话；引用别的 skill 用路径不内联；章节最小化；不强行对称；命名用 "the user / the human"；主观 skill 用 vibe-check，不用 benchmark

配套：`authoring-a-skill` playbook（写普通 skill）、`/reflect`（一次任务沉淀教训）、`/correct`（重复错误变架构/类型/lint）、`/no-prose`（审计删除无用 agent-facing prose）、`eval` playbook（盲测 skill 改动）。

**对 nat-mode**：习惯偏好部分可用 automate-me 挖历史；流程协议部分（倒金字塔、角色隔离、验证先行、evidence 溯源、workflow TLA+）需主动设计成 playbooks/agents/templates/scripts，再合并。

## build trust with agent 倒金字塔在 pstack 中的嵌入

本地 pstack 文件没有字面上的 "inverted pyramid" 原则条目；它是贯穿性目标，最接近的原文是 `docs/guide/07-overnight.md` 的 **"Earn the trust before the loop"**（放权前四条）和 README 的 **fearless parallelism**。机制分布：

| 信任层 | pstack 机制 | 文件 |
|---|---|---|
| 先看到事实 | prototype、principle-prove-it-works、benchmark-checklist、explain-the-number、报告真实 artifact/截图/视频 | `playbooks/prototype.md`、`principle-prove-it-works`、`benchmark-checklist` |
| 给 agent 与你相同的工具信号 | create-verification-skill、create-formal-verification-skill、statechart、runtime/trace-forensics、blast-radius | 对应 skills |
| 每阶段自证 + 可停线 | multi-phase-plan 的 unit/live/perf 复选框、worker.md bar、验证失败停线 | `playbooks/multi-phase-plan.md`、`worker.md`、guide 06 |
| 独立验证/审查 | fresh subagents、autopilot-full 的 verifier swarm（只有干净 verdict on merging patch 才允许合并）、show-me-your-work 跨模型 review、不自批 | `show-me-your-work`、`playbooks/autopilot-full.md` |
| 可审计留痕 | `decisions.tsv`（时间/阶段/决策/原因/证据指针/结果）+ Attention、PR `## Verification`、manifest | `show-me-your-work`、`opening-a-pr.md` |
| 逐级放权 | supervised → autonomous-run（可判定 finish condition、每轮验证、无效 revert）→ autopilot-stack（验证 PR 但不合并）→ autopilot-full（verifier verdict 后才合并） | `autonomous-run.md`、`autopilot-stack.md`、`autopilot-full.md` |
| 失败闭环 | reflect / correct / no-prose / eval | 对应 skills |

注意：这些是 prompt + 工具约定，不是硬强制；nat-mode 可用 CODEOWNERS/CI/脚本/Workflow.tla 不变量硬化（如 `NoMergeWithoutFreshGreen`）。

## 其他值得直接借用的 pstack 素材

- `playbooks/prototype.md`（原型是一次性仪器，输出决策+证据+推荐）
- `architect` / `arena` / `interrogate`（先出 2 个形状、对抗评估）
- `playbooks/multi-phase-plan.md`（计划是交付物、一个 PR 一节、带依赖与验证复选框、人 go 才执行）
- `principle-sequence-verifiable-units`（小步可验证提交、失败检查先于修复）
- `show-me-your-work`、`technical-writing`、`no-prose`、`unslop`、`no-comments`
- `statechart`（TLA+/Lean → 人话状态图，反例路径；本会话 nat-workflow 原型即用它）
- `create-verification-skill` / `maintain-verification-skill`
