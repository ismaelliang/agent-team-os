# Bridge Runbook

## 安装

```bash
sudo useradd -r -m -d /opt/agent-team agent
sudo mkdir -p /opt/agent-team /etc/agent-team /var/log/agent-team
sudo chown -R agent:agent /opt/agent-team /var/log/agent-team
# 复制 team repo 到 /opt/agent-team
sudo -u agent python3 -m venv /opt/agent-team/.venv
sudo -u agent /opt/agent-team/.venv/bin/pip install -r /opt/agent-team/bridge/requirements.txt
sudo cp deploy/agent-team-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now agent-team-bridge
```

## 配置

`/etc/agent-team/bridge.env`（权限 600，属主 agent）：

```bash
LARK_APP_ID=cli_xxx
LARK_APP_SECRET=xxx
FEISHU_CHAT_ID=oc_xxx
FEISHU_ME_OPEN_ID=ou_me
# 可选：额外允许的用户（逗号分隔）
# FEISHU_ALLOWED_USERS=ou_leader
# 可选：项目与超时
# FEISHU_BRIDGE_PROJECT=qt-snapshot-recorder
# FEISHU_BRIDGE_TIMEOUT=540
```

> 本地/当前机器直接放在 `agent-team/.env`（已 gitignore）；脚本会读取。
>
> 长连接模式还需在飞书开放平台：事件与回调 → 事件配置 → 订阅方式选“使用长连接接收事件”，添加 `im.message.receive_v1`，发布应用版本。若暂不配置可加 `--transport poll` 使用轮询回退。

## 健康检查

```bash
systemctl status agent-team-bridge
journalctl -u agent-team-bridge -f
tail -f runs/bridge/bridge.log
```

## 常见故障

- 飞书收不到消息：检查事件订阅、长连接、应用是否在群里、权限是否审批。
- 卡片不更新：检查 stream-json 解析与消息更新频率限制（飞书卡片更新有 QPS 限制）。
- CLI 启动失败：检查 `claude` 在 PATH、conda env、工作目录、权限模式。
- 审批按钮无效：检查 user_id 白名单与卡片 action 回调。
- Bridge 重启后会话丢失：检查 SQLite 会话库与幂等消息去重。

## 升级

1. 停服务；备份 `/opt/agent-team/bus/` 与 `/etc/agent-team/`。
2. 更新 team repo；迁移数据库。
3. 启动；跑一次 local transport 自检；再切回飞书。
