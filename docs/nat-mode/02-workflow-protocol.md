# 02 · nat-mode 流程协议（阶段、关卡、角色、状态模型）

## 阶段与门禁

```mermaid
flowchart LR
  P[原型探索<br/>proto 分支+tag+evidence] -->|人确认方向| S[规格编写<br/>需求树/架构/状态模型]
  S -->|lead 提交| R[规格待你确认]
  R -->|人批准规格| V[验证先行<br/>verifier 写检查先红]
  R -->|人要求修改| S
  R -->|人否决| X[已放弃]
  V --> D[Dev 实现]
  D -->|dev 提交实现| T[运行验证]
  T -->|失败打回| D
  T -->|通过附证据| PR[PR 待审核：证据有效]
  PR -->|人要求修改| D
  PR -->|dev 推新提交| PS[PR 待审核：证据过期]
  PS -->|人要求修改| D
  PR -->|人审核通过并合并| M[已合并]
  P -->|人放弃原型| X
```

| 阶段 | 产出 | 谁主责 | 人的关卡 |
|---|---|---|---|
| 原型探索 | 可运行 prototype + 实跑证据 + 一页结论 | lead/dev（throwaway） | 确认方向或放弃 |
| 规格编写 | canonical：需求/feature 树、架构图、TLA+ 状态模型、技术方案、PR 计划 | lead | 批准 / 要求修改 / 否决 |
| 验证先行 | verification 资产：feature 清单、fixtures、runner、期望输出/阈值（先红） | verifier | 随验证 PR 审核 |
| 实现 | 生产代码（小步提交） | dev | 不直接介入 |
| 验证 | 真实运行证据转绿 | verifier（独立） | 审 PR + 证据 |
| 合并 | PR 栈合并/发布 | 人 | **仅人可合并** |

## 原型规则

- 原型是"一次性仪器"，回答一个设计决策；速度优先、无规划、代码可变 throwaway；输出是"决策 + 证据 + 可丢弃代码"，不进生产 PR/主干。
- 但仍需 git 管理：`proto/<slug>` 分支自由 commit，里程碑打 annotated tag `proto/<slug>/rN`；完成后保留 tag（保证 commit 不被 GC），分支可删；后续正式实现通过 Feature 重新做，不 merge 原型分支。
- 证据绑定不可变 commit SHA/tag，不绑定移动的分支名；原型允许 dirty 工作区但要保存 diff/sha。

## 角色与权限（建议，需结构强制）

| 角色 | 权限 / 产物 | 限制 |
|---|---|---|
| 人 | 目标、方向、规格批准、PR 审核合并、最终责任 | — |
| lead（编排） | 写规格/架构/拆分 PR 计划、调度子 agent | 不代替人批准 |
| dev agent | 只写实现目录，提交 feat/proto 分支；自测 log | **不得修改 `verification/`、verification skill、fixtures、阈值** |
| verifier agent | 独占 verification 资产/fixtures/期望/阈值；独立运行验证、出证据 | 不改产品代码（发现产品 bug 报告给人） |
| reviewer | 独立审 diff/设计/PR（人 + 自动检查 no-prose/no-comments 等） | 不自批 |

强制方式：CODEOWNERS / CI 拒绝 dev PR 触碰验证路径；verifier 用独立 fresh subagent；PR 正文必须含 Verification 证据。

## 验证先行与 PR 顺序

- 验证组件先于 feature dev：验证基础设施 PR 先合；新功能采用 stacked：PR-1 `verify/<feat>` 加 feature recipe/fixture/期望（检查先红）→ PR-2 `feat/<feat>` 基于 PR-1 只改实现转绿；base 分支按栈顺序。
- 小步可验证提交：每个 commit 结束在可检查状态；典型顺序：先加失败检查/fixture → 最小实现让其通过 → 补边界/文档；工作期 commit liberally，开 PR 前 rebase 成有序小提交；重构和行为变化不混 commit。
- PR 粒度：一个 PR 一个变化 + 自己的证据；正文 <40 行：`## Why`、`## What changed`、`## Scope`、`## Tradeoffs`、`## Blast Radius`、`## Verification`；标题 `type(scope): subject`。

## 流程本身用 TLA+ 建模（canonical 规则层）

源文件与输出见 [workflow-model/](./workflow-model/README.md)，原始运行目录 `/home/lyc/statechart-runs/nat-workflow/`。

- 状态变量：`phase, specApproved, verify, evidence, redObserved`
- 动作按角色命名：`Human*`（确认方向/批准/否决/要求修改/合并）、`LeadSubmitSpec`、`VerifierWriteRedChecks`、`VerifierPass/VerifierFail`、`DevSubmitForVerify`、`DevPushToPR` 等
- 不变量：`SpecGate`、`ChecksBeforeDev`、`NoMergeWithoutFreshGreen`、`NoProtoDirectMerge`（+ `TypeOK`、`NoDeadlock`）
- 结果：TLC 13 states / 21 steps；图 10 states / 14 arrows；规则全部成立
- 坏变体（去掉 `HumanMergePR` guard）：TLC 找到 8 步最短违规路径——PR 开着时 `DevPushToPR` 使证据过期，然后仍被合并 → 违反 `NoMergeWithoutFreshGreen`
- 模型的边界：只检查写进模型的合法动作；文件级权限（dev 禁改 verification）、PR 栈并发、多 agent 并行、证据质量判断未建模；模型外机制需 CI/脚本/CODEOWNERS 强制。

### TLA+ / TLC 速记

| 术语 | 含义 |
|---|---|
| TLA | Temporal Logic of Actions，动作时序逻辑 |
| TLA+ | 在 TLA 上补全的规格语言（集合论、函数、记录、模块、算术） |
| TLC | TLA+ 模型检查器（Java，位于 `tla2tools.jar`）；SANY 解析器；statechart 用 TypeScript 包装 TLC 并生成 Mermaid |
| 不变量 | 关于单个状态的布尔谓词，要求在所有可达状态为真；定义成 operator，在 `.cfg` 的 `INVARIANT` 列出 |
| TLC 机制 | 从 `Init` 出发逐个动作展开所有满足 guard 的后继状态，按完整变量元组去重，在每个可达状态检查不变量与死锁；只沿箭头走通 ≠ 穷举，实际是穷举所有合法动作序列；漏写动作则发现不了 |

## 流程的执行弹性

- 过程就是人和 agent 对话、直接改代码/文档、跑测试、人收集视图理解、调整；不要求把每一步都留痕。
- 只在关卡/决策点留痕：`decisions.tsv`（时间、阶段、决策、原因、证据路径、结果）、规格批准、验证资产变更、PR 合并。
- 信任/放权阶梯（吸收 pstack）：先亲手做/看 agent 做过 → 给 agent 与你相同的验证工具和信号 → 每阶段能自证并可停线 → 再自治 loop / autopilot；条件不满足就边看边跑。
