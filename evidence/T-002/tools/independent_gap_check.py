#!/usr/bin/env python3
"""Independent 500ms grid gap check for the T-002 fixture (stdlib only).

This helper deliberately does NOT import qt_snapshot_recorder. It parses the
raw JSONL fixture and re-computes the morning-break exclusion and the known
gap, so the gate does not rely solely on the code under test.
"""

from __future__ import annotations

import calendar
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIXTURE = Path("/tmp/t002-gate/tests/fixtures/au_500ms.jsonl")
STEP_NS = 500_000_000
EXCHANGE_TZ = timezone(timedelta(hours=8))
PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})\.(\d{9})\+08:00$")

WINDOWS = [
    ("2026-12-14T10:14:59.000000000+08:00", "2026-12-14T10:15:00.000000000+08:00"),
    ("2026-12-14T10:30:00.000000000+08:00", "2026-12-14T10:30:03.500000000+08:00"),
    ("2026-12-14T13:30:00.000000000+08:00", "2026-12-14T13:30:06.500000000+08:00"),
]
EXPECTED_GAPS = [
    (
        "2026-12-14T10:30:01.500000000+08:00",
        "2026-12-14T10:30:02.500000000+08:00",
        2,
    )
]


def parse_ns(text: str) -> int:
    match = PATTERN.match(text)
    if match is None:
        raise SystemExit(f"unexpected exchange_dt: {text!r}")
    day, clock, frac = match.groups()
    naive = datetime.strptime(f"{day} {clock}", "%Y-%m-%d %H:%M:%S")
    return (calendar.timegm(naive.timetuple()) - 8 * 3600) * 1_000_000_000 + int(frac)


def format_ns(epoch_ns: int) -> str:
    seconds, frac_ns = divmod(epoch_ns, 1_000_000_000)
    moment = datetime.fromtimestamp(seconds, tz=EXCHANGE_TZ)
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + f".{frac_ns:09d}+08:00"


def main() -> int:
    records = [
        json.loads(line)
        for line in FIXTURE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    seqs = [record["seq"] for record in records]
    times = sorted(parse_ns(record["exchange_dt"]) for record in records)

    if len(records) != 20:
        raise SystemExit(f"INDEPENDENT CHECK FAILED: {len(records)} records, expected 20")
    if seqs != list(range(1, 21)):
        raise SystemExit(f"INDEPENDENT CHECK FAILED: seq not 1..20: {seqs}")

    break_start = parse_ns("2026-12-14T10:15:00.000000000+08:00")
    break_end = parse_ns("2026-12-14T10:30:00.000000000+08:00")
    in_break = [t for t in times if break_start <= t < break_end]
    if in_break:
        raise SystemExit(
            "INDEPENDENT CHECK FAILED: fixture has records inside 10:15-10:30 break"
        )

    covered_all = {point - point % STEP_NS for point in times}
    gaps: list[tuple[int, int]] = []
    for start_text, end_text in WINDOWS:
        start, end = parse_ns(start_text), parse_ns(end_text)
        covered = {point for point in covered_all if start <= point < end}
        run_start: int | None = None
        last_missing: int | None = None
        point = start
        while point < end:
            if point in covered:
                if run_start is not None and last_missing is not None:
                    gaps.append((run_start, last_missing + STEP_NS))
                    run_start = None
                    last_missing = None
            else:
                if run_start is None:
                    run_start = point
                last_missing = point
            point += STEP_NS
        if run_start is not None and last_missing is not None:
            gaps.append((run_start, last_missing + STEP_NS))

    computed = [
        (format_ns(start), format_ns(end), (end - start) // STEP_NS)
        for start, end in gaps
    ]
    print(
        json.dumps(
            {
                "fixture": str(FIXTURE),
                "records": len(records),
                "seq_range": [seqs[0], seqs[-1]],
                "records_inside_morning_break": len(in_break),
                "windows": WINDOWS,
                "gap_count": len(computed),
                "gaps": [
                    {"start": start, "end": end, "missing_points": missing}
                    for start, end, missing in computed
                ],
            },
            indent=2,
        )
    )
    if computed != EXPECTED_GAPS:
        print(
            f"INDEPENDENT CHECK FAILED: expected {EXPECTED_GAPS}, computed {computed}",
            file=__import__("sys").stderr,
        )
        return 1
    print("INDEPENDENT CHECK: PASS (20 records, 0 records in break, 1 known gap of 2 points)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
