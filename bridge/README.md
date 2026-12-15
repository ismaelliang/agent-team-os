# Agent Team Bridge

Bridge 是常驻进程：接收飞书群消息，路由到 agent role，按任务拉起 `claude -p`，把结果回传飞书。

## 当前已实现（v0 最小闭环）

脚本：`scripts/feishu_bridge.py` + `scripts/query_project_status.py`。

```
飞书群 @agent-team-bridge
        │  lark-oapi WebSocket 长连接 im.message.receive_v1（默认，事件推送）
        │  或 REST 轮询 GET /im/v1/messages（--transport poll，fallback）
        ▼
feishu_bridge.py
  ├─ 过滤：仅白名单用户 + 必须 @bot；忽略 bot/app 消息
  ├─ 去重：ws 用 runs/bridge/ws_seen.json；poll 用 runs/bridge/state.json 游标
  ├─ 队列：事件 handler 快速入队；worker 串行处理（不阻塞飞书事件 ack）
  ├─ 路由：自然语言/快捷命令 → role
  │    ├─ 现状 / 进度 / 报告类问题 → reporter
  │    ├─ help / 帮助 / /help   → 内置帮助
  │    └─ merge / 合并 / approve → 审批策略说明（不代 merge）
  └─ reporter 链路
       ├─ collect_report_facts.py --period status --no-context（GitHub PR/merge/release/commits + local git + docs tasks/reports）
       ├─ run_agent.py --role reporter（读取 facts + 产品 docs/INDEX|PLAN|tasks|RISKS|KNOWLEDGE）
       └─ 纯文本回复群里（@提问人）
```

- 默认 transport：`ws`（lark-oapi 长连接）；需要飞书开放平台开启长连接事件订阅（见下）。
- fallback transport：`--transport poll`，不需要事件订阅，保留即可用。
- 状态：ws 用 `runs/bridge/ws_seen.json` 去重；poll 用 `runs/bridge/state.json` 游标并跳过历史消息。
- 日志：`runs/bridge/bridge.log`（JSON lines）。
- 依赖：`pip install -r bridge/requirements.txt`（含 `lark-oapi`、`requests`）。

### 用法

```bash
# 默认：lark-oapi 长连接接收事件（需先在飞书开放平台配置事件订阅）
python scripts/feishu_bridge.py

# fallback：轮询 REST
python scripts/feishu_bridge.py --transport poll --interval 3

# 只轮询一次 / 重新设 baseline（poll）
python scripts/feishu_bridge.py --once
python scripts/feishu_bridge.py --baseline-only

# 模拟一条 @bot 消息（dry-run 不发送到飞书）
python scripts/feishu_bridge.py --simulate "汇报项目现状，总体进度" --dry-run
```

飞书开放平台需要配置：
1. 应用开启机器人能力，权限含 `im:message`、`im:message:send_as_bot`、`im:chat:readonly`、`im:message:readonly`、`im:message.group_msg`。
2. **事件与回调 → 事件配置 → 订阅方式选择“使用长连接接收事件”**；
3. 添加事件 **`im.message.receive_v1`**；
4. 创建版本并发布。

在飞书群里直接自然语言即可：

```text
@agent-team-bridge 汇报项目现状，总体进度
@agent-team-bridge 现在项目做到哪了？有哪些阻塞？
@agent-team-bridge /help
```

不需要记忆代码指令；`/status`、`/help` 只是快捷方式。merge/审批类消息只回复策略说明，不代点、不写 merge 命令。

### 事实与边界

- 权威事实：GitHub PR/merge/review/checks/release、git commit、产品 `docs/` 状态、GATE/REVIEW 文件。
- 飞书群聊、agent 自述不算审批事实；最终审批/merge/tag 仍由人在 GitHub 网页完成。
- 机器人只响应白名单用户（`FEISHU_ME_OPEN_ID` / `FEISHU_ALLOWED_USERS`）且在群内 @bot 的消息。
- 当前是单进程串行处理（一次状态查询约 30–60s，先发 ack 再发结果）；长连接 handler 只入队后立即返回。
- 多轮续聊（`--resume` / `--session-id` + session store）和流式卡片是后续独立改造，长连接本身不提供。

### 后续可扩展

- 多意图路由到 planner / developer / reviewer / gatekeeper（例如 `/task`、方案修改请求）。
- 多轮 session 续聊、流式卡片、task lock / 队列。

## 为什么不是“每个 bot 一个常开 CLI”

- Bot 只是飞书身份；常开 CLI 会带来状态漂移、并发冲突、升级困难。
- Bridge 常驻；CLI 按任务/会话拉起；需要续聊用 `--session-id` / `--resume`。
- 一个 worktree 同时只跑一个任务；队列与锁在 Bridge 里。

## 安全

- chat_id / user_id 白名单；忽略 bot/app 消息。
- agent 不拿交易凭证；产品 repo 与凭证目录隔离。
- 每个角色独立工具白名单与 git author；reviewer 只读。
- Bridge 审计日志：谁触发、哪个 role、哪条消息、是否 fallback、耗时。
- 审批/授权只认人类 user_id；平台事实是 review/merge；当前弱规则：被授权的 agent（默认 developer）可 push/开 PR/评论，approve/merge/tag 由人在 GitHub 网页完成（见 `docs/IDENTITY_AND_EXECUTION.md`）。

## 真实飞书接入步骤（feishu_app）

1. 飞书开放平台自建应用，启用机器人能力。
2. 权限至少：`im:message`、`im:message:send_as_bot`、`im:chat:readonly`、`im:message:readonly`、`im:message.group_msg`（读取群消息）。
3. **长连接事件订阅**：事件与回调 → 事件配置 → 订阅方式选择“使用长连接接收事件”，添加 `im.message.receive_v1`，创建版本并发布。
4. 把应用加入目标群；记录 `chat_id`、`app_id`、`app_secret`、`FEISHU_ME_OPEN_ID`。
5. 写入 `agent-team/.env`（gitignored，600）：`LARK_APP_ID`、`LARK_APP_SECRET`、`FEISHU_CHAT_ID`、`FEISHU_ME_OPEN_ID`。
6. 安装依赖 `pip install -r bridge/requirements.txt`，启动 `scripts/feishu_bridge.py`（默认 ws），在群里 @agent-team-bridge 发自然语言问题。
7. 飞书只做通知/提问入口；审批事实在 GitHub/GitLab；不写本地审批账本；最终合入/部署仍由人执行（review/merge 在 GitHub 网页完成）。

## PR 通知

- 产品 repo 的 `pr-notify` workflow 在 PR opened/synchronize/checks 完成时发 @ + PR 链接。
- 审批人在 GitHub 网页 review/merge；不在群里发 merge 命令。

## 服务器部署

- `bridge/deploy/agent-team-bridge.service`：systemd 模板（`Restart=always`），ExecStart 指向 `scripts/feishu_bridge.py`（ws 长连接）。
- `bridge/deploy/runbook.md`：安装、配置、启动、排障。
- Bridge 与产品 repo/worktree 在同一台机器；`claude` CLI 与 conda env 就绪。
