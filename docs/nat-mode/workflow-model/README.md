# nat-workflow：nat-mode 流程 TLA+ 原型

原始运行目录：`/home/lyc/statechart-runs/nat-workflow/`（含交互式 `out-2/viewer.html`）。
这里保存 canonical 源与小体积输出，便于随 agent-team 文档一起管理。

## 文件

| 文件 | 说明 |
|---|---|
| `Workflow.tla` / `Workflow.cfg` | 干净模型：5 个状态变量、14 个动作、4 条不变量 |
| `WorkflowBroken.tla` / `WorkflowBroken.cfg` | 坏变体：去掉 `HumanMergePR` 的 guard，用来证明模型能抓 bug |
| `view.mjs` | 状态/箭头/分组的中文投影（statechart `--view` 模块） |
| `make-viewer.mjs` | 根据 `chart.mmd` 生成 Pele 交互式 `viewer.html` 的辅助脚本 |
| `out-clean/` | 干净模型输出：`chart.mmd`、`chart.svg`、`report.md`、`tlc.out` |
| `out-broken/` | 坏变体输出：包含 `NoMergeWithoutFreshGreen` 的最短 8 步违规路径 |

## 模型要点

状态变量：`phase, specApproved, verify, evidence, redObserved`
阶段：Prototyping → SpecDraft → SpecReview → VerifyFirst → Implementing → VerifyRun → PRReview → Merged / Rejected

不变量（cfg 中 INVARIANT）：

- `TypeOK` — 变量都在有限域内
- `SpecGate` — 进入验证/实现/审核/合并前必须有人批准规格
- `ChecksBeforeDev` — dev 开始前 verifier 检查已存在且见过失败（红）
- `NoMergeWithoutFreshGreen` — 合并必须是绿验证 + 新鲜证据（PR 开着时 dev 推新提交会使证据过期）
- `NoProtoDirectMerge` — 原型不能绕过规格直接合并

## 结果

- 干净模型：TLC 13 states / 21 steps；图 10 states / 14 arrows；`TypeOK, SpecGate, ChecksBeforeDev, NoMergeWithoutFreshGreen, NoProtoDirectMerge, NoDeadlock` 全部成立（exit 0）。
- 坏变体：`NoMergeWithoutFreshGreen breaks`，最短路径 8 步（exit 1）：

```
原型探索中 → 你确认原型方向 → 编写规格 → 你批准规格 → 验证先行 → Dev 实现中
→ 运行验证 → PR 待你审核（证据有效）→ dev 向已开 PR 推新提交（证据过期）
→ 你审核通过并合并 → 已合并
```

## 重跑

```bash
SKILL=~/.claude/plugins/cache/cursor-plugins/pstack/0.15.51/skills/statechart
export TLA2TOOLS=~/.cache/statechart-tools/tla2tools.jar
export JAVA=$(find ~/.cache/statechart-tools -path '*/bin/java' -type f | head -1)
D=/home/lyc/statechart-runs/nat-workflow
"$SKILL/scripts/statechart" "$D/Workflow.tla" --config "$D/Workflow.cfg" --view "$D/view.mjs" --out "$D/out-new"
```

TLC 机制备注：TLA+ 描述初始状态、动作（guard + 下一状态）与不变量；TLC 从 `Init` 出发穷举所有满足 guard 的动作可达状态（去重），在每个可达状态检查不变量与死锁；只检查模型写出的动作，模型外的行为（如文件权限）需用 CODEOWNERS/CI 强制。
