#!/usr/bin/env python3
"""Answer a project status / overall progress question via the reporter agent.

Flow:
  1. collect deterministic status facts (GitHub PR/merge/release/commits + local git + docs tasks/reports)
  2. route to the reporter role (run_agent.py --role reporter) with a short status brief
  3. return plain text suitable for a Feishu group reply

Authority: GitHub PR/merge/release + git commits + project docs status.
Feishu chat / agent runs are not approval facts.

Usage:
  python scripts/query_project_status.py --question "汇报项目现状，总体进度"
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TZ = timezone(timedelta(hours=8))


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


def collect_status_facts(project: str, facts_path: Path) -> dict:
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "collect_report_facts.py"),
        "--project",
        project,
        "--period",
        "status",
        "--no-context",
        "--out",
        str(facts_path),
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"collector failed: {(proc.stderr or proc.stdout)[-1500:]}")
    return json.loads(facts_path.read_text(encoding="utf-8"))


def build_instruction(question: str, facts_rel: str, product_dir: Path, date_str: str) -> str:
    rel_product = os.path.relpath(product_dir, ROOT)
    return f"""用户在飞书群 @ 你，问：“{question}”

请作为 reporter 给出一条可直接发到飞书群的“项目现状 / 总体进度”纯文本简报。只输出回复正文，不要输出代码围栏，不要写文件，不要修改任何文件，不要 commit/push。

先读（只读）：
- {facts_rel}（确定性 facts：GitHub PR/merge/checks/release/commits + local git + 任务卡/报告索引）
- {rel_product}/docs/INDEX.md
- {rel_product}/docs/plans/PLAN-001.md
- {rel_product}/docs/plans/PLAN-001-summary.md
- {rel_product}/docs/tasks/T-001-au-recorder.md
- {rel_product}/docs/tasks/T-002-workflow-demo.md
- {rel_product}/docs/RISKS.md
- {rel_product}/docs/KNOWLEDGE.md

硬规则：
- 权威事实：GitHub PR/merge/review/checks/release、git commit、docs 状态、GATE/REVIEW 文件；飞书群聊、agent 自述、旧报告不算审批事实。
- 任务卡状态与平台事实冲突时，以平台事实为准并明确标出（例如 T-002 任务卡 Status=ready 但 PR #1/#2 已合并、v0.1.0 已发布）。
- 每条结论尽量带证据（PR 号 / 7 位短 SHA / 文件路径 / 链接）。
- 明确区分 ✅事实 与 ❓待确认 / ⚠️风险；不确定就写待确认，不要编造。
- commit hash 用 7 位短 SHA，不要用 40 位全长。
- 代号保留原样（T-001、T-002、G0–G3、T-001/D1–D3）；这是飞书纯文本，不需要 Markdown 链接。
- 如果问题与项目现状无关，礼貌说明你目前支持汇报项目现状/总体进度，并给出示例问法。

输出格式（纯文本，中文，控制在 900 字以内）：
【项目现状 · 截至 {date_str} CST】
1. 总体进度：...
2. 已完成（事实）：...
3. 待批准 / 阻塞：...
4. 下一步：...
5. 风险 / 待确认：...
"""


def extract_reply_from_run(run_path: Path) -> str:
    try:
        rec = json.loads(run_path.read_text(encoding="utf-8"))
    except Exception:
        return ""
    result = rec.get("result")
    if isinstance(result, dict):
        return str(result.get("result") or "").strip()
    return ""


def fallback_summary(facts: dict, error: str = "") -> str:
    """Deterministic fallback if the reporter agent fails."""
    now = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    gh = facts.get("github") or {}
    tasks = facts.get("tasks") or []
    merged = gh.get("merged_prs") or []
    open_prs = gh.get("open_prs") or []
    releases = gh.get("releases") or []
    lines = [f"【项目现状 · 截至 {now} CST】（facts 自动摘要）"]
    lines.append(f"- 已合并 PR：{len(merged)}；打开中 PR：{len(open_prs)}；release：{len(releases)}")
    for t in tasks:
        lines.append(f"- {t.get('title')}：Status={t.get('status')}（{t.get('path')}）")
    if open_prs:
        lines.append("- 打开中的 PR：")
        for pr in open_prs:
            lines.append(f"  #{pr.get('number')} {pr.get('title')}（head {str(pr.get('head_sha') or '')[:7]}）")
    if releases:
        r = releases[-1]
        lines.append(f"- 最新 release：{r.get('tag_name')} — {r.get('name')}")
    lines.append("- 说明：reporter agent 本次未返回有效结果，以上仅基于确定性 facts。")
    if error:
        lines.append(f"- 错误摘要：{error[:200]}")
    return "\n".join(lines)


def query_status(
    question: str,
    project: str = "qt-snapshot-recorder",
    timeout: int = 540,
    keep_facts: bool = True,
) -> dict:
    started = time.time()
    q = " ".join((question or "").split())[:500]
    stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
    product_dir = project_dir(project)
    facts_dir = ROOT / "runs" / "status"
    facts_dir.mkdir(parents=True, exist_ok=True)
    facts_path = facts_dir / f"STATUS-{stamp}.facts.json"
    facts_rel = str(facts_path.relative_to(ROOT))

    try:
        facts = collect_status_facts(project, facts_path)
    except Exception as exc:  # noqa: BLE001
        # fail closed: do not fabricate status if platform facts are unavailable
        return {
            "text": f"【项目现状】无法读取权威事实（GitHub/git），已停止生成报告：{str(exc)[:300]}",
            "role": "reporter",
            "intent": "status",
            "fallback": True,
            "error": str(exc),
            "elapsed_s": round(time.time() - started, 2),
        }

    date_str = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    instruction = build_instruction(q, facts_rel, product_dir, date_str)
    task_id = f"IM-STATUS-{stamp}"
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "run_agent.py"),
        "--role",
        "reporter",
        "--task",
        task_id,
        "--live",
        "--no-post",
        "--timeout",
        str(timeout),
        "--instruction",
        instruction,
    ]
    error = ""
    reply = ""
    run_path: Path | None = None
    try:
        proc = subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True, timeout=timeout + 30)
        if proc.returncode != 0:
            error = f"run_agent exit {proc.returncode}: {(proc.stderr or proc.stdout)[-400:]}"
        matches = sorted((ROOT / "runs").glob(f"*-reporter-{task_id}.json"))
        if matches:
            run_path = matches[-1]
            reply = extract_reply_from_run(run_path)
    except subprocess.TimeoutExpired:
        error = f"reporter timeout after {timeout}s"
    except Exception as exc:  # noqa: BLE001
        error = f"reporter error: {exc}"

    if not reply:
        reply = fallback_summary(facts, error)
        fallback = True
    else:
        fallback = False

    if not keep_facts:
        try:
            facts_path.unlink()
        except OSError:
            pass

    return {
        "text": reply.strip(),
        "role": "reporter",
        "intent": "status",
        "fallback": fallback,
        "error": error,
        "facts": str(facts_path),
        "run": str(run_path) if run_path else None,
        "elapsed_s": round(time.time() - started, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", default="汇报项目现状，总体进度")
    parser.add_argument("--project", default="qt-snapshot-recorder")
    parser.add_argument("--timeout", type=int, default=540)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = query_status(args.question, args.project, args.timeout)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["text"])
        print(
            f"\n[role={result['role']} fallback={result['fallback']} elapsed={result['elapsed_s']}s]",
            file=sys.stderr,
        )
    return 0 if not result.get("fallback") else 2


if __name__ == "__main__":
    raise SystemExit(main())
