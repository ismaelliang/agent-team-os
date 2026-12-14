# Report timers

在当前机器（WSL/服务器）上安装每日日报：

```bash
sudo cp deploy/systemd/agent-team-daily-report.service /etc/systemd/system/
sudo cp deploy/systemd/agent-team-daily-report.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now agent-team-daily-report.timer
systemctl list-timers | grep agent-team
```

注意：service 里的 `User=lyc`、`WorkingDirectory`、`ExecStart` 路径按实际服务器调整；
`.env` 与 `.git-credentials` 需对运行用户可读（mode 600）。

## 手动 / 周报 / 月报

```bash
cd /home/lyc/ai-usage/agent-team

# 手动日报
/home/lyc/miniconda3/envs/qt2026/bin/python scripts/run_report.py \
  --project qt-snapshot-recorder --period day --send-feishu

# 周报（例如周五 17:30）
/home/lyc/miniconda3/envs/qt2026/bin/python scripts/run_report.py \
  --project qt-snapshot-recorder --period week --send-feishu

# 月报（每月 1 日跑，用 --date 昨天生成上个月）
/home/lyc/miniconda3/envs/qt2026/bin/python scripts/run_report.py \
  --project qt-snapshot-recorder --period month \
  --date "$(date -d yesterday +%F)" --send-feishu
```

周报/月报可再复制一份 timer，把 `--period` 改成 `week` / `month`，并设置
`OnCalendar=Fri 17:30` / `OnCalendar=*-*-01 09:00`。
