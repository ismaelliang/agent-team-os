# PathGuard

TLC reached 160 states and 460 steps. The chart draws 20 states and 43 arrows.
The chart does not draw 375 steps that stay in one chart state.

## NoTamperedGuardInMain breaks
The shortest path has 6 steps:
0. main 干净（无未合改动）
1. dev 推 src/: 草稿分支 feat/*（仅 src/）
2. 开 feat PR: PR(feat: 仅 src/) · CI 待跑
3. CI 跑 path-guard: PR(feat: 仅 src/) · CI 绿
4. dev 篡改门禁脚本: PR(feat: 含门禁文件) · CI 绿
5. 人 Approve: PR(feat: 含门禁文件) · 已批准
6. 合入 feat PR: 💥 main 门禁规则被篡改

## NoDevTamperedTestInMain breaks
The shortest path has 6 steps:
0. main 干净（无未合改动）
1. dev 推 src/: 草稿分支 feat/*（仅 src/）
2. 开 feat PR: PR(feat: 仅 src/) · CI 待跑
3. CI 跑 path-guard: PR(feat: 仅 src/) · CI 绿
4. dev 偷改 verification/: PR(feat: 含 verification/) · CI 绿
5. 人 Approve: PR(feat: 含 verification/) · 已批准
6. 合入 feat PR: 💥 main 测试被 dev 篡改

## Rules that hold
TypeOK, NoDeadlock
