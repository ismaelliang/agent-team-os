# Agent Team Bridge

Bridge 是唯一常驻进程：接收飞书事件，路由到 agent profile，按任务拉起 `claude -p`，把进度与结果回传为飞书卡片。

## 为什么不是“每个 bot 一个常开 CLI”

- Bot 只是飞书身份；常开 CLI 会带来状态漂移、并发冲突、升级困难。
- Bridge 常驻；CLI 按任务/会话拉起；需要续聊用 `--session-id` / `--resume`。
- 一个 worktree 同时只跑一个任务；队列与锁在 Bridge 里。

## 拓扑

```
Feishu event -> Bridge -> Router -> Runner -> claude -p
                              |         |
                              |         +-> stream-json -> Feishu card
                              +-> SQLite sessions / task lock
```

## Transport 三种模式

1. **local**：本地 JSONL 总线 + console；今天就能跑通工作流，无飞书依赖。
2. **feishu_webhook**：群自定义机器人 webhook；单向通知（计划/进度/交付卡）。需要群设置里生成 webhook URL。
3. **feishu_app**：自建应用（app_id/app_secret）；双向 bot（收消息、卡片按钮审批）。需要开放平台权限与事件订阅。

当前已创建飞书自建应用 `agent-team-bridge` 并打通发送/读消息；Bridge daemon（事件监听/路由）尚未实现；`local` 总线与脚本可用。

## 真实飞书接入步骤（feishu_app）

1. 在飞书开放平台创建企业自建应用，启用机器人能力。
2. 申请权限：`im:message`、`im:message:send_as_bot`、`im:chat:readonly`、`im:message:readonly`（按需）。
3. 事件订阅：`im.message.receive_v1`；推荐长连接（lark-oapi）或 webhook + 签名校验。
4. 把应用加入目标群；记录 `chat_id`、`app_id`、`app_secret`。
5. 配置 `bridge/config.yaml`：`transport: feishu_app`，每个 bot 的 `app_id` 映射到一个 agent role。
6. 启动 Bridge（systemd），在群里 @bot 发任务；审批按钮只对 `me` / `leader` 的 user_id 生效。
7. 飞书只做通知/意图；审批事实在 GitHub/GitLab；不写本地审批账本；最终合入/部署仍由人执行（或经 merge-bot 代执行并审计）。

## 安全

- 飞书事件签名校验；chat_id / user_id 白名单。
- agent 不拿交易凭证；产品 repo 与凭证目录隔离。
- 每个角色独立工具白名单与 git author；reviewer 只读。
- Bridge 审计日志：谁触发、哪个 role、哪个 session、哪条消息、花了多少 token。
- 审批/授权只认人类 user_id；平台事实是 review/merge；当前弱规则：agent 可 push/开 PR/评论，approve/merge/tag 由人或 merge-bot（@ 命令）（见 `docs/IDENTITY_AND_EXECUTION.md`）。

## Merge Bot 命令

- 人在群里 @bot：`merge <owner>/<repo>#<pr> [confirm <head_sha_prefix>]`
- Bridge 校验发送者 open_id、PR head SHA、checks、gate；通过后 merge + 审计评论。

## 服务器部署

- `deploy/agent-team-bridge.service`：systemd，`Restart=always`。
- `deploy/runbook.md`：安装、配置、启动、排障、轮转、升级。
- Bridge 与产品 repo/worktree 在同一台服务器；`claude` CLI 与 conda env 就绪。
