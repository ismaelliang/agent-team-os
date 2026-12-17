# 01 · 人看结构视图，agent 读 canonical 源

## 核心区分

| 角色 | 输入形态 | 需要什么 |
|---|---|---|
| agent / LLM | 平铺文字（prompt、源码、规范、命令） | 完整、精确、可执行、可引用路径 |
| 人脑 | 结构化的层级信息 | 目标、层级、关系、状态、证据摘要；不逐行读代码/日志 |

> 原则：**不要给人直接看大段代码或 agent-facing 文档**；人也从结构层级里提取意义，所以先给结构（树/图/表/一屏），细节用路径按需下钻。

## canonical 与派生视图

- **canonical（规范源 / single source of truth）**：agent 读写、脚本可校验的源文件。
- **派生视图**：从 canonical 自动生成给人看，不手工改副本，防止漂移。

| 层 | canonical（agent 读、可机检） | 人看的视图 |
|---|---|---|
| 需求 / product | 需求 `.md`（feature 列表、验收句、非目标）+ `decisions.tsv` | markmap 需求树、一页原型结论 |
| 行为 / 状态 | `TLA+ .tla/.cfg` + `view.mjs` | statechart Mermaid / SVG / viewer |
| 技术方案 / 架构 | 架构 `.md`、类型/接口、数据格式 | C4 / Excalidraw / Mermaid 架构图 + 取舍表 |
| 代码设计 | 实际源码、类型、模块边界 | 目录/模块树 + 每模块一句话职责 |
| 验证 | 项目级 verification skill（`SKILL.md`、`features/`、fixtures、runner、oracle/阈值） | verify overview：feature 树 + 状态表 + 证据摘要 |
| 交付 | commits / PR 正文 + evidence 路径 | 一页 PR 简报（Why/What/Scope/Tradeoffs/Blast Radius/Verification） |

工具：markmap 看 md 树；statechart 从 TLA+ 投影 Mermaid 并校验投影忠实；Excalidraw/Mermaid 画架构；监控 Web 页展示运行时；`show-me-your-work` 的 `decisions.tsv` 做决策索引。

## 双层产物（nat-mode 硬规则）

1. **agent-facing canonical**：写详细、写精确命令、写可执行判据，存放于仓库；**不在对话回复里整篇倾倒**。
2. **human view**：从 canonical 生成的一屏：目标 → 一张结构图 → 状态/证据摘要（真实输出几行 + 路径）→ 待决策点 → 原始文件路径。
3. 每次交付回复采用固定格式：目标 / 结构图 / 证据与数字 / 需要人决策的点 / 路径；原始文档与代码留给下钻。

## 教训：create-verification-skill 的输出不是给人看的

- `create-verification-skill` 明确写 "You write the generator's output for the next agent, not for a human"：生成的是 agent 冷启动读的 `SKILL.md`、feature 文件（精确命令、恢复步骤、Gotchas）、helper 脚本。
- 直接把生成内容/结构倒给人 → 信息过载；人接收不了精确命令文字和代码。
- 正确交付：生成后追加 human overview（feature 树 + 每个 feature 的入口/证明方式/验证状态：✅ 已实跑 / 🟡 冒烟 / ⚠️ 需开市或未验证），原始文件只给路径。
- 人 review 的是 overview 和实际证据输出；调整时指向 overview 上的具体节点，而不是让人读 SKILL.md。
- 同样适用于 markmap：需求/功能树是给人脑的，表格适合 agent；两者都可以从同一份 canonical 生成。

## User POV 一词

- POV = Point Of View（视角）。
- feature map 的 `How to get to it (user POV)` = 从用户视角怎么触发/进入功能（按钮、快捷键、CLI 命令、HTTP 入口、交易时段等），区别于实现视角的内部函数调用。
- 目的：验证必须走用户真实路径，而不是只测内部函数。

## 人怎么把控 agent 的产出（围绕的原则）

1. **代码、单测、运行结果为事实**：真实产物/证据，不是自述。
2. **build trust 倒金字塔**：prototype 实跑 → 人确认 → 规格 → 验证先行 → 小步实现 → PR，逐层建立信任并逐级放权。
3. **降低心智成本**：markmap、prototype、verification overview、监控页、一页 PR。
4. **git 可管理**：小步 commit、PR 栈、分支/worktree 隔离、verifier 所有权，人可审 diff、拒绝、回滚。
5. **过程留痕稀疏**：探索期对话、试错、改代码不必全留档；只在决策和关卡留痕（方向确认、规格批准、验证资产变更、PR 合并），给目标 + 上下文 + 约束，发挥模型执行能力。
