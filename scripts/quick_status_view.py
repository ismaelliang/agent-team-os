#!/usr/bin/env python3
"""Quick vertical-slice experiment: project status -> Markmap .md/.html + 10-line text.

Minimal runnable flow (no big framework):
  docs/tasks + docs/plans + docs/INDEX + docs/RISKS + docs/reviews + docs/reports
  + GitHub status facts (existing collect_report_facts.py)
    -> Markmap-friendly Markdown
    -> offline HTML (markmap-cli via npx, if available)
    -> 10-line plain text

Outputs runtime-only under runs/views/ (gitignored); never writes tracked docs.

Usage:
  python scripts/quick_status_view.py --project qt-snapshot-recorder
  python scripts/quick_status_view.py --project qt-snapshot-recorder --no-html
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TZ = timezone(timedelta(hours=8))
ICONS = {
    "planning": "⏳",
    "ready": "🧭",
    "doing": "🔨",
    "review": "👀",
    "gate": "🚦",
    "done": "✅",
    "blocked": "⛔",
    "unknown": "❓",
}



def humanize_ids(text: str) -> str:
    """Display IDs as full words: Task-001, Slice-1, Decision-1, Gate-0, ...
    URLs are preserved verbatim (never rewrite GitHub links / file paths)."""
    if not text:
        return text
    def _one(seg: str) -> str:
        seg = re.sub(r"\bGATE-T-(\d+)\b", r"Gate-Task-\1", seg)
        seg = re.sub(r"\bREVIEW-T-(\d+)\b", r"Review-Task-\1", seg)
        seg = re.sub(r"\bT-(\d+)\b", r"Task-\1", seg)
        seg = re.sub(r"\bPLAN-(\d+)\b", r"Plan-\1", seg)
        seg = re.sub(r"\bR-(\d+)\b", r"Risk-\1", seg)
        seg = re.sub(r"\bK-(\d+)\b", r"Knowledge-\1", seg)
        seg = re.sub(r"\bG([0-3])\b", r"Gate-\1", seg)
        seg = re.sub(r"\bQ(\d+)\b", r"Question-\1", seg)
        seg = re.sub(r"\bM(\d+)\b", r"Milestone-\1", seg)
        seg = re.sub(r"(?<![A-Za-z0-9])S(\d+[a-z]?)(?![A-Za-z0-9])", r"Slice-\1", seg)
        seg = re.sub(r"(?<![A-Za-z0-9])D(\d+)(?![A-Za-z0-9])", r"Decision-\1", seg)
        seg = re.sub(r"(?<![A-Za-z0-9])A(\d+)(?![A-Za-z0-9])", r"Acceptance-\1", seg)
        return seg
    parts = re.split(r"(https?://[^\s\)\]\"<>]+)", text)
    return "".join(parts[i] if i % 2 else _one(parts[i]) for i in range(len(parts)))

def resolve_product_dir(local_dir: str) -> Path:
    """Resolve product repo path from config; tolerate running inside a git worktree."""
    candidates = [ROOT / local_dir]
    if local_dir == ".":
        candidates.append(ROOT)
    # main repo root is the parent of .git; for worktree ROOT.parents[1] is repo root
    for parent in [ROOT, *ROOT.parents]:
        if parent.name == "agent-team":
            candidates.append(parent / local_dir)
    for cand in candidates:
        resolved = cand.resolve()
        if resolved.exists() and (resolved / "docs").exists():
            return resolved
    return (ROOT / local_dir).resolve()


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def section(text: str, heading: str) -> str:
    m = re.search(rf"^##\s+{re.escape(heading)}\s*$", text, re.M)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = re.search(r"^##\s+", rest, re.M)
    return rest[: nxt.start()] if nxt else rest


def first_line(text: str, limit: int = 110) -> str:
    for line in text.splitlines():
        line = re.sub(r"^[\s>\-]+", "", line).strip()
        line = re.sub(r"`([^`]+)`", r"\1", line)
        line = re.sub(r"\*\*([^*]+)\*\*", r"\1", line)
        line = re.sub(r"\s+", " ", line)
        if line:
            return line[:limit]
    return ""


def parse_task(tasks_dir: Path) -> list[dict]:
    out = []
    for p in sorted(tasks_dir.glob("T-*.md")):
        text = read_text(p)
        m = re.search(r"^#\s+(.+)$", text, re.M)
        title = m.group(1).strip() if m else p.stem
        m = re.search(r"^Status:\s*(.+)$", text, re.M | re.I)
        status = m.group(1).strip() if m else "unknown"
        goal = first_line(section(text, "Goal"), 160)
        tid = p.stem.split("-au-")[0].split("-workflow-")[0]
        if title.startswith(tid + " "):
            title = title[len(tid) + 1:]
        out.append({"id": tid, "file": p.name, "title": title, "status": status, "goal": goal})
    return out


def parse_plan(plan_path: Path) -> dict:
    text = read_text(plan_path)
    slices = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip().strip("*") for c in line.strip().strip("|").split("|")]
        if not cells or not re.match(r"^S\d+[a-z]?\b", cells[0]):
            continue
        first = cells[0]
        mm = re.match(r"^(S\d+[a-z]?)\s*(.*)$", first)
        if mm:
            deps = ""
            for c in cells[1:]:
                if "S" in c and re.search(r"S\d", c) and len(c) < 30:
                    deps = c
                    break
            slices.append({"id": mm.group(1), "title": mm.group(2)[:48] or mm.group(1), "deps": deps})
    decisions = []
    sec = section(text, "5. 需要 leader 决定什么（3 条）") or section(text, "5. 需要 leader 决定什么")
    if not sec:
        m = re.search(r"^##\s+5\..*$", text, re.M)
        if m:
            rest = text[m.end():]
            nxt = re.search(r"^##\s+", rest, re.M)
            sec = rest[: nxt.start()] if nxt else rest
    for line in sec.splitlines():
        m = re.match(r"^\s*\d+\.\s+\*\*(D\d+[^*]+)\*\*", line)
        if m:
            decisions.append(m.group(1).strip())
    return {"slices": slices, "decisions": decisions}


def parse_index(index_path: Path) -> str:
    text = read_text(index_path)
    sec = section(text, "项目目标")
    if not sec:
        return ""
    for line in sec.splitlines():
        if line.strip().startswith("-"):
            return first_line(line, 160)
    return ""


def parse_risks(risks_path: Path, limit: int = 4) -> list[str]:
    out = []
    for line in read_text(risks_path).splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and re.match(r"^R-\d+$", cells[0]):
            out.append(f"{cells[0]} {cells[1]}")
        if len(out) >= limit:
            break
    return out


def parse_verdicts(docs: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for sub, pat in [("reports/GATE-*.md", "GATE"), ("reviews/REVIEW-*.md", "REVIEW")]:
        for p in sorted(docs.glob(sub)):
            m = re.search(r"(T-\d+)", p.name)
            if not m:
                continue
            text = read_text(p)
            vm = re.search(r"结论[*`\s]*[：:]\s*[*`]*([A-Za-z\-]+)", text)
            if not vm:
                vm = re.search(r"^##\s*(?:\d+\.\s*)?结论\s*\n+[`*]*([A-Za-z\-]+)", text, re.M)
            verdict = vm.group(1).strip() if vm else "?"
            out.setdefault(m.group(1), []).append(f"{p.stem} {verdict}")
    return out


def short_sha(value: str | None) -> str:
    return (value or "")[:7]


def collect_facts(project_name: str, cfg: dict, project_dir: Path, out_dir: Path, stamp: str) -> dict:
    """Run existing collector with a temp config containing an absolute product path."""
    cfg2 = json.loads(json.dumps(cfg))
    proj = cfg2["projects"][project_name]
    proj["local_dir"] = str(project_dir)
    cfg_path = out_dir / f".projects-{stamp}.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg2, sort_keys=False), encoding="utf-8")
    facts_path = out_dir / f"{project_name}-{stamp}.facts.json"
    collector = ROOT / "scripts" / "collect_report_facts.py"
    proc = subprocess.run(
        [
            sys.executable,
            str(collector),
            "--project",
            project_name,
            "--period",
            "status",
            "--no-context",
            "--no-feishu",
            "--projects-file",
            str(cfg_path),
            "--out",
            str(facts_path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    try:
        cfg_path.unlink()
    except OSError:
        pass
    if proc.returncode != 0:
        raise RuntimeError(f"collector failed ({proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}")
    return json.loads(facts_path.read_text(encoding="utf-8"))


def derive(facts: dict, project_dir: Path, repo: str, branch: str) -> dict:
    docs = project_dir / "docs"
    tasks = parse_task(docs / "tasks")
    plan_info: dict[str, dict] = {}
    for p in sorted(docs.glob("plans/PLAN-*.md")):
        if "summary" in p.stem:
            continue
        m = re.search(r"PLAN-(\d+)", p.stem)
        if m:
            plan_info[f"T-{int(m.group(1)):03d}"] = parse_plan(p)
    verdicts = parse_verdicts(docs)
    risks = parse_risks(docs / "RISKS.md")
    gh = facts.get("github") or {}
    merged = gh.get("merged_prs") or []
    open_prs = gh.get("open_prs") or []
    releases = gh.get("releases") or []
    local = facts.get("local_git") or {}
    for t in tasks:
        tid = t["id"]
        related_prs = []
        for pr in merged:
            hay = f"{pr.get('title') or ''} {pr.get('body_excerpt') or ''} {pr.get('head') or ''}"
            if re.search(rf"(?<![A-Za-z0-9-]){re.escape(tid)}(?![0-9])", hay):
                related_prs.append(pr)
        related_releases = [r for r in releases if re.search(rf"(?<![A-Za-z0-9-]){re.escape(tid)}(?![0-9])", f"{r.get('tag_name') or ''} {r.get('name') or ''}")]
        doc_status = t["status"].lower()
        platform_done = bool(related_prs or related_releases)
        if platform_done:
            lifecycle = "done"
            status = f"released:{related_releases[-1].get('tag_name')}" if related_releases else "merged"
        else:
            lifecycle = doc_status if doc_status in ICONS else "unknown"
            status = f"doc:{doc_status}"
        conflict = None
        if platform_done and doc_status != "done":
            conflict = f"doc={doc_status}→platform={lifecycle}"
        t.update({
            "lifecycle": lifecycle,
            "status": status,
            "conflict": conflict,
            "prs": related_prs,
            "releases": related_releases,
            "plan": plan_info.get(tid, {}),
            "verdicts": verdicts.get(tid, []),
            "github_url": f"https://github.com/{repo}/blob/{branch}/docs/tasks/{t['file']}",
        })
    return {
        "tasks": tasks,
        "position": parse_index(docs / "INDEX.md"),
        "risks": risks,
        "merged_prs": merged,
        "open_prs": open_prs,
        "releases": releases,
        "head": f"{local.get('branch') or '?'}@{short_sha(local.get('head'))}",
        "as_of": facts.get("generated_at") or datetime.now(TZ).isoformat(timespec="seconds"),
    }


def render_markdown(project: str, d: dict) -> str:
    lines = [f"# {project} · 项目状态视图", "", f"> 派生视图（非事实源） · as_of {d['as_of']} · {d['head']}", ""]
    lines += ["## 项目定位", f"- {d['position'] or '(未解析到项目目标)'}", ""]
    lines += ["## 任务"]
    for t in d["tasks"]:
        icon = ICONS.get(t["lifecycle"], "❓")
        warn = f" · ⚠️ {t['conflict']}（以平台为准）" if t["conflict"] else ""
        lines.append(f"- {icon} **{t['id']}** {t['title']} · `{t['lifecycle']}` / {t['status']}{warn}")
        if t["goal"]:
            lines.append(f"  - 目标：{t['goal']}")
        if t["plan"].get("slices"):
            lines.append("  - 切片")
            for sl in t["plan"]["slices"]:
                sid = sl["id"][1:] if sl["id"].startswith("S") else sl["id"]
                lines.append(f"    - Slice-{sid} {sl['title']}")
                if sl.get("deps"):
                    lines.append(f"      - 依赖：{sl['deps']}")
                lines.append("      - 状态：待开始")
        if t["plan"].get("decisions"):
            lines.append("  - 待决定")
            for dec in t["plan"]["decisions"]:
                lines.append(f"    - {dec}")
        ev = []
        for pr in t["prs"][:5]:
            ev.append(f"PR #{pr.get('number')} `{short_sha(pr.get('merge_commit_sha'))}`")
        for r in t["releases"][:2]:
            ev.append(f"release `{r.get('tag_name')}`")
        ev += t["verdicts"][:4]
        if ev:
            lines.append("  - 证据：" + " · ".join(ev))
        lines.append(f"  - 任务卡：[打开任务卡]({t['github_url']})")
    lines += ["", "## 平台概览", f"- 已合并 PR {len(d['merged_prs'])} · 打开 PR {len(d['open_prs'])} · release {len(d['releases'])}"]
    if d["releases"]:
        lines.append("- 最新 release：" + "、".join(f"`{r.get('tag_name')}`" for r in d["releases"][-3:]))
    lines += ["", "## 风险"]
    lines += [f"- {r}" for r in d["risks"]]
    return humanize_ids("\n".join(lines)) + "\n"


def render_text(project: str, d: dict, md_path: Path | None = None, html_path: Path | None = None) -> str:
    lines = [f"{project} · 项目状态视图 · as_of {d['as_of']} · {d['head']}"]
    if d["position"]:
        lines.append(f"定位：{d['position']}")
    for t in d["tasks"]:
        icon = ICONS.get(t["lifecycle"], "❓")
        warn = f" ⚠️ {t['conflict']}" if t["conflict"] else ""
        lines.append(f"{icon} {t['id']} {t['lifecycle']} · {t['title']}{warn}")
    blockers = []
    for t in d["tasks"]:
        blockers += [f"{t['id']}/{x}" for x in t["plan"].get("decisions", [])]
    if blockers:
        lines.append("待决定：" + "；".join(blockers)[:120])
    lines.append(f"平台：已合并 PR {len(d['merged_prs'])} · 打开 PR {len(d['open_prs'])} · release {len(d['releases'])}")
    if d["risks"]:
        lines.append("风险：" + "；".join(d["risks"][:3]))
    if md_path:
        lines.append(f"Markmap：{md_path}")
    if html_path:
        lines.append(f"HTML：{html_path}")
    return humanize_ids("\n".join(lines[:10])) + "\n"


def render_html(md_path: Path, html_path: Path) -> str | None:
    cmd = ["npx", "--yes", "markmap-cli", "--offline", "--no-open", str(md_path), "-o", str(html_path)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except Exception as exc:  # noqa: BLE001
        return f"markmap failed: {exc}"
    if proc.returncode != 0 or not html_path.exists() or html_path.stat().st_size == 0:
        return f"markmap failed rc={proc.returncode}: {(proc.stderr or proc.stdout)[-200:]}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="qt-snapshot-recorder")
    parser.add_argument("--out-dir", default=str(ROOT / "runs" / "views"))
    parser.add_argument("--no-html", action="store_true")
    args = parser.parse_args()

    cfg = yaml.safe_load((ROOT / "projects.yaml").read_text(encoding="utf-8")) or {}
    project = (cfg.get("projects") or {}).get(args.project)
    if not project:
        sys.exit(f"unknown project: {args.project}")
    project_dir = resolve_product_dir(project.get("local_dir", ""))
    if not (project_dir / "docs").exists():
        sys.exit(f"product docs not found: {project_dir / 'docs'}")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
    facts = collect_facts(args.project, cfg, project_dir, out_dir, stamp)
    d = derive(facts, project_dir, project.get("repo", ""), project.get("default_branch", "develop"))

    md_path = out_dir / f"{args.project}-{stamp}.md"
    html_path = out_dir / f"{args.project}-{stamp}.html"
    txt_path = out_dir / f"{args.project}-{stamp}.txt"
    md_path.write_text(render_markdown(args.project, d), encoding="utf-8")
    html_err = None
    if not args.no_html:
        html_err = render_html(md_path, html_path)
    text = render_text(args.project, d, md_path, html_path if not html_err else None)
    txt_path.write_text(text, encoding="utf-8")
    print(text)
    print(f"\nmd:   {md_path}")
    print(f"txt:  {txt_path}")
    if html_err:
        print(f"html: FAILED ({html_err})")
    elif not args.no_html:
        print(f"html: {html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
