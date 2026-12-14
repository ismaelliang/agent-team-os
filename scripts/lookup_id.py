#!/usr/bin/env python3
"""Find a team code/id (T-001, G1, S2, T-001/D1, ADR-003, R-002, K-003) in the team repo and product docs.

Read-only. Prints file:line + context + GitHub URL.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = {
    "team_repo": "ismaelliang/agent-team-os",
    "projects": {
        "qt-snapshot-recorder": {
            "repo": "ismaelliang/qt-snapshot-recorder",
            "local_dir": "../qt-snapshot-recorder",
            "default_branch": "develop",
        }
    },
}

SKIP_DIRS = {".git", "shots", "runs", "node_modules", ".venv", "worktrees", ".claude", "__pycache__"}


def load_config() -> dict:
    p = ROOT / "projects.yaml"
    if p.exists() and yaml is not None:
        return yaml.safe_load(p.read_text(encoding="utf-8")) or DEFAULT_CONFIG
    return DEFAULT_CONFIG


def team_docs() -> list[tuple[Path, str, str, str]]:
    out = []
    for p in ROOT.rglob("*.md"):
        rel = p.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        out.append((p, str(rel), "team", "main"))
    return out


def product_docs(project: dict) -> list[tuple[Path, str, str, str]]:
    out = []
    product_dir = (ROOT / project.get("local_dir", "")).resolve()
    if not product_dir.exists():
        return out
    repo = project.get("repo", "")
    branch = project.get("default_branch", "main")
    for p in product_dir.rglob("*.md"):
        rel = p.relative_to(product_dir)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if rel.parts and rel.parts[0] in {"docs", "reports"}:
            out.append((p, str(rel), repo, branch))
        elif rel.name in {"README.md", "AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md"}:
            out.append((p, str(rel), repo, branch))
    return out


def github_url(repo: str, branch: str, rel: str) -> str:
    return f"https://github.com/{repo}/blob/{branch}/{rel}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("id", help="e.g. T-001, T-001/D1, G1, S2, ADR-003, R-002, K-003")
    parser.add_argument("--max", type=int, default=20)
    parser.add_argument("--context", type=int, default=0, help="extra lines of context (0 = matching line only)")
    args = parser.parse_args()

    token = args.id.strip()
    pattern = re.compile(
        r"(?<![A-Za-z0-9_-])" + re.escape(token) + r"(?![A-Za-z0-9_-])", re.IGNORECASE
    )

    config = load_config()
    team_repo = config.get("team_repo", "ismaelliang/agent-team-os")
    sources: list[tuple[Path, str, str, str]] = []
    for p, rel, _, _ in team_docs():
        sources.append((p, rel, team_repo, "main"))
    for proj in (config.get("projects") or {}).values():
        sources.extend(product_docs(proj))

    hits: list[tuple[Path, str, str, str, int, str]] = []
    for p, rel, repo, branch in sources:
        if repo == "team":
            repo = team_repo
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for idx, line in enumerate(lines, start=1):
            if pattern.search(line):
                hits.append((p, rel, repo, branch, idx, line.strip()[:220]))
                if len(hits) >= args.max * 3:
                    break
        if len(hits) >= args.max * 3:
            break

    if not hits:
        print(
            f"no match for {token!r}. Try: T-001, T-002, T-001/D1, T-002/D1, G0, S1, ADR-003, R-002, K-003"
        )
        return 1

    def priority(rel: str) -> int:
        if rel == "INDEX.md":
            return 0
        if rel.startswith("tasks/"):
            return 1
        if rel.startswith("reports/"):
            return 2
        if rel.startswith("docs/process/"):
            return 2
        if rel.startswith("reviews/"):
            return 3
        if rel.startswith("docs/"):
            return 3
        return 5

    hits.sort(key=lambda h: (priority(h[1]), h[1], h[4]))
    print(f"matches for {token!r} ({min(len(hits), args.max)} shown, max {args.max}):\n")
    seen: set[Path] = set()
    for n, (p, rel, repo, branch, idx, text) in enumerate(hits[: args.max], start=1):
        if p not in seen:
            seen.add(p)
            print(f"{rel}  ({github_url(repo, branch, rel)})")
        print(f"  {idx}: {text}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
