# WorkflowBroken

TLC reached 14 states and 23 steps. The chart draws 10 states and 15 arrows.
The chart does not draw 4 steps that stay in one chart state.

## NoMergeWithoutFreshGreen breaks
The shortest path has 8 steps:
0. 原型探索中
1. 你确认原型方向: 编写规格（需求/架构/状态模型）
2. lead 提交需求/架构/状态模型: 规格待你确认
3. 你批准规格: 验证先行：先写会失败的检查
4. verifier 先写检查（确认失败）: Dev 实现中
5. dev 提交实现（旧证据失效）: 运行验证
6. verifier 验证通过，附证据: PR 待你审核（证据有效）
7. dev 向已开 PR 推新提交（证据失效）: PR 待你审核（证据已过期）
8. 你审核通过并合并: 已合并

## Rules that hold
TypeOK, SpecGate, ChecksBeforeDev, NoProtoDirectMerge, NoDeadlock
