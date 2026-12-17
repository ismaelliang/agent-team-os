#!/usr/bin/env python3
"""Minimal path-guard + CODEOWNERS checker prototype.

Supports:
- Local staged check (--staged) for pre-commit hooks
- Diff check (--base <ref> --head <ref>) for CI / PR or server-side pre-receive
- Actor mode (--mode actor --actor <login>) for multi-App / distinct bot identities
- Branch mode (--mode branch --branch <name>) for L0 single-account workflows
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def glob_to_regex(pattern: str) -> re.Pattern:
    """Convert a POSIX-style path glob (supporting *, ?, **) to a compiled regex."""
    pattern = pattern.lstrip("/")
    i = 0
    n = len(pattern)
    parts: List[str] = ["^"]
    while i < n:
        ch = pattern[i]
        if ch == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                if i + 2 < n and pattern[i + 2] == "/":
                    parts.append("(?:.*/)?")
                    i += 3
                else:
                    parts.append(".*")
                    i += 2
            else:
                parts.append("[^/]*")
                i += 1
        elif ch == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(ch))
            i += 1
    parts.append("$")
    return re.compile("".join(parts))


def matches_any(path: str, patterns: List[str]) -> Optional[str]:
    for pat in patterns:
        if glob_to_regex(pat).match(path):
            return pat
    return None


def parse_codeowners(text: str) -> List[Tuple[str, List[str]]]:
    rules: List[Tuple[str, List[str]]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        if len(tokens) < 2:
            continue
        rules.append((tokens[0], tokens[1:]))
    return rules


def codeowner_match(path: str, pattern: str) -> bool:
    anchored = pattern.startswith("/")
    is_dir = pattern.endswith("/")
    core = pattern.strip("/")
    if not core:
        return False
    if is_dir:
        pat = core + "/**"
    else:
        pat = core
    if not anchored and "/" not in core:
        pat = "**/" + pat
    return glob_to_regex(pat).match(path) is not None


def resolve_codeowners(
    files: List[str], rules: List[Tuple[str, List[str]]]
) -> Dict[str, List[str]]:
    """Return {file: [owners]} using GitHub's last-match-wins semantics."""
    result: Dict[str, List[str]] = {}
    for f in files:
        matched: List[str] = []
        for pat, owners in rules:
            if codeowner_match(f, pat):
                matched = owners
        if matched:
            result[f] = matched
    return result


def run_git(repo: Path, args: List[str]) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo)] + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "git {} failed: {}".format(" ".join(args), proc.stderr.strip())
        )
    return proc.stdout


def get_changed_files(
    repo: Path, staged: bool, base: Optional[str], head: Optional[str]
) -> List[str]:
    if staged:
        out = run_git(repo, ["diff", "--cached", "--name-only", "--diff-filter=ACDMRTUXB"])
    else:
        if not base or not head:
            raise ValueError("--base and --head are required unless --staged is set")
        try:
            out = run_git(
                repo,
                ["diff", "--name-only", "--diff-filter=ACDMRTUXB", "{}...{}".format(base, head)],
            )
        except RuntimeError:
            out = run_git(
                repo,
                ["diff", "--name-only", "--diff-filter=ACDMRTUXB", base, head],
            )
    return [line.strip() for line in out.splitlines() if line.strip()]


def load_codeowners_text(
    repo: Path, codeowners_path: Optional[str], codeowners_ref: Optional[str]
) -> str:
    if codeowners_ref:
        try:
            return run_git(repo, ["show", codeowners_ref])
        except RuntimeError:
            return ""
    if codeowners_path:
        p = Path(codeowners_path)
        if p.exists():
            return p.read_text(encoding="utf-8")
    return ""


def select_rule(
    policy: dict, mode: str, actor: Optional[str], branch: Optional[str]
) -> Tuple[str, Optional[dict]]:
    if mode == "actor":
        if not actor:
            raise ValueError("--actor is required in actor mode")
        return "actor={}".format(actor), policy.get("roles", {}).get(actor)
    if not branch:
        raise ValueError("--branch is required in branch mode")
    for pat, rule in policy.get("branches", {}).items():
        if glob_to_regex(pat).match(branch):
            return "branch={} (rule {})".format(branch, pat), rule
    return "branch={}".format(branch), None


def main() -> int:
    parser = argparse.ArgumentParser(description="Check changed paths against role/branch policy.")
    parser.add_argument("--repo", default=".", help="Path to git repository")
    parser.add_argument("--policy", required=True, help="Path to policy.json")
    parser.add_argument("--mode", choices=["actor", "branch"], default="actor")
    parser.add_argument("--actor", help="Platform actor / role (e.g. dev-agent[bot])")
    parser.add_argument("--branch", help="Branch name (e.g. feat/login)")
    parser.add_argument("--staged", action="store_true", help="Inspect staged changes")
    parser.add_argument("--base", help="Base ref for diff")
    parser.add_argument("--head", help="Head ref for diff")
    parser.add_argument("--codeowners", help="Path to CODEOWNERS file")
    parser.add_argument(
        "--codeowners-ref",
        help="Git object spec for CODEOWNERS (e.g. main:.github/CODEOWNERS)",
    )
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    policy = json.loads(Path(args.policy).read_text(encoding="utf-8"))

    try:
        files = get_changed_files(repo, args.staged, args.base, args.head)
        label, rule = select_rule(policy, args.mode, args.actor, args.branch)
    except (RuntimeError, ValueError) as exc:
        print("[path-guard] ERROR: {}".format(exc), file=sys.stderr)
        return 2

    if not files:
        print("[path-guard] PASS ({}): no changed files.".format(label))
        return 0

    if rule is None:
        print("[path-guard] FAIL ({}): no matching policy rule (fail-closed).".format(label))
        return 1

    allow = rule.get("allow", [])
    deny = rule.get("deny", [])
    violations: List[Tuple[str, str]] = []

    for f in files:
        denied_by = matches_any(f, deny)
        if denied_by:
            violations.append((f, "matches deny rule '{}'".format(denied_by)))
            continue
        if allow and not matches_any(f, allow):
            violations.append((f, "outside allow list {}".format(allow)))

    co_text = load_codeowners_text(repo, args.codeowners, args.codeowners_ref)
    co_map = resolve_codeowners(files, parse_codeowners(co_text)) if co_text else {}

    print("[path-guard] Checking {} file(s) for {}".format(len(files), label))
    for f in files:
        owners = co_map.get(f)
        suffix = "  [CODEOWNERS: {}]".format(", ".join(owners)) if owners else ""
        print("  - {}{}".format(f, suffix))

    if co_map:
        required_owners = sorted({o for owners in co_map.values() for o in owners})
        print(
            "[CODEOWNERS] PR would require approval from: {}".format(
                ", ".join(required_owners)
            )
        )
    else:
        print("[CODEOWNERS] No protected owner triggered.")

    if violations:
        print("[path-guard] FAIL ({} violation(s)):".format(len(violations)))
        for f, reason in violations:
            print("  x {} -> {}".format(f, reason))
        return 1

    print("[path-guard] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
