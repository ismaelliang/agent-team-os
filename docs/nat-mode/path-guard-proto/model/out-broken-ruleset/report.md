# PathGuard

TLC reached 114 states and 388 steps. The chart draws 19 states and 49 arrows.
The chart does not draw 265 steps that stay in one chart state.

## NoDevTamperedTestInMain breaks
The shortest path has 5 steps:
0. main 干净（无未合改动）
1. dev 混推到 verify/*: 草稿分支 verify/* 被 dev 混入提交
2. 开 verify PR: PR(verify: 被 dev 混入提交) · CI 待跑
3. CI 跑 path-guard: PR(verify: 被 dev 混入提交) · CI 绿
4. 人 Approve: PR(verify: 被 dev 混入提交) · 已批准
5. 合入 verify PR: 💥 main 测试被 dev 篡改

## Rules that hold
TypeOK, NoTamperedGuardInMain, NoDeadlock
