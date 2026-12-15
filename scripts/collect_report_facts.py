#!/usr/bin/env python3
"""Collect deterministic facts for daily/weekly/monthly reports.

Reads (read-only):
  - GitHub: merged/open PRs, reviews, check-runs, releases, commits, team PRs
  - local product repo: branch/head/commits/status
  - product repo docs/: tasks, reports (GATE/PLAN), reviews
  - team repo: agent runs (runs/*.json), bus messages
  - Feishu group messages in the period (context only)

Writes: runs/reports/REPORT-<period>-<date>.facts.json
Platform errors fail closed; Feishu context errors are recorded, not fabricated.

Usage:
  python scripts/collect_report_facts.py --project qt-snapshot-recorder --period day
  python scripts/collect_report_facts.py --project qt-snapshot-recorder --period day --date 2026-12-14
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests
import yaml

TZ = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = ROOT / "runs" / "reports"
API = "https://api.github.com"
PR_FILES_LIMIT = 100
PR_BODY_EXCERPT_CHARS = 2000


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


def gh_token() -> str:
    env = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
    if env:
        return env
    cred = Path.home() / ".git-credentials"
    if cred.exists():
        u = urlparse(cred.read_text(encoding="utf-8").strip())
        if u.password and "github" in (u.hostname or ""):
            return u.password
    sys.exit("no GitHub token: set GH_TOKEN or ~/.git-credentials")


def gh_get(session: requests.Session, path: str, params: dict | None = None):
    resp = session.get(API + path, params=params, timeout=30)
    if resp.status_code >= 400:
        raise RuntimeError(f"GitHub API {resp.status_code} {path}: {resp.text[:500]}")
    return resp.json()


def parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def in_period(value: str, start: datetime, end: datetime) -> bool:
    try:
        dt = parse_dt(value)
    except Exception:
        return False
    return start <= dt.astimezone(TZ) < end


def period_bounds(period: str, date_str: str) -> tuple[datetime, datetime]:
    if period == "status":
        # Status snapshot: all history up to now (bounded by API per_page limits).
        return datetime(2000, 1, 1, tzinfo=TZ), datetime.now(TZ) + timedelta(days=1)
    d = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=TZ)
    if period == "day":
        return d, d + timedelta(days=1)
    if period == "week":
        start = d - timedelta(days=d.weekday())
        return start, start + timedelta(days=7)
    if period == "month":
        start = d.replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1)
        return start, end
    raise SystemExit(f"unknown period: {period}")


def reviews_for(session: requests.Session, repo: str, number: int) -> list[dict]:
    data = gh_get(session, f"/repos/{repo}/pulls/{number}/reviews", {"per_page": 100})
    latest: dict[str, dict] = {}
    for r in data:
        user = (r.get("user") or {}).get("login") or "unknown"
        latest[user] = {
            "user": user,
            "state": (r.get("state") or "").upper(),
            "submitted_at": r.get("submitted_at"),
            "html_url": r.get("html_url"),
        }
    return list(latest.values())


def checks_for(session: requests.Session, repo: str, sha: str) -> list[dict]:
    if not sha:
        return []
    data = gh_get(session, f"/repos/{repo}/commits/{sha}/check-runs", {"per_page": 100})
    return [
        {
            "name": r.get("name"),
            "status": r.get("status"),
            "conclusion": r.get("conclusion"),
            "html_url": r.get("html_url"),
        }
        for r in (data.get("check_runs") or [])
    ]


def pr_files_for(
    session: requests.Session, repo: str, number: int, changed_files: int | None = None
) -> tuple[list[str], bool]:
    """Return (file paths, truncated). Up to PR_FILES_LIMIT paths; never guesses."""
    data = gh_get(
        session,
        f"/repos/{repo}/pulls/{number}/files",
        {"per_page": PR_FILES_LIMIT},
    )
    files = [f.get("filename") for f in (data or []) if isinstance(f, dict) and f.get("filename")]
    truncated = len(files) >= PR_FILES_LIMIT
    if changed_files is not None and len(files) < int(changed_files):
        truncated = True
    return files[:PR_FILES_LIMIT], truncated


def pr_summary(session: requests.Session, repo: str, pr: dict, detail: bool = False) -> dict:
    if detail:
        pr = gh_get(session, f"/repos/{repo}/pulls/{pr['number']}")
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    files, files_truncated = pr_files_for(session, repo, pr["number"], pr.get("changed_files"))
    body = pr.get("body") or ""
    return {
        "number": pr.get("number"),
        "title": pr.get("title"),
        "html_url": pr.get("html_url"),
        "state": pr.get("state"),
        "merged": pr.get("merged"),
        "merged_at": pr.get("merged_at"),
        "merged_by": (pr.get("merged_by") or {}).get("login"),
        "merge_commit_sha": pr.get("merge_commit_sha"),
        "base": base.get("ref"),
        "head": head.get("ref"),
        "head_sha": head.get("sha"),
        "labels": [x.get("name") for x in (pr.get("labels") or [])],
        "additions": pr.get("additions"),
        "deletions": pr.get("deletions"),
        "changed_files": pr.get("changed_files"),
        "created_at": pr.get("created_at"),
        "updated_at": pr.get("updated_at"),
        "files": files,
        "files_truncated": files_truncated,
        "body_excerpt": body[:PR_BODY_EXCERPT_CHARS],
        "reviews": reviews_for(session, repo, pr["number"]),
        "checks": checks_for(session, repo, head.get("sha") or ""),
    }


def collect_repo_prs(session: requests.Session, repo: str, start: datetime, end: datetime) -> dict:
    closed = gh_get(
        session,
        f"/repos/{repo}/pulls",
        {"state": "closed", "sort": "updated", "direction": "desc", "per_page": 100},
    )
    merged = [
        pr_summary(session, repo, pr, detail=True)
        for pr in closed
        if pr.get("merged_at") and in_period(pr["merged_at"], start, end)
    ]
    opened = gh_get(session, f"/repos/{repo}/pulls", {"state": "open", "per_page": 100})
    open_prs = [pr_summary(session, repo, pr) for pr in opened]
    return {"merged_prs": merged, "open_prs": open_prs}


def resolve_release_commit(
    session: requests.Session, repo: str, tag: str | None, local_dir: Path | None = None
) -> tuple[str | None, str | None, str | None]:
    """Resolve a release tag to a commit sha without fabricating values.

    Returns (commit_sha, source, error). Tries GitHub commits API first, then an
    optional local git repo (`git rev-parse <tag>^{commit}`).
    """
    if not tag:
        return None, None, "missing tag_name"
    error = None
    try:
        data = gh_get(session, f"/repos/{repo}/commits/{tag}")
        sha = data.get("sha") if isinstance(data, dict) else None
        if sha:
            return str(sha), "github", None
        error = "github commit response missing sha"
    except Exception as exc:  # noqa: BLE001
        error = f"github: {exc}"[:300]
    if local_dir is not None:
        sha = git_out(["-C", str(local_dir), "rev-parse", "--verify", f"{tag}^{{commit}}"])
        if sha:
            return sha.splitlines()[0].strip(), "git", None
        error = f"{error}; git: tag not found" if error else "git: tag not found"
    return None, None, error or "unresolved"


def collect_product_github(
    session: requests.Session,
    repo: str,
    start: datetime,
    end: datetime,
    default_branch: str,
    local_dir: Path | None = None,
) -> dict:
    data = collect_repo_prs(session, repo, start, end)
    releases = gh_get(session, f"/repos/{repo}/releases", {"per_page": 30})
    release_entries: list[dict] = []
    for r in releases:
        if not (r.get("created_at") and in_period(r["created_at"], start, end)):
            continue
        tag = r.get("tag_name")
        commit_sha, sha_source, sha_error = resolve_release_commit(session, repo, tag, local_dir)
        release_entries.append(
            {
                "tag_name": tag,
                "name": r.get("name"),
                "created_at": r.get("created_at"),
                "published_at": r.get("published_at"),
                "html_url": r.get("html_url"),
                "target_commitish": r.get("target_commitish"),
                "commit_sha": commit_sha,
                "commit_sha_source": sha_source,
                "commit_sha_error": sha_error,
            }
        )
    data["releases"] = release_entries
    commits = gh_get(
        session,
        f"/repos/{repo}/commits",
        {
            "sha": default_branch,
            "since": start.isoformat(),
            "until": end.isoformat(),
            "per_page": 100,
        },
    )
    data["commits"] = [
        {
            "sha": c.get("sha"),
            "message": ((c.get("commit") or {}).get("message") or "").splitlines()[0],
            "author": (c.get("author") or {}).get("login")
            or ((c.get("commit") or {}).get("author") or {}).get("name"),
            "date": ((c.get("commit") or {}).get("author") or {}).get("date"),
            "html_url": c.get("html_url"),
        }
        for c in commits
    ]
    return data


def collect_team_github(
    session: requests.Session,
    project_repo: str | None,
    team_repo: str | None,
    start: datetime,
    end: datetime,
    primary: dict | None = None,
) -> dict:
    """Collect team PRs; for a meta project (repo == team_repo) reuse primary facts."""
    if not team_repo:
        return {}
    if project_repo and project_repo == team_repo:
        primary = primary or {}
        return {
            "merged_prs": primary.get("merged_prs", []),
            "open_prs": primary.get("open_prs", []),
        }
    return collect_repo_prs(session, team_repo, start, end)


def git_out(args: list[str]) -> str:
    proc = subprocess.run(["git", *args], text=True, capture_output=True)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def collect_team_head(team_dir: Path) -> str | None:
    """Return team repo branch@sha7 for view meta.team_head; None when git unavailable."""
    branch = git_out(["-C", str(team_dir), "branch", "--show-current"])
    sha = git_out(["-C", str(team_dir), "rev-parse", "HEAD"])
    if not branch or not sha:
        return None
    return f"{branch}@{sha[:7]}"


def collect_local(product_dir: Path, start: datetime, end: datetime) -> dict:
    log = git_out(
        [
            "-C",
            str(product_dir),
            "log",
            f"--since={start.isoformat()}",
            f"--until={end.isoformat()}",
            "--pretty=format:%H|%an|%ad|%s",
            "--date=iso-strict",
            "-n",
            "100",
        ]
    )
    commits = []
    for line in log.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            commits.append({"sha": parts[0], "author": parts[1], "date": parts[2], "subject": parts[3]})
    return {
        "path": str(product_dir),
        "branch": git_out(["-C", str(product_dir), "branch", "--show-current"]),
        "head": git_out(["-C", str(product_dir), "rev-parse", "HEAD"]),
        "status_short": git_out(["-C", str(product_dir), "status", "--short"]).splitlines()[:50],
        "worktrees": git_out(["-C", str(product_dir), "worktree", "list"]).splitlines(),
        "commits": commits,
    }


def collect_tasks(team_dir: Path, product_dir: Path) -> list[dict]:
    out = []
    candidates: list[tuple[Path, Path]] = []
    for base in (product_dir, team_dir):
        pattern = "docs/tasks/*.md" if base == product_dir else "tasks/*.md"
        for p in sorted(base.glob(pattern)):
            candidates.append((p, base))
    for p, base in candidates:
        text = p.read_text(encoding="utf-8")
        title = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#")), p.stem)
        def field(name: str) -> str | None:
            m = re.search(rf"^{name}:\s*(.+)$", text, re.MULTILINE | re.IGNORECASE)
            return m.group(1).strip() if m else None
        out.append(
            {
                "path": str(p.relative_to(base)),
                "title": title,
                "status": field("Status"),
                "owner": field("Owner"),
                "reviewer": field("Reviewer"),
                "gate": field("Gate"),
                "mtime": datetime.fromtimestamp(p.stat().st_mtime, TZ).isoformat(timespec="seconds"),
            }
        )
    return out


def collect_reports(team_dir: Path, product_dir: Path, start: datetime, end: datetime) -> dict:
    out: dict[str, list[dict]] = {"gates": [], "reviews": [], "plans": []}
    specs = [
        ("gates", product_dir, "docs/reports/GATE-*.md"),
        ("reviews", product_dir, "docs/reviews/REVIEW-*.md"),
        ("plans", product_dir, "docs/plans/PLAN-*.md"),
        ("gates", team_dir, "reports/GATE-*.md"),
        ("reviews", team_dir, "reviews/REVIEW-*.md"),
        ("plans", team_dir, "reports/PLAN-*.md"),
    ]
    seen: set[Path] = set()
    for key, base, pattern in specs:
        for p in sorted(base.glob(pattern)):
            if p in seen:
                continue
            seen.add(p)
            mtime = datetime.fromtimestamp(p.stat().st_mtime, TZ)
            if not (start <= mtime < end):
                continue
            text = p.read_text(encoding="utf-8")
            first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
            out[key].append(
                {"path": str(p.relative_to(base)), "mtime": mtime.isoformat(timespec="seconds"), "heading": first[:160]}
            )
    return out


def collect_runs(team_dir: Path, start: datetime, end: datetime) -> list[dict]:
    out = []
    for p in sorted((team_dir / "runs").glob("*.json")):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        ts = rec.get("ts") or ""
        try:
            dt = datetime.strptime(ts, "%Y%m%d-%H%M%S").replace(tzinfo=TZ)
        except Exception:
            continue
        if not (start <= dt < end):
            continue
        result = rec.get("result")
        text = ""
        if isinstance(result, dict):
            text = str(result.get("result") or "")
        out.append(
            {
                "path": str(p.relative_to(team_dir)),
                "ts": dt.isoformat(timespec="seconds"),
                "role": rec.get("role"),
                "task": rec.get("task"),
                "elapsed_s": rec.get("elapsed_s"),
                "cost_usd": (result or {}).get("total_cost_usd") if isinstance(result, dict) else None,
                "session_id": (result or {}).get("session_id") if isinstance(result, dict) else None,
                "result_excerpt": text[:800],
            }
        )
    return out


def collect_bus(team_dir: Path, start: datetime, end: datetime) -> list[dict]:
    path = team_dir / "bus" / "messages.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            msg = json.loads(line)
        except Exception:
            continue
        ts = msg.get("ts")
        if not ts:
            continue
        try:
            if not (start <= parse_dt(ts).astimezone(TZ) < end):
                continue
        except Exception:
            continue
        out.append(
            {
                "ts": ts,
                "sender": msg.get("sender"),
                "recipients": msg.get("recipients"),
                "type": msg.get("type"),
                "task": msg.get("task"),
                "body": str(msg.get("body") or "")[:300],
            }
        )
    return out[-100:]


def collect_feishu(chat_env: str, start: datetime, end: datetime) -> tuple[list[dict], str]:
    import feishu_notify as fn

    fn.load_env()
    app_id = os.getenv("LARK_APP_ID")
    secret = os.getenv("LARK_APP_SECRET")
    chat = os.getenv(chat_env or "FEISHU_CHAT_ID")
    if not (app_id and secret and chat):
        return [], "missing Feishu env"
    try:
        token = fn.tenant_token(app_id, secret)
        resp = requests.get(
            "https://open.feishu.cn/open-apis/im/v1/messages",
            headers={"Authorization": f"Bearer {token}"},
            params={
                "container_id_type": "chat",
                "container_id": chat,
                "sort_type": "ByCreateTimeDesc",
                "page_size": 50,
            },
            timeout=30,
        ).json()
    except Exception as exc:  # noqa: BLE001
        return [], f"feishu error: {exc}"
    if resp.get("code") != 0:
        return [], f"feishu code {resp.get('code')}: {resp.get('msg')}"
    start_ms, end_ms = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    out = []
    for item in (resp.get("data") or {}).get("items") or []:
        try:
            ct = int(item.get("create_time") or 0)
        except Exception:
            continue
        if not (start_ms <= ct < end_ms):
            continue
        sender = item.get("sender") or {}
        content = (item.get("body") or {}).get("content") or ""
        try:
            parsed = json.loads(content)
            text = parsed.get("text") or parsed.get("title") or str(parsed)[:200]
        except Exception:
            text = content[:200]
        out.append(
            {
                "create_time": datetime.fromtimestamp(ct / 1000, TZ).isoformat(timespec="seconds"),
                "message_id": item.get("message_id"),
                "msg_type": item.get("msg_type"),
                "sender_type": sender.get("id_type"),
                "sender_id": sender.get("id"),
                "text": str(text)[:300],
            }
        )
    out.reverse()
    return out, "ok"


def main() -> int:
    load_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="qt-snapshot-recorder")
    parser.add_argument("--period", choices=["day", "week", "month", "status"], default="day")
    parser.add_argument("--date", default=None, help="YYYY-MM-DD (Asia/Shanghai)")
    parser.add_argument("--projects-file", default=str(ROOT / "projects.yaml"))
    parser.add_argument("--out", default=None)
    parser.add_argument("--no-feishu", action="store_true")
    parser.add_argument("--no-context", action="store_true", help="skip runs/bus/feishu context (for status queries)")
    args = parser.parse_args()

    date_str = args.date or datetime.now(TZ).strftime("%Y-%m-%d")
    start, end = period_bounds(args.period, date_str)

    projects = yaml.safe_load(Path(args.projects_file).read_text(encoding="utf-8")) or {}
    team_repo = projects.get("team_repo")
    project = (projects.get("projects") or {}).get(args.project)
    if not project:
        sys.exit(f"project not found in projects.yaml: {args.project}")

    product_dir = (ROOT / project.get("local_dir", "")).resolve()
    token = gh_token()
    session = requests.Session()
    session.headers.update(
        {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-team-daily-report",
        }
    )

    try:
        github = collect_product_github(
            session,
            project["repo"],
            start,
            end,
            project.get("default_branch", "develop"),
            local_dir=product_dir,
        )
        team_github = collect_team_github(
            session, project["repo"], team_repo, start, end, primary=github
        )
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"GitHub facts unavailable (fail closed): {exc}")

    feishu_ctx: list[dict] = []
    feishu_status = "skipped"
    if not args.no_feishu and not args.no_context:
        feishu_ctx, feishu_status = collect_feishu(project.get("feishu_chat_env", "FEISHU_CHAT_ID"), start, end)

    goal_files = []
    for rel in project.get("goal_files") or []:
        p = product_dir / rel
        goal_files.append({"path": f"{project.get('local_dir')}/{rel}", "exists": p.exists(), "bytes": p.stat().st_size if p.exists() else 0})

    facts = {
        "generated_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "period": {"type": args.period, "date": date_str, "start": start.isoformat(), "end": end.isoformat()},
        "project": {
            "name": args.project,
            "repo": project.get("repo"),
            "team_repo": team_repo,
            "local_dir": project.get("local_dir"),
            "default_branch": project.get("default_branch"),
            "release_branch": project.get("release_branch"),
            "gates": project.get("gates"),
            "ci_checks": project.get("ci_checks"),
        },
        "github": github,
        "team_github": team_github,
        "local_git": collect_local(product_dir, start, end),
        "team_head": collect_team_head(ROOT),
        "tasks": collect_tasks(ROOT, product_dir),
        "reports": collect_reports(ROOT, product_dir, start, end),
        "runs": [] if args.no_context else collect_runs(ROOT, start, end),
        "bus_context": [] if args.no_context else collect_bus(ROOT, start, end),
        "feishu_context": feishu_ctx,
        "feishu_status": feishu_status,
        "goal_files": goal_files,
        "sources": {
            "facts": "GitHub PR/merge/review/checks/release/commits + local git + tasks/gates/reviews",
            "context": "Feishu messages + agent runs + bus messages (not approval facts)",
            "approval_fact": "GitHub review/merge records only",
        },
    }

    out = Path(args.out) if args.out else RUNS_DIR / f"REPORT-{args.period}-{date_str}.facts.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"facts: {out}")
    print(
        f"merged_prs={len(github['merged_prs'])} open_prs={len(github['open_prs'])} "
        f"releases={len(github['releases'])} commits={len(github['commits'])} "
        f"team_merged={len(team_github.get('merged_prs', []))} "
        f"tasks={len(facts['tasks'])} runs={len(facts['runs'])} "
        f"feishu={len(feishu_ctx)} ({feishu_status})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
