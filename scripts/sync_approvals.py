#!/usr/bin/env python3
"""Materialize GitHub PR review/merge facts into bus/approvals.jsonl.

Code platform is the source of truth. This script is an idempotent indexer:
  - reads PR reviews and merge records from GitHub
  - appends only missing records to bus/approvals.jsonl
  - never treats chat/Feishu text as the fact

Usage:
  python scripts/sync_approvals.py --repo owner/name
  python scripts/sync_approvals.py --repo owner/name --pr 1 --pr 2
  python scripts/sync_approvals.py --repo owner/name --dry-run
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

ROOT = Path(__file__).resolve().parents[1]
APPROVALS = ROOT / "bus" / "approvals.jsonl"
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


def existing_ids() -> set[str]:
    if not APPROVALS.exists():
        return set()
    ids: set[str] = set()
    for line in APPROVALS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ids.add(json.loads(line)["id"])
        except (json.JSONDecodeError, KeyError):
            continue
    return ids


def base_gate(base_ref: str) -> str:
    return "G3" if base_ref == "main" else "G2"


def task_of(pr: dict) -> str | None:
    text = f"{pr.get('title') or ''}\n{pr.get('body') or ''}"
    m = TASK_RE.search(text)
    return m.group(0) if m else None


def records_for_pr(repo: str, pr: dict, tok: str) -> list[dict]:
    n = pr["number"]
    out: list[dict] = []
    gate = base_gate((pr.get("base") or {}).get("ref", ""))
    task = task_of(pr)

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
        user = (review.get("user") or {}).get("login") or "unknown"
        out.append(
            {
                "id": f"gh:{repo}:pr:{n}:review:{review.get('id')}",
                "source": "github",
                "kind": "review",
                "gate": gate,
                "task": task,
                "pr": n,
                "artifact": f"PR #{n}",
                "approver": user,
                "decision": decision,
                "commit": review.get("commit_id"),
                "ts": review.get("submitted_at"),
                "raw_url": review.get("html_url"),
                "note": pr.get("title"),
            }
        )

    if pr.get("merged"):
        merged_by = (pr.get("merged_by") or {}).get("login") or "unknown"
        out.append(
            {
                "id": f"gh:{repo}:pr:{n}:merge",
                "source": "github",
                "kind": "merge",
                "gate": gate,
                "task": task,
                "pr": n,
                "artifact": f"PR #{n}",
                "approver": merged_by,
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
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    tok = token()
    prs: list[dict] = []
    if args.pr:
        for n in args.pr:
            prs.append(api(f"/repos/{args.repo}/pulls/{n}", tok))
    else:
        listed = api(f"/repos/{args.repo}/pulls?state=closed&per_page=100", tok)
        # The list endpoint omits merged_by; fetch detail for merged PRs.
        for item in listed:
            if not item.get("merged_at"):
                continue
            prs.append(api(f"/repos/{args.repo}/pulls/{item['number']}", tok))

    seen = existing_ids()
    new_records: list[dict] = []
    for pr in prs:
        if not pr.get("merged") and not args.pr:
            continue
        for rec in records_for_pr(args.repo, pr, tok):
            if rec["id"] not in seen:
                seen.add(rec["id"])
                new_records.append(rec)

    if args.dry_run:
        print(json.dumps(new_records, ensure_ascii=False, indent=2))
        return 0

    APPROVALS.parent.mkdir(parents=True, exist_ok=True)
    with APPROVALS.open("a", encoding="utf-8") as f:
        for rec in new_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"repo={args.repo} scanned_prs={len(prs)} appended={len(new_records)}")
    for rec in new_records:
        print(
            f"  {rec['id']}  {rec['approver']}  {rec['decision']}  "
            f"{rec.get('commit')}  {rec.get('raw_url')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
