# Team Projects / 项目目录

> team repo 定义 **agent 角色 + 团队门禁 G0–G3 定义**；项目代号（T/S/D/ADR/R/K）和项目总计划在各自业务项目 repo 的 `docs/INDEX.md`。
> 权威事实仍是代码 + 测试 + 平台 PR/merge。

| Project | Repo | 项目总计划 / 代号索引 |
|---|---|---|
| qt-snapshot-recorder | https://github.com/ismaelliang/qt-snapshot-recorder | https://github.com/ismaelliang/qt-snapshot-recorder/blob/develop/docs/INDEX.md |

## 团队级代号

- **G0–G3** 团队门禁定义：`GATES.md`（可点 `#g0` / `#g1` / `#g2` / `#g3`）
- **Agent 角色**：`agents/<role>/`
- **协议 / 权限 / 汇报**：`CHARTER.md`、`PROTOCOL.md`、`TEAM.md`
- **Skill**：`skills/`（日报/周报/月报等）

## 查代号

```bash
cd /home/lyc/ai-usage/agent-team
python scripts/lookup_id.py T-001
python scripts/lookup_id.py T-002/D2
python scripts/lookup_id.py G1
```

`lookup_id.py` 会同时搜索 team repo 和产品 repo 文档；项目代号命中产品 repo `docs/INDEX.md`。
