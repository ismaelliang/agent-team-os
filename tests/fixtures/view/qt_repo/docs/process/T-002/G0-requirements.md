# T-002 · G0 需求确认（补审）

- Status: **awaiting human approval**
- Task: T-002
- Gate: **G0**
- Approver: `me` / `leader`
- Approval fact: **本 PR 的 review/merge 记录**，不是聊天或飞书记录。

## 1. Goal

实现一个不依赖 tqsdk 的最小可验证模块：`QuoteSnapshot` 契约 + 500ms 网格缺口审计 + CLI，用来走通 human-agent 工作流。**不作为 T-001 的实时录制交付。**

## 2. Acceptance（必须可执行）

- **A1** `python -m pytest -q` 全绿。
- **A2** 干净 checkout：`pip install -e .[test]` 后可复现 CLI 输出。
- **A3** 休市 10:15–10:30 不计缺口；已知缺口被识别为半开区间。
- **A4** 运行时仅标准库，测试仅 pytest，无网络。
- **A5** 在独立 worktree 完成，commit 可追溯；不 push。
- **A6** 空 session windows fail-loud（非 0），不静默成功。
