# 04 · Git、worktree、IDE 与 evidence 管理

## 仓库拓扑：团队 repo / 个人 fork / 本地 worktree

```text
upstream 团队主 repo（受保护，只接受 PR 合并）
  main                          ← 生产分支，人审核后合并
  release/*（可选）
origin 个人 fork
  main                          ← 只快进同步 upstream/main
  feat/<slug>                   ← 正式 PR 分支，向 upstream/main 提 PR
  proto/<slug>                  ← 原型分支，永不向 upstream 开 PR
  tag: proto/<slug>/r1, r2      ← 原型里程碑（annotated tag，防 GC）
本地容器（IDE 打开的根）
  repo/                         ← 主 worktree，检出 main，保持干净
  worktrees/
    verify-replay/              ← 检出 verify/replay-runner
    feat-verify-first/          ← 检出 feat/verify-first
    proto-live-monitor/         ← 检出 proto/live-monitor
  evidence/                     ← 所有运行证据（git 外）
  market-recorder.code-workspace
```

| 项 | 规则 |
|---|---|
| 原型分支 | 也要 git 管理；自由 commit（前缀 `proto:`），完成后打 tag；不合并主干、不开生产 PR |
| 正式分支 | 从 `upstream/main` 拉出：`feat/` `fix/` `docs/` `chore/` `verify/`；rebase 保持线性；不把 upstream merge 进特性分支 |
| fork/upstream | fork main 只快进；PR = fork 分支 → upstream main；栈式 PR 的 base 是前一个分支，合并后 retarget |
| 提交粒度 | 原型随意；正式：一个 commit 一个可验证单元；顺序：失败检查/fixture → 最小实现通过 → 边界/文档；重构与行为不混；开 PR 前 rebase 成有序小提交 |
| PR | 一个 PR 一个变化 + 证据；正文 <40 行固定标题；`type(scope): subject` |
| 禁止 | 原始 evidence 大文件、密钥/credential 不进 git；不直接推 upstream main |

## worktree 概念与 IDE 使用

- git worktree = 同一仓库多工作目录，共享 `.git` 对象库和分支；每个 worktree 独立工作文件、index、HEAD/分支、untracked 文件、venv/node_modules/构建缓存。不是 clone。
- 同一分支不能在两处同时检出；同一分支写入串行。
- 容器布局：`~/projects/<project>/{repo, worktrees/, evidence/}`；worktree 平铺在 `worktrees/`，不嵌套在 `repo/` 内（避免主工作区把 worktree 当 untracked、IDE 重复索引）。
- Cursor/VS Code：GitLens 识别 linked worktree（可打开/切 worktree）；每个 worktree 一窗口或多根 `.code-workspace`；markmap 插件看 `docs/*.md`；把 `worktrees/**/node_modules`、`.venv`、`evidence/` 加入 watcher/search exclude；终端在对应 worktree 文件夹打开。
- 清理：`git worktree remove <path>`（脏目录需 --force，慎用）、`git worktree prune`；`git worktree lock` 保护长跑 agent worktree；pstack `worktree-cleanup` playbook 按 merge 状态/未提交改动分类清理。

```bash
cd ~/projects/market-recorder/repo
git worktree add ../worktrees/verify-replay -b verify/replay-runner main
git worktree add ../worktrees/feat-x -b feat/x main
git worktree list
git worktree remove ../worktrees/feat-x
```

## 为什么验证组件要独立 worktree + 先于 feature

- 会话开始时主工作区常有未 commit / 未 push 代码；验证改动混入会污染 PR diff、看不清 red→green 顺序。
- 顺序：基线 trunk 含已有 verification skill（现有行为全绿）→ 验证基础设施改动走 `verify/<slug>` PR 先合 → 新功能 stack：`verify/<feat>`（feature recipe/fixture/期望，先红）+ `feat/<feat>`（基于 verify 分支，只改实现转绿）。verifier 拥有验证资产，dev 不改。

## 什么进 git、什么不进

| 内容 | git | 位置 | 备注 |
|---|---|---|---|
| `SKILL.md`、`features/*.md` | ✅ | `.claude/skills/verify-<app>/` | agent 源 + 人视图 canonical |
| harness / replay runner 脚本 | ✅ | 同上 `scripts/` | 重要测试组件，随 PR 走 |
| 真实录制 fixture + provenance | ✅ | 同上 `fixtures/` | 小样本；来源 run_id/commit/sha256；大文件用 LFS/外部 |
| oracle / 期望 / 阈值 | ✅ | verification 资产 | dev 不可改 |
| 原始 evidence（records.jsonl、日志、trace、时钟样本） | ❌ `.gitignore` / 仓库外 | `evidence/` | 通过 manifest/run_meta 绑定 commit SHA；可保留可丢弃 |
| 密钥 / credential | ❌ | 外部 | 永不打印、复制、提交 |

## Evidence 溯源

- 原则：evidence 绑定**不可变 commit SHA/tag**，不绑定会移动的分支名。
- `run_meta.json` 记录：run_id（`<时间>-<slug>-<短sha>`）、mode（prototype/feature/verification）、git {branch, commit, tag, dirty, dirty_diff_sha256}、commands、artifacts[{path,bytes,sha256}]、retention（keep/disposable）。
- 原型允许 dirty，但保存 `diff.patch` 并记哈希；正式验证/PR 证据要求 clean commit。
- 可丢弃的 evidence 删除后，`runs/index.jsonl` 与 `decisions.tsv` 仍保留"哪次运行、哪个 commit、结论"；进 git 的只有小摘要（summary 数字、report、截图、manifest 摘要）。
- 生成器（`live_session.py`、`run_scenario.py`、helper）应自动写入 git 字段，不靠手填。

## 当前仓库状态与建议

- `/home/lyc/try-pstack` 是 git 仓库（`master`），全部文件 untracked；`market-recorder` 未作为独立 repo 初始化；没有 commit 基线。
- 建议下一步：整理容器布局（`repo/` + `worktrees/` + `evidence/`）；做干净的 trunk 基线提交（源码 + verification skill + `.gitignore` 忽略 `evidence/` 原始数据与密钥）；之后所有 `proto/`、`verify/`、`feat/` 改动都从 worktrees 开出并走 PR 栈。
