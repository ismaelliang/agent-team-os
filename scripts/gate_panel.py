#!/usr/bin/env python3
"""Read-only pending-approval panel backed by GitHub platform facts.

No local approval ledger. If GitHub is unavailable, fail closed.

Usage:
  python scripts/gate_panel.py --repo owner/name
  python scripts/gate_panel.py --repo owner/name --feishu
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

API = "https://api.github.com"
ROOT = Path(__file__).resolve().parents[1]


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


def token() -> str:
    env = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
    if env:
        return env
    cred = Path.home() / ".git-credentials"
    if cred.exists():
        u = urlparse(cred.read_text(encoding="utf-8").strip())
        if u.password and "github" in (u.hostname or ""):
            return u.password
    sys.exit("no GitHub token: set GH_TOKEN or ~/.git-credentials")


def api(path: str, tok: str) -> dict | list:
    req = urllib.request.Request(API + path)
    req.add_header("Authorization", f"Bearer {tok}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        sys.exit(f"GitHub API {exc.code}: {body[:500]} (fail closed)")


def checks_summary(repo: str, sha: str, tok: str) -> tuple[str, int, int, int]:
    data = api(f"/repos/{repo}/commits/{sha}/check-runs?per_page=100", tok)
    runs = data.get("check_runs") or []
    pending = sum(1 for r in runs if r.get("status") != "completed")
    failed = sum(
        1
        for r in runs
        if r.get("status") == "completed"
        and r.get("conclusion") not in ("success", "neutral", "skipped")
    )
    passed = len(runs) - pending - failed
    if not runs:
        return "none", passed, failed, pending
    if failed:
        return "fail", passed, failed, pending
    if pending:
        return "pending", passed, failed, pending
    return "pass", passed, failed, pending


def reviews_summary(repo: str, pr: int, tok: str) -> str:
    reviews = api(f"/repos/{repo}/pulls/{pr}/reviews?per_page=100", tok)
    latest: dict[str, str] = {}
    for review in reviews:
        user = (review.get("user") or {}).get("login") or "unknown"
        latest[user] = (review.get("state") or "").upper()
    if not latest:
        return "none"
    approved = [u for u, s in latest.items() if s == "APPROVED"]
    changes = [u for u, s in latest.items() if s == "CHANGES_REQUESTED"]
    if changes:
        return "changes:" + ",".join(changes)
    if approved:
        return "approved:" + ",".join(approved)
    return "commented"


def gate_for(base: str, head: str) -> str:
    if head.startswith("gate/"):
        return "G0/G1"
    if base == "main":
        return "G3"
    if head.startswith("agent/"):
        return "G2"
    return "G2"


def action_for(base: str, checks: str, labels: set[str], reviews: str) -> str:
    if "agent-review:fail" in labels:
        return "developer fix"
    if checks in ("none", "pending"):
        return "wait CI"
    if checks == "fail":
        return "developer fix"
    if base == "main":
        return "human release approve + merge"
    if reviews.startswith("changes:"):
        return "developer fix / human decide"
    return "human review + merge"


def build_rows(repo: str, tok: str) -> list[dict]:
    prs = api(f"/repos/{repo}/pulls?state=open&per_page=100", tok)
    rows: list[dict] = []
    for pr in prs:
        base = (pr.get("base") or {}).get("ref", "")
        head = (pr.get("head") or {}).get("ref", "")
        labels = {x.get("name") for x in (pr.get("labels") or [])}
        checks, p, f, pend = checks_summary(repo, (pr.get("head") or {}).get("sha", ""), tok)
        reviews = reviews_summary(repo, pr["number"], tok)
        rows.append(
            {
                "gate": gate_for(base, head),
                "pr": pr["number"],
                "title": pr.get("title") or "",
                "base": base,
                "head": head,
                "checks": f"{checks} ({p}/{f}/{pend})",
                "agent_review": ",".join(sorted(x for x in labels if x.startswith("agent-review:"))) or "-",
                "reviews": reviews,
                "action": action_for(base, checks, labels, reviews),
                "url": pr.get("html_url") or "",
            }
        )
    return rows


def render(rows: list[dict]) -> str:
    if not rows:
        return "当前没有 open PR；没有待审批事项。"
    header = "| Gate | PR | Base←Head | Checks | AgentReview | Reviews | 需要的动作 |"
    sep = "|---|---|---|---|---|---|---|"
    lines = [header, sep]
    for r in rows:
        lines.append(
            f"| {r['gate']} | #{r['pr']} | {r['base']}←{r['head']} | {r['checks']} | "
            f"{r['agent_review']} | {r['reviews']} | {r['action']} |"
        )
    lines.append("")
    for r in rows:
        lines.append(f"- #{r['pr']} {r['title']} — {r['url']}")
    return "\n".join(lines)


def send_feishu(text: str, mention: str | None) -> None:
    import feishu_notify as fn

    fn.load_env()
    app_id = os.getenv("LARK_APP_ID")
    secret = os.getenv("LARK_APP_SECRET")
    chat = os.getenv("FEISHU_CHAT_ID")
    if not (app_id and secret and chat):
        sys.exit("Feishu env missing: LARK_APP_ID / LARK_APP_SECRET / FEISHU_CHAT_ID")
    if mention:
        text = f'<at user_id="{mention}">Nat</at> {text}'
    fn.send_app(app_id, secret, chat, fn.text_payload(text), False)


def main() -> int:
    load_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--feishu", action="store_true")
    parser.add_argument("--mention", default=os.getenv("FEISHU_ME_OPEN_ID"))
    args = parser.parse_args()

    rows = build_rows(args.repo, token())
    text = render(rows)
    print(text)
    if args.feishu:
        send_feishu("待审批面板（GitHub 平台事实）\n\n" + text, args.mention)
        print("\n[feishu] panel sent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
