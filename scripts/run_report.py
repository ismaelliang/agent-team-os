#!/usr/bin/env python3
"""Orchestrate a daily/weekly/monthly report.

1. collect deterministic facts -> runs/reports/REPORT-<period>-<date>.facts.json
2. run the reporter agent with skills/daily-report/SKILL.md
3. optionally send Feishu @ + report file

Usage:
  python scripts/run_report.py --project qt-snapshot-recorder --period day
  python scripts/run_report.py --project qt-snapshot-recorder --period day --date 2026-12-14 --send-feishu
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TZ = timezone(timedelta(hours=8))


def load_env() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def project_dir(project: str) -> Path:
    path = ROOT / "projects.yaml"
    if path.exists():
        try:
            import yaml

            cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            info = (cfg.get("projects") or {}).get(project) or {}
            local = info.get("local_dir")
            if local:
                return (ROOT / local).resolve()
        except Exception:
            pass
    return (ROOT.parent / project).resolve()


def report_rel(period: str, date_str: str) -> str:
    d = datetime.strptime(date_str, "%Y-%m-%d")
    if period == "day":
        return f"docs/reports/daily/DAILY-{date_str}.md"
    if period == "week":
        year, week, _ = d.isocalendar()
        return f"docs/reports/weekly/WEEKLY-{year}-W{week:02d}.md"
    return f"docs/reports/monthly/MONTHLY-{date_str[:7]}.md"


SHA40_RE = re.compile(r"(?<![0-9a-fA-F/])[0-9a-fA-F]{40}(?![0-9a-fA-F])")


def shorten_commit_shas(path: Path) -> bool:
    """Truncate 40-char commit SHAs to 7 chars (leave URLs/file hashes intact)."""
    text = path.read_text(encoding="utf-8")
    new = SHA40_RE.sub(lambda m: m.group(0)[:7], text)
    if new == text:
        return False
    path.write_text(new, encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="qt-snapshot-recorder")
    parser.add_argument("--period", choices=["day", "week", "month"], default="day")
    parser.add_argument("--date", default=None, help="YYYY-MM-DD (Asia/Shanghai)")
    parser.add_argument("--send-feishu", action="store_true")
    parser.add_argument("--timeout", type=int, default=540)
    args = parser.parse_args()

    date_str = args.date or datetime.now(TZ).strftime("%Y-%m-%d")
    product_dir = project_dir(args.project)
    rel_product = os.path.relpath(product_dir, ROOT)
    facts_rel = f"runs/reports/REPORT-{args.period}-{date_str}.facts.json"
    facts_path = ROOT / facts_rel
    report_relative = report_rel(args.period, date_str)
    report_path = product_dir / report_relative
    report_path.parent.mkdir(parents=True, exist_ok=True)

    collect = [
        sys.executable,
        str(ROOT / "scripts" / "collect_report_facts.py"),
        "--project",
        args.project,
        "--period",
        args.period,
        "--date",
        date_str,
        "--out",
        str(facts_path),
    ]
    subprocess.run(collect, cwd=str(ROOT), check=True)

    instruction = f"""使用 skills/daily-report/SKILL.md 和 references/report-template.md，根据事实文件 {facts_rel} 生成 {args.period} 报告（日期 {date_str}）。

先读（项目文档位于产品 repo {rel_product}/docs/）：
- {facts_rel}
- {rel_product}/docs/INDEX.md（项目代号总索引）
- {rel_product}/docs/SPEC.md
- {rel_product}/docs/process/T-002/G0-requirements.md
- {rel_product}/docs/plans/PLAN-001.md
- {rel_product}/docs/tasks/T-001-au-recorder.md
- {rel_product}/docs/tasks/T-002-workflow-demo.md
- {rel_product}/docs/KNOWLEDGE.md
- {rel_product}/docs/RISKS.md
- CHARTER.md、BOARD.md（团队层）

规则：
- GitHub PR/merge/review/checks/release、本地 git、门禁/任务卡是权威事实；飞书群和 runs 只作上下文；聊天/agent 自述不算审批。
- 任务卡状态如与平台事实冲突，以平台事实为准并明确标出（例如 Status=ready 但 PR/GATE 已合并）。
- 每条结论带证据（PR 号 / merge SHA / 文件路径 / 链接）。
- commit hash 用 7 位短 SHA（如 96d5e63），不要用 40 位全长。
- 明确区分 ✅事实 / 💬上下文 / ❓待确认。
- 不要修改 BOARD.md / KNOWLEDGE.md / 任务卡；不要写 merge 命令。
- 中文输出；报告写到产品 repo 的 {report_path}（即 {report_relative}）。

完成后输出不超过 10 行摘要（报告路径、3 条结论、遗留风险）。"""

    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "run_agent.py"),
        "--role",
        "reporter",
        "--task",
        f"R-{args.period}-{date_str}",
        "--live",
        "--no-post",
        "--timeout",
        str(args.timeout),
        "--instruction",
        instruction,
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0:
        sys.exit(f"reporter agent failed (exit {proc.returncode})")
    if not report_path.exists():
        sys.exit(f"report not written: {report_path}")
    print(f"report: {report_path}")

    links_map = product_dir / "docs" / "id_links.yaml"
    if links_map.exists():
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "linkify_ids.py"),
                "--map",
                str(links_map),
                "--in-place",
                str(report_path),
            ],
            cwd=str(ROOT),
            check=False,
        )
        print(f"linkified: {report_path}")

    if shorten_commit_shas(report_path):
        print(f"shortened commit SHAs: {report_path}")

    if args.send_feishu:
        load_env()
        me = os.getenv("FEISHU_ME_OPEN_ID")
        text = f'<at user_id="{me}">Nat</at> {args.period} 报告已生成：{report_relative}（{date_str}）；请 review。'
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "feishu_notify.py"), "--text", text],
            cwd=str(ROOT),
            check=False,
        )
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "feishu_file.py"), "--path", str(report_path)],
            cwd=str(ROOT),
            check=False,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
