#!/usr/bin/env python3
"""Query GitHub PR review/merge facts on demand.

No local ledger, no continuous sync. The code platform is the source of truth.
If the platform is unavailable, fail closed.

Usage:
  python scripts/query_approvals.py --repo owner/name
  python scripts/query_approvals.py --repo owner/name --pr 1 --pr 2
  python scripts/query_approvals.py --repo owner/name > reports/APPROVALS-$(date +%F).json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

API = "https://api.github.com"
TASK_RE = re.compile(r"\bT-\d+\b")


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


def api(path: str, tok: str) -> dict:
    req = urllib.request.Request(API + path)
    req.add_header("Authorization", f"Bearer {tok}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        sys.exit(f"GitHub API {exc.code}: {body[:500]}")


def base_gate(base_ref: str) -> str:
    return "G3" if base_ref == "main" else "G2"


def task_of(pr: dict) -> str | None:
    text = f"{pr.get('title') or ''}\n{pr.get('body') or ''}"
    m = TASK_RE.search(text)
    return m.group(0) if m else None


def facts_for_pr(repo: str, pr: dict, tok: str) -> list[dict]:
    n = pr["number"]
    gate = base_gate((pr.get("base") or {}).get("ref", ""))
    task = task_of(pr)
    out: list[dict] = []

    for review in api(f"/repos/{repo}/pulls/{n}/reviews?per_page=100", tok):
        state = (review.get("state") or "").upper()
        decision = {
            "APPROVED": "approve",
            "CHANGES_REQUESTED": "changes",
            "COMMENTED": "comment",
            "DISMISSED": "dismissed",
        }.get(state)
        if not decision:
            continue
        out.append(
            {
                "source": "github",
                "kind": "review",
                "gate": gate,
                "task": task,
                "pr": n,
                "artifact": f"PR #{n}",
                "approver": (review.get("user") or {}).get("login") or "unknown",
                "decision": decision,
                "commit": review.get("commit_id"),
                "ts": review.get("submitted_at"),
                "raw_url": review.get("html_url"),
                "note": pr.get("title"),
            }
        )

    if pr.get("merged"):
        out.append(
            {
                "source": "github",
                "kind": "merge",
                "gate": gate,
                "task": task,
                "pr": n,
                "artifact": f"PR #{n}",
                "approver": (pr.get("merged_by") or {}).get("login") or "unknown",
                "decision": "merged",
                "commit": pr.get("merge_commit_sha"),
                "ts": pr.get("merged_at"),
                "raw_url": pr.get("html_url"),
                "note": pr.get("title"),
            }
        )
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--pr", type=int, action="append", default=None)
    args = parser.parse_args()

    tok = token()
    if args.pr:
        prs = [api(f"/repos/{args.repo}/pulls/{n}", tok) for n in args.pr]
    else:
        listed = api(f"/repos/{args.repo}/pulls?state=closed&per_page=100", tok)
        prs = [
            api(f"/repos/{args.repo}/pulls/{item['number']}", tok)
            for item in listed
            if item.get("merged_at")
        ]

    facts: list[dict] = []
    for pr in prs:
        facts.extend(facts_for_pr(args.repo, pr, tok))

    print(json.dumps(facts, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
