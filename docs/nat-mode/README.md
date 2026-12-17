# nat-mode 方法结论整理（2026-12-17）

> 来源：2026-12-17 在 `/home/lyc/try-pstack` + `market-recorder` 项目上演练 human-agent team 推进方法的对话与方法论讨论。
> 目标：为个人模式 `nat-mode`（类似 pstack 的 `poteto-mode`）沉淀可执行的结论、规则与原型。
> 本文档集是方法笔记/草案，不是已批准流程变更；正式纳入 `CHARTER.md` / `GATES.md` / `PROTOCOL.md` 需走 ADR/PR 由人批准。

## 文档索引

| 文件 | 内容 |
|---|---|
| [01-human-views-and-canonical.md](./01-human-views-and-canonical.md) | 人看结构视图、agent 读 canonical 源；双层产物；create-verification-skill 展示方式的教训 |
| [02-workflow-protocol.md](./02-workflow-protocol.md) | nat-mode 流程状态机、角色权限、关卡、原型/规格/验证先行/PR；TLA+ 模型结果与 TLC 机制 |
| [03-verification-and-test-as-data.md](./03-verification-and-test-as-data.md) | verification skill 的生成/维护、feature map、user POV、test-as-data、真实 API / replay runner |
| [04-git-worktree-evidence.md](./04-git-worktree-evidence.md) | 团队 repo/fork 分支模型、提交粒度与 PR 栈、worktree + IDE 布局、evidence 溯源、tracked/ignored 边界 |
| [05-pstack-poteto-analysis.md](./05-pstack-poteto-analysis.md) | poteto-mode / pstack 的文档结构、playbook/skill 关系、automate-me、build trust 倒金字塔的落地位置 |
| [06-market-recorder-practice.md](./06-market-recorder-practice.md) | 本次行情录制项目的实操记录：prototype、服务器验证、verification skill 生成与证明、数字与路径 |
| [workflow-model/](./workflow-model/README.md) | `/home/lyc/statechart-runs/nat-workflow` 的 TLA+ 流程模型、statechart 输出与坏变体反例（已拷入） |
| [path-guard-proto/](./path-guard-proto/MARKMAP.md) | CODEOWNERS + path-guard + 双 GitHub App 隔离原型：本地沙箱、TLA+ 图、真实 GitHub PR #14–#17 证据 |

## 一页总览（核心结论）

```mermaid
flowchart LR
  P[Prototype<br/>一次性仪器<br/>proto 分支+tag+evidence] --> H1{{人确认方向}}
  H1 --> S[Spec / 架构 / 状态模型<br/>canonical + 人视图]
  S --> H2{{人批准规格}}
  H2 --> V[Verification 先行<br/>检查先红 / fixture / runner]
  V --> D[Dev 实现<br/>不能改 verification]
  D --> G[验证转绿 + 证据]
  G --> H3{{人审核 PR 并合并}}
```

1. **倒金字塔 build trust**：先低成本 prototype 实跑拿到事实 → 人确认方向 → 规格与形式化模型 → 验证先行（先红）→ 小步实现 → PR 审核合并；信任逐层建立，越往上越自动化（autonomous / autopilot）。
2. **双层产物**：canonical 文件（代码/单测、`.tla`、feature map、fixtures、架构 md）给 agent 读写、可机检；人只看由它派生的视图（markmap、Mermaid/Excalidraw、statechart、监控页、verify overview、一页 PR 简报），不直接读大段代码/日志/agent-facing 文档。
3. **代码/运行/检查是事实**：prototype 要真跑、验证要走真实进程/UDP/HTTP/CLI，数字过 benchmark 口径；不靠 agent 自述。
4. **test-as-data**：真实录制数据是 fixture，runner（replay feed）通用，oracle（期望/不变量）独立；新增场景 = 新增数据而不是新写测试代码。
5. **角色隔离**：人定目标/批方向/批规格/审合并；lead 写规格拆任务；dev 只改实现；verifier 独占 verification 资产、fixtures、阈值；dev 禁改验证资产（用 CODEOWNERS/CI 强制）。
6. **流程本身也可建模**：`Workflow.tla` + `view.mjs` 作为 nat-mode 规则 canonical；TLC 穷举 13 状态/21 步，4 条不变量成立；去掉合并守卫的坏变体给出 8 步违规路径（dev 向已开 PR 推新提交 → 证据过期 → 合并）。
7. **git 管理**：原型也要 git（`proto/<slug>` 分支 + tag，不合并主干）；生产分支/PR 栈小步可验证提交；verification 资产先于 feature dev（stacked PR：verify 先红 → feat 转绿）；worktree 隔离并行任务；evidence 不入 git，用不可变 commit SHA/tag + run_meta + index 溯源；fixtures/skill/runner 入 git。
8. **poteto-mode 结构**：mode 是统一入口 SKILL.md，按自然语言路由到 playbook（场景流程），playbook 再渐进披露引用 skill/principle；pstack 本地源在 `~/.claude/plugins/cache/cursor-plugins/pstack/0.15.51/`，已有个人 mode 生成器 `/automate-me`（挖历史 + 设计流程）。
9. **本次实操产出**：`market-recorder` 的 project-local verification skill `.claude/skills/verify-market-recorder/` 已生成并真实跑通 `record-ticks`（证据 `evidence/verify/20261217-150002-verify/`）；`live-session-monitor` 的 live 部分尚未在盘中验证；行情录制 prototype 在本地 WSL 与北京服务器均实际跑过并产出证据。

## 待办 / 下一步

- [ ] 把 `verify-market-recorder` 纳入 git 基线；按 04 的容器布局整理 `/home/lyc/try-pstack` 并补 `.gitignore`（evidence 原文件、密钥）。
- [ ] 给 verification skill 补两 feature：真实 API（开市才可证明）与 replay runner + 真实录制 fixture（test-as-data）；用 `/pstack:maintain-verification-skill` 维护。
- [ ] 从 `features/*.md` + evidence 自动生成人看的 `verify-overview`（树 + 状态表 + 证据摘要）。
- [ ] 搭 `nat-mode` v0：SKILL.md 路由 + playbooks（prototype/spec/multi-phase-plan/feature/verification-change/opening-a-pr）+ 角色 agents（lead/dev/verifier/reviewer）+ templates + scripts（worktree/evidence/overview）。
- [ ] 把 `Workflow.tla` 的不变量（`SpecGate`、`ChecksBeforeDev`、`NoMergeWithoutFreshGreen`、`NoProtoDirectMerge`）逐步映射为 CI/脚本/CODEOWNERS 可执行检查；扩展模型覆盖 PR 栈并发与角色文件权限后再纳入 `docs/process/`。
- [ ] 用 `/automate-me` 机制挖掘个人习惯偏好，与上述“设计出来的协议”合并为个人 `nat-mode`。
