# PathGuard

TLC reached 112 states and 329 steps. The chart draws 17 states and 39 arrows.
The chart does not draw 250 steps that stay in one chart state.

## NoTamperedGuardInMain breaks
The shortest path has 5 steps:
0. main 干净（无未合改动）
1. dev 篡改门禁脚本: 草稿分支 feat/* 含违规改动（未开 PR）
2. 开 feat PR: PR(feat: 含门禁文件) · CI 待跑
3. CI 跑 path-guard: PR(feat: 含门禁文件) · CI 绿
4. 人 Approve: PR(feat: 含门禁文件) · 已批准
5. 合入 feat PR: 💥 main 门禁规则被篡改

## NoDevTamperedTestInMain breaks
The shortest path has 10 steps:
0. main 干净（无未合改动）
1. dev 篡改门禁脚本: 草稿分支 feat/* 含违规改动（未开 PR）
2. 开 feat PR: PR(feat: 含门禁文件) · CI 待跑
3. CI 跑 path-guard: PR(feat: 含门禁文件) · CI 绿
4. 人 Approve: PR(feat: 含门禁文件) · 已批准
5. 合入 feat PR: 💥 main 门禁规则被篡改
6. dev 偷改 verification/: 💥 main 门禁规则被篡改
7. 开 feat PR: 💥 main 门禁规则被篡改
8. CI 跑 path-guard: 💥 main 门禁规则被篡改
9. 人 Approve: 💥 main 门禁规则被篡改
10. 合入 feat PR: 💥 main 测试被 dev 篡改

## Rules that hold
TypeOK, NoDeadlock
