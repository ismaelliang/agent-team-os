#!/usr/bin/env python3
"""Gate helper: run a command under the isolated gate venv with PYTHONPATH removed.

Usage: python run_in_venv.py <cwd> <arg> [<arg> ...]

The first argument is the working directory; the remaining arguments are passed
to /tmp/t002-gate-venv/bin/python. The helper prints the effective command, cwd,
PYTHONPATH state, exit code and the exact stdout/stderr for the gate report.
"""

from __future__ import annotations

import os
import subprocess
import sys

VENV_PYTHON = "/tmp/t002-gate-venv/bin/python"


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: run_in_venv.py <cwd> <arg> [<arg> ...]", file=sys.stderr)
        return 64
    cwd = sys.argv[1]
    child_argv = [VENV_PYTHON, *sys.argv[2:]]
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    completed = subprocess.run(
        child_argv,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    print(f"COMMAND: {' '.join(child_argv)}")
    print(f"CWD: {cwd}")
    print(f"PYTHONPATH: {env.get('PYTHONPATH', '<unset>')}")
    print(f"EXIT_CODE: {completed.returncode}")
    for stream_name, stream_value in (
        ("STDOUT", completed.stdout),
        ("STDERR", completed.stderr),
    ):
        print(f"{stream_name}_BEGIN")
        sys.stdout.write(stream_value)
        if stream_value and not stream_value.endswith("\n"):
            sys.stdout.write("\n")
        print(f"{stream_name}_END")
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
