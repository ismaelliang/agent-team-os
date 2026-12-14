#!/usr/bin/env python3
"""Local team bus + context brief compiler.

This is the "local transport" of the Agent Team Bridge. It exercises the same
message envelope, approval rules, and context compilation that the Feishu
bridge uses, without requiring Feishu credentials.

Examples:
  python scripts/teamctl.py post --from planner --to leader,me --type PLAN \
      --task T-001 --artifact reports/PLAN-001.md \
      --body "Plan v1 ready for approval" --approval
  python scripts/teamctl.py pending
  python scripts/teamctl.py approve --msg-id M-xxxx --by leader \
      --decision approve --note "OK for milestone 1" --task T-001
  python scripts/teamctl.py brief --role developer --task T-001
  python scripts/teamctl.py inbox --role developer
  python scripts/teamctl.py board
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCT_ROOT = (ROOT.parent / "qt-snapshot-recorder").resolve()
PRODUCT_DOCS = PRODUCT_ROOT / "docs"
BUS_DIR = ROOT / "bus"
MESSAGES = BUS_DIR / "messages.jsonl"
APPROVALS = BUS_DIR / "approvals.jsonl"
HUMANS = {"me", "leader"}


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def append_jsonl(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def load_yaml(path: Path) -> dict:
    try:
        import yaml
    except ImportError:
        sys.exit("PyYAML required: use the qt2026 conda env or pip install pyyaml")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def find_task(task_id: str) -> Path | None:
    for base in (PRODUCT_DOCS / "tasks", ROOT / "tasks"):
        matches = sorted(base.glob(f"{task_id}*.md"))
        if matches:
            return matches[0]
    return None


def latest_reports(task_id: str, limit: int = 4) -> list[Path]:
    files: list[Path] = []
    for base in (PRODUCT_DOCS / "plans", PRODUCT_DOCS / "reports", ROOT / "reports"):
        if base.exists():
            files += list(base.glob(f"*{task_id}*.md"))
    files = sorted(files, key=lambda p: p.stat().st_mtime)
    return files[-limit:]


def cmd_post(args: argparse.Namespace) -> int:
    msg = {
        "id": f"M-{uuid.uuid4().hex[:8]}",
        "ts": now_iso(),
        "sender": args.sender,
        "recipients": [x.strip() for x in args.to.split(",") if x.strip()],
        "type": args.type.upper(),
        "task": args.task,
        "commit": args.commit,
        "artifact": args.artifact,
        "body": args.body,
        "approval_required": bool(args.approval),
    }
    append_jsonl(MESSAGES, msg)
    print(json.dumps(msg, ensure_ascii=False, indent=2))
    return 0


def cmd_pending(args: argparse.Namespace) -> int:
    approvals = {a["msg_id"] for a in read_jsonl(APPROVALS)}
    pending = [
        m
        for m in read_jsonl(MESSAGES)
        if m.get("approval_required") and m["id"] not in approvals
    ]
    if not pending:
        print("no pending approvals")
        return 0
    for m in pending:
        print(
            f"{m['id']}  {m['ts']}  {m['sender']} -> {','.join(m['recipients'])}  "
            f"{m['type']} {m.get('task') or ''}"
        )
        print(f"  artifact: {m.get('artifact')}")
        print(f"  body: {m['body']}")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    if args.by not in HUMANS:
        sys.exit(f"only humans can approve: {sorted(HUMANS)}")
    rec = {
        "ts": now_iso(),
        "msg_id": args.msg_id,
        "by": args.by,
        "decision": args.decision,
        "note": args.note,
        "task": args.task,
    }
    append_jsonl(APPROVALS, rec)
    append_jsonl(
        MESSAGES,
        {
            "id": f"M-{uuid.uuid4().hex[:8]}",
            "ts": rec["ts"],
            "sender": args.by,
            "recipients": ["team"],
            "type": "APPROVAL",
            "task": args.task,
            "commit": None,
            "artifact": None,
            "body": f"{args.decision}: {args.note}",
            "approval_required": False,
        },
    )
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0


def cmd_brief(args: argparse.Namespace) -> int:
    profile_dir = ROOT / "agents" / args.role
    if not profile_dir.exists():
        sys.exit(f"unknown role: {args.role}")
    profile = load_yaml(profile_dir / "profile.yaml")
    parts = [
        f"# BRIEF: {args.role} / {args.task}",
        "",
        "## Profile",
        json.dumps(profile, ensure_ascii=False, indent=2),
        "",
    ]
    for name in ("IDENTITY.md", "SOUL.md", "AGENTS.md", "TOOLS.md", "USER.md"):
        p = profile_dir / name
        if p.exists():
            parts += [f"## {name}", p.read_text(encoding="utf-8").strip(), ""]
    for rel in ("CHARTER.md", "PROTOCOL.md"):
        p = ROOT / rel
        if p.exists():
            parts += [f"## {rel}", p.read_text(encoding="utf-8").strip(), ""]
    task = find_task(args.task)
    if task:
        parts += [f"## Task card: {task.name}", task.read_text(encoding="utf-8").strip(), ""]
    board = ROOT / "BOARD.md"
    if board.exists():
        parts += ["## BOARD.md", board.read_text(encoding="utf-8").strip(), ""]
    knowledge = PRODUCT_DOCS / "KNOWLEDGE.md"
    if not knowledge.exists():
        knowledge = ROOT / "KNOWLEDGE.md"
    if knowledge.exists():
        parts += ["## KNOWLEDGE.md", knowledge.read_text(encoding="utf-8").strip(), ""]
    risks = PRODUCT_DOCS / "RISKS.md"
    if not risks.exists():
        risks = ROOT / "RISKS.md"
    if risks.exists():
        parts += ["## RISKS.md", risks.read_text(encoding="utf-8").strip(), ""]
    for report in latest_reports(args.task):
        parts += [
            f"## Report: {report.name}",
            report.read_text(encoding="utf-8").strip(),
            "",
        ]
    print("\n".join(parts))
    return 0


def cmd_inbox(args: argparse.Namespace) -> int:
    msgs = [
        m
        for m in read_jsonl(MESSAGES)
        if args.role in m.get("recipients", []) or "team" in m.get("recipients", [])
    ]
    for m in msgs[-args.limit :]:
        print(
            f"{m['id']}  {m['ts']}  {m['sender']} -> {','.join(m['recipients'])}  "
            f"{m['type']} {m.get('task') or ''}"
        )
        print(f"  {m['body']}")
    return 0


def cmd_board(args: argparse.Namespace) -> int:
    print((ROOT / "BOARD.md").read_text(encoding="utf-8"))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Agent Team local bus")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("post")
    p.add_argument("--from", dest="sender", required=True)
    p.add_argument("--to", required=True)
    p.add_argument("--type", required=True)
    p.add_argument("--task")
    p.add_argument("--commit")
    p.add_argument("--artifact")
    p.add_argument("--body", required=True)
    p.add_argument("--approval", action="store_true")
    p.set_defaults(func=cmd_post)

    p = sub.add_parser("pending")
    p.set_defaults(func=cmd_pending)

    p = sub.add_parser("approve")
    p.add_argument("--msg-id", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--decision", choices=["approve", "reject", "changes"], required=True)
    p.add_argument("--note", default="")
    p.add_argument("--task")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("brief")
    p.add_argument("--role", required=True)
    p.add_argument("--task", required=True)
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("inbox")
    p.add_argument("--role", required=True)
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_inbox)

    p = sub.add_parser("board")
    p.set_defaults(func=cmd_board)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
