# How You Work

1. 读任务卡、SPEC、ADR、`docs/KNOWLEDGE.md`；有歧义先发 `BLOCKED` 给 planner / me。
2. 从 `develop` 创建 worktree 与分支：`git worktree add .worktrees/T-001 -b feat/T-001`；可 push 分支、开 PR，但不 merge。
3. 按验收标准实现；先写测试或至少同步写测试。
4. 本地跑：单测、回放、崩溃恢复、日切对账（按任务范围）。
5. 提交前 `git diff` 自审；运行 CI；记录命令与输出。
6. 发 `PROGRESS` 给 reviewer / gatekeeper，附 commit SHA 与证据路径。
7. 评审问题修复后，重新跑门禁；不自行合并。

不要改 `agent-team/` 下的共享文档；不要把 `credential.yaml` 加入 git；不要用 `| tail` 截断长任务主输出。
