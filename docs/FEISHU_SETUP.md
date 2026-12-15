# 飞书接入指南

当前环境没有 lark skill / MCP 凭证；`lark-mcp 0.5.1` 已安装。飞书的开放接口需要**一个自建应用**（app_id/app_secret）或**一个群自定义机器人 webhook**，浏览器里的个人登录态不会自动变成 API token。

有两条路，建议先走 A 验证消息链路，再走 B 打通双向。

---

## A. 群自定义机器人 webhook（最快，单向通知）

适合：把 PLAN / PROGRESS / DELIVERY 卡片发到群里，leader 在群里看到并回复。

1. 打开目标飞书群 → 右上角 `...` → **设置** → **群机器人** → **添加机器人**。
2. 选择 **自定义机器人**，起名例如 `agent-team`。
3. 安全设置建议勾选 **签名校验**（如果启用，把 secret 也发我）或至少 **IP 白名单**（服务器出口 IP）。
4. 复制 **Webhook 地址**（形如 `https://open.feishu.cn/open-apis/bot/v2/hook/xxxx`）。
5. 把 webhook 地址发给我，或写入 `agent-team/.env`：

```bash
FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/xxxx
```

6. 我执行：

```bash
python scripts/feishu_notify.py --plan
```

这会把 `docs/plans/PLAN-001.md` 作为一张卡片发到群里。

**限制**：webhook 只能发，不能收。leader 的“批准/拒绝”由 `me` 用 `teamctl approve` 记录，或后续走 B 的卡片按钮自动记录。

---

## B. 自建应用 + OAuth（完整双向，推荐最终形态）

适合：机器人收消息、卡片按钮审批、以你本人身份读群/发消息、Bridge 自动路由。

### B1. 创建应用

1. 打开 [飞书开放平台](https://open.feishu.cn/app) → **创建企业自建应用**。
2. 名称例如 `agent-team-bridge`；创建后进入应用。
3. **添加应用能力** → 开启 **机器人**。
4. **权限管理**，至少添加：
   - `im:message`（获取与发送单聊、群组消息）
   - `im:message:send_as_bot`（以应用身份发消息）
   - `im:chat:readonly`（读取群信息）
   - `im:message:readonly`（读取消息，用于收消息/审批）
   - `contact:user.base:readonly`（可选，解析用户身份）
5. **安全设置** → **重定向 URL** 添加：
   `http://localhost:3000/callback`
   （`lark-mcp login` 默认监听 3000 端口。）
6. **版本管理与发布** → 创建版本 → 申请发布。企业可能需要管理员审核。
7. **凭证与基础信息** → 复制 **App ID** 与 **App Secret**。

### B2. 把机器人加入群

1. 在目标群 → 设置 → 群机器人 → 添加机器人 → 搜索你的应用。
2. 如果搜不到，确认应用已发布、机器人能力已开启、当前用户有可见权限。
3. 记录群 `chat_id`：可以用 `lark-mcp` 的 `im.v1.chat.list` 工具，或从群链接/API 获取；拿到后发我。

### B3. 登录（复用你已登录的飞书浏览器）

```bash
# 本机依赖：libsecret 用于持久化 token（可选）
# 没有 sudo 时，--oauth 的内存存储也能在进程存活期间工作
npx -y @larksuiteoapi/lark-mcp login \
  -a cli_xxx -s xxxxx \
  --scope "im:message im:message:send_as_bot im:chat:readonly im:message:readonly"
```

它会启动 `http://localhost:3000` 的 OAuth 流程，打开浏览器；你确认授权后，终端会显示登录成功。验证：

```bash
lark-mcp whoami
```

如果提示 `libsecret-1.so.0` 缺失，可以安装：

```bash
sudo apt-get install -y libsecret-1-0
```

（当前 sudo 需要密码；你可以用 `! sudo apt-get install -y libsecret-1-0` 在会话里执行。）

### B4. 接入 Claude Code MCP

把凭证写入 `agent-team/.env`：

```bash
LARK_APP_ID=cli_xxx
LARK_APP_SECRET=xxxxx
FEISHU_CHAT_ID=oc_xxx
```

然后使用 `scripts/lark_mcp.sh` 作为 MCP 命令（它从 `.env` 读取凭证）：

```bash
cp .mcp.json.example .mcp.json
# 重启 Claude Code 或 /mcp 重新连接
```

MCP 工具可用后，Claude 可以直接：
- `im.v1.message.create` 发消息
- `im.v1.message.list` 读消息
- `im.v1.chat.list` 列群
- 文档/日历等按权限启用

### B5. Bridge 接入（当前已实现最小闭环）

```bash
# 默认：lark-oapi 长连接接收事件（需先配置事件订阅，见下）
python scripts/feishu_bridge.py

# 回退：轮询 REST（无需事件订阅）
python scripts/feishu_bridge.py --transport poll --interval 3

# 本地模拟一条 @bot 消息（不发送到飞书）
python scripts/feishu_bridge.py --simulate "汇报项目现状，总体进度" --dry-run
```

长连接前置配置（飞书开放平台）：
1. 事件与回调 → 事件配置 → 订阅方式选择 **使用长连接接收事件**；
2. 添加事件 `im.message.receive_v1`；
3. 创建应用版本并发布；安装依赖 `pip install -r bridge/requirements.txt`。
4. 启动后 `runs/bridge/bridge.log` 应出现 `"transport": "ws"` 和 lark `connected to wss://...`；事件到达时先入队，worker 串行处理（handler 不阻塞事件 ack）。

- 接收：默认 lark-oapi WebSocket 长连接（事件推送）；`--transport poll` 保留 REST 轮询 fallback；ws 用 `runs/bridge/ws_seen.json` 去重，poll 用 `runs/bridge/state.json` 游标；
- 过滤：只响应 `FEISHU_ME_OPEN_ID` / `FEISHU_ALLOWED_USERS` 白名单用户，且消息必须 @bot；忽略 bot/app 消息；
- 路由：自然语言现状/进度问题 → `reporter`（`scripts/query_project_status.py`：collector status facts + `run_agent.py --role reporter`）；help → 内置帮助；merge/审批 → 只回复策略说明；
- 回复：先发 ack，再发纯文本简报（@提问人）；
- 状态/日志：`runs/bridge/state.json`、`runs/bridge/bridge.log`；
- 审批/merge/tag 仍由人在 GitHub 网页完成，不写本地审批账本、不做群内 merge 命令。

---

## 我拿到什么就能做什么

| 你给我 | 我立刻能做 |
|---|---|
| 群 webhook URL | 发 PLAN-001 卡片到群；验证消息链路 |
| app_id + app_secret | `lark-mcp login`、列群、发/收消息、MCP 工具 |
| app 凭证 + chat_id | Bridge 双向路由 + 卡片审批 + 自动汇报 |
| 服务器 SSH | 把 Bridge 用 systemd 常驻，7×24 在线 |

## 安全

- `.env` 已在 `.gitignore`；不要把 app_secret / webhook 发到群聊或提交。
- webhook 建议启用签名校验或 IP 白名单。
- 审批只认 `me` / `leader` 的 user_id；agent 不能代点。
- 机器人只加入工作群；不要给交易/生产凭证。
