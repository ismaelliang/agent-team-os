#!/usr/bin/env python3
"""Run one Agent Team role as a real headless Claude Code session.

The runner compiles the role's context (profile + charter/protocol + task card +
board + knowledge + recent reports), starts `claude -p` with the role's tool and
permission policy, records the run, and optionally posts a team message.

Examples:
  # dry run: show the command and context size, do not call the model
  python scripts/run_agent.py --role planner --task T-001 \
      --instruction "Produce SPEC/ADR/PLAN-001"

  # live run
  python scripts/run_agent.py --role planner --task T-001 \
      --instruction "Produce SPEC/ADR/PLAN-001" --live

  # post the result as a PLAN message requiring leader approval
  python scripts/run_agent.py --role planner --task T-001 \
      --instruction "..." --live --post-type PLAN --artifact reports/PLAN-001.md --approval
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEAMCTL = ROOT / "scripts" / "teamctl.py"
RUNS = ROOT / "runs"

# default message type per role
DEFAULT_POST_TYPE = {
    "planner": "PLAN",
    "developer": "PROGRESS",
    "reviewer": "REVIEW",
    "gatekeeper": "GATE",
    "reporter": "PROGRESS",
}
DEFAULT_RECIPIENTS = {
    "planner": "leader,me",
    "developer": "reviewer,me",
    "reviewer": "developer,me",
    "gatekeeper": "me",
    "reporter": "leader,me",
}


def load_profile(role: str) -> dict:
    try:
        import yaml
    except ImportError:
        sys.exit("PyYAML required: use the qt2026 conda env or pip install pyyaml")
    path = ROOT / "agents" / role / "profile.yaml"
    if not path.exists():
        sys.exit(f"unknown role: {role}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def compile_brief(role: str, task: str) -> str:
    proc = subprocess.run(
        [sys.executable, str(TEAMCTL), "brief", "--role", role, "--task", task],
        cwd=str(ROOT),
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        sys.exit(f"brief failed:\n{proc.stderr}\n{proc.stdout}")
    return proc.stdout


def parse_claude_json(stdout: str) -> dict | None:
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    return None


def build_system_prompt(brief: str, role: str, task: str, instruction: str) -> str:
    return f"""{brief}

## Current assignment

Role: {role}
Task: {task}

{instruction}

## Output contract

- Work only inside the paths allowed by your role profile.
- Use Read/Write/Edit tools for files; do not use shell `cat` to write files.
- Do not commit or push unless the assignment explicitly asks for it.
- Every claim of completion must be backed by a file path or command output.
- At the end, output a concise summary with:
  1. files written (path + one-line purpose),
  2. key decisions / assumptions,
  3. open questions that need a human decision,
  4. evidence (commands run, if any).
- Write in Chinese; keep code, commands, logs, and file names in English.
"""


def build_command(
    role: str,
    profile: dict,
    system_prompt: str,
    user_prompt: str,
    team_root: Path,
    product_root: Path,
    workdir_override: str | None = None,
) -> tuple[list[str], Path]:
    if workdir_override:
        workdir = Path(workdir_override).resolve()
        add_dir = team_root
    else:
        workdir_rel = profile.get("workdir", ".")
        workdir = (ROOT / workdir_rel).resolve() if not Path(workdir_rel).is_absolute() else Path(workdir_rel)
        if workdir_rel in (".", "agent-team"):
            workdir = ROOT
            add_dir = product_root
        else:
            add_dir = team_root

    allowed = profile.get("allowed_tools") or []
    cmd = [
        "claude",
        "-p",
        user_prompt,
        "--append-system-prompt",
        system_prompt,
        "--output-format",
        "json",
        "--permission-mode",
        str(profile.get("permission_mode", "acceptEdits")),
        "--add-dir",
        str(add_dir),
    ]
    if allowed:
        cmd += ["--allowedTools", ",".join(allowed)]
    return cmd, workdir


def post_message(
    role: str,
    task: str,
    msg_type: str,
    artifact: str | None,
    body: str,
    approval: bool,
    recipients: str | None,
) -> None:
    cmd = [
        sys.executable,
        str(TEAMCTL),
        "post",
        "--from",
        role,
        "--to",
        recipients or DEFAULT_RECIPIENTS.get(role, "me"),
        "--type",
        msg_type,
        "--task",
        task,
        "--body",
        body,
    ]
    if artifact:
        cmd += ["--artifact", artifact]
    if approval:
        cmd += ["--approval"]
    subprocess.run(cmd, cwd=str(ROOT), check=False)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--instruction", required=True)
    parser.add_argument("--live", action="store_true", help="actually call the model")
    parser.add_argument("--workdir", default=None, help="override cwd (e.g. a git worktree)")
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--post-type", default=None)
    parser.add_argument("--artifact", default=None)
    parser.add_argument("--approval", action="store_true")
    parser.add_argument("--recipients", default=None)
    parser.add_argument("--no-post", action="store_true")
    args = parser.parse_args()

    profile = load_profile(args.role)
    brief = compile_brief(args.role, args.task)
    system_prompt = build_system_prompt(brief, args.role, args.task, args.instruction)
    user_prompt = (
        f"Complete the assigned task now. Follow your role profile and output contract.\n\n"
        f"Assignment:\n{args.instruction}"
    )

    product_root = (ROOT.parent / "qt-snapshot-recorder").resolve()
    cmd, workdir = build_command(
        args.role,
        profile,
        system_prompt,
        user_prompt,
        ROOT,
        product_root,
        workdir_override=args.workdir,
    )

    RUNS.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_path = RUNS / f"{ts}-{args.role}-{args.task}.json"

    print(f"role:       {args.role}")
    print(f"task:       {args.task}")
    print(f"workdir:    {workdir}")
    print(f"brief:      {len(brief)} chars / ~{len(brief)//3} tokens (rough)")
    print(f"permission: {profile.get('permission_mode')}")
    print(f"tools:      {', '.join(profile.get('allowed_tools') or [])}")
    print(f"run file:   {run_path}")

    if not args.live:
        print("\nDRY RUN. Command preview:\n")
        print(" ".join(cmd[:2]))
        print("--append-system-prompt <brief + assignment>")
        for item in cmd[4:]:
            if item == system_prompt:
                continue
            print(item)
        print(f"\nWould run in: {workdir}")
        return 0

    started = time.time()
    proc = subprocess.run(
        cmd,
        cwd=str(workdir),
        text=True,
        capture_output=True,
        timeout=args.timeout,
        env=os.environ.copy(),
    )
    elapsed = time.time() - started
    parsed = parse_claude_json(proc.stdout)

    record = {
        "ts": ts,
        "role": args.role,
        "task": args.task,
        "workdir": str(workdir),
        "elapsed_s": round(elapsed, 2),
        "returncode": proc.returncode,
        "command": cmd[:3] + ["--append-system-prompt", "<brief>"] + cmd[5:],
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "result": parsed,
    }
    run_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    if parsed:
        print("\n=== RESULT ===")
        print(parsed.get("result", ""))
        print("\n=== META ===")
        print(f"session_id:  {parsed.get('session_id')}")
        print(f"cost_usd:    {parsed.get('total_cost_usd')}")
        print(f"duration_ms: {parsed.get('duration_ms')}")
        denials = parsed.get("permission_denials") or []
        print(f"denials:     {len(denials)}")
        for d in denials[:5]:
            print(f"  - {d}")
    else:
        print("\n=== RAW STDOUT (no JSON parsed) ===")
        print(proc.stdout[-4000:])
        print("\n=== STDERR ===")
        print(proc.stderr[-2000:])

    if not args.no_post:
        msg_type = args.post_type or DEFAULT_POST_TYPE.get(args.role, "NOTE")
        summary = ""
        if parsed:
            summary = (parsed.get("result") or "").strip()
        if not summary:
            summary = f"{args.role} run finished; see {run_path.name}"
        body = summary[:800]
        post_message(
            args.role,
            args.task,
            msg_type,
            args.artifact,
            body,
            args.approval,
            args.recipients,
        )

    return 0 if proc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
