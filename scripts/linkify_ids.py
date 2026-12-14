#!/usr/bin/env python3
"""Turn bare team codes in a Markdown report into clickable links.

Uses an id_links.yaml map (e.g. product repo docs/id_links.yaml).
Skips fenced code blocks, existing Markdown links, inline code, URLs and <a> tags.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[1]


def load_links(path: Path) -> dict[str, str]:
    if yaml is None:
        sys.exit("PyYAML required")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    links = data.get("links") if isinstance(data, dict) and isinstance(data.get("links"), dict) else data
    if not isinstance(links, dict):
        sys.exit(f"invalid link map: {path}")
    return {str(k): str(v) for k, v in links.items()}


def linkify(text: str, links: dict[str, str]) -> str:
    tokens = sorted(links, key=len, reverse=True)
    pattern = re.compile(
        r"(?<![A-Za-z0-9_-])(" + "|".join(re.escape(t) for t in tokens) + r")(?![A-Za-z0-9_-])"
    )
    out: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            out.append(line)
            continue

        masks: list[str] = []

        def mask(m: re.Match) -> str:
            masks.append(m.group(0))
            return f"\x00M{len(masks) - 1}\x00"

        line2 = re.sub(r"\[[^\]]*\]\([^)]*\)", mask, line)
        line2 = re.sub(r"`[^`]*`", mask, line2)
        line2 = re.sub(r"https?://[^\s)]+", mask, line2)
        line2 = re.sub(r"<a\s[^>]*>.*?</a>", mask, line2, flags=re.IGNORECASE)
        line2 = pattern.sub(lambda m: f"[{m.group(1)}]({links[m.group(1)]})", line2)
        for i, value in enumerate(masks):
            line2 = line2.replace(f"\x00M{i}\x00", value)
        out.append(line2)
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", help="Markdown report path")
    parser.add_argument(
        "--map",
        default=str(ROOT.parent / "qt-snapshot-recorder" / "docs" / "id_links.yaml"),
        help="id_links.yaml",
    )
    parser.add_argument("--in-place", action="store_true")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    report = Path(args.report)
    map_path = Path(args.map)
    if not report.exists():
        sys.exit(f"report not found: {report}")
    if not map_path.exists():
        sys.exit(f"link map not found: {map_path}")
    links = load_links(map_path)
    result = linkify(report.read_text(encoding="utf-8"), links)
    if args.in_place:
        report.write_text(result, encoding="utf-8")
        print(f"linkified: {report} ({len(links)} ids)")
    elif args.out:
        Path(args.out).write_text(result, encoding="utf-8")
        print(f"wrote: {args.out}")
    else:
        print(result, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
