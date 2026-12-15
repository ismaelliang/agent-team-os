#!/usr/bin/env python3
"""Deterministic view model builder (PLAN-VIEW-001 S1).

Pure/read-only:
  - reads project config + facts JSON + local docs (no network, no env, no writes)
  - parses task cards / INDEX / PLAN / ADR / GATE / REVIEW / evidence / RISKS
  - maps PRs/releases to tasks/plans and derives lifecycle/conflicts/missing
  - validates local sources + INDEX anchors
  - returns a deterministic dict conforming to schema_version "view.v1"

Public API:
  build_view_model(project, facts, *, product_root=None, team_root=None,
                   check_links=True, facts_path=None, facts_replay=False) -> dict
  validate_view_model(view) -> list[str]
  serialize_view_model(view) -> str
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = "view.v1"
TITLE_MAX = 40


class PlatformUnavailableError(RuntimeError):
    """Raised when platform facts are missing/unusable (fail closed, PLAN §3.5/§6.4)."""

NODE_KINDS = {
    "project",
    "goal",
    "milestone",
    "task",
    "slice",
    "module",
    "acceptance",
    "evidence",
    "review",
    "gate",
    "decision",
    "risk",
    "knowledge",
    "pr",
    "release",
    "commit",
    "group",
    "unknown",
}
LIFECYCLES = ("planning", "ready", "doing", "review", "gate", "done", "blocked", "unknown")
PROVENANCES = ("fact", "doc", "derived", "llm")
SOURCE_TYPES = ("doc", "github_pr", "github_release", "git_commit", "test", "evidence", "url")
GATE_VERDICTS = ("pass", "fail")
REVIEW_VERDICTS = ("blocked", "pass-with-issues", "no-blocking-issues")

DEFAULT_VIEW_CONFIG: dict[str, dict[str, Any]] = {
    "product": {
        "goal_files": ["docs/INDEX.md", "docs/plans/PLAN-001.md", "docs/SPEC.md"],
        "task_globs": ["docs/tasks/T-*.md"],
        "plan_globs": ["docs/plans/PLAN-*.md"],
        "review_globs": ["docs/reviews/REVIEW-*.md"],
        "gate_globs": ["docs/reports/GATE-*.md"],
        "evidence_globs": ["docs/evidence/*/*"],
        "risk_files": ["docs/RISKS.md"],
        "knowledge_files": ["docs/KNOWLEDGE.md"],
        "max_fanout": 10,
    },
    "meta": {
        "position_from": "README.md",
        "goal_files": ["README.md", "CHARTER.md", "INDEX.md"],
        "task_globs": [],
        "plan_globs": ["docs/plans/PLAN-*.md"],
        "adr_globs": ["docs/adr/ADR-*.md"],
        "evidence_globs": ["evidence/*/*"],
        "gate_globs": ["reports/GATE-*.md"],
        "review_globs": ["reviews/REVIEW-*.md"],
        "max_fanout": 10,
    },
}

NODE_FIELDS = {
    "id",
    "kind",
    "title",
    "lifecycle",
    "status",
    "parent_id",
    "children",
    "order",
    "position",
    "depends_on",
    "sources",
    "provenance",
    "conflicts",
    "missing",
    "blockers",
    "as_of",
    "head",
}
SOURCE_FIELDS = {"type", "label", "path", "anchor", "url", "exists", "repo", "sha", "meta"}

# ---------------------------------------------------------------------------
# text / markdown helpers
# ---------------------------------------------------------------------------


def clean_phrase(text: Any) -> str:
    if text is None:
        return ""
    s = str(text)
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = s.replace("**", "").replace("__", "")
    s = re.sub(r"^\s*(?:[-*+]|\d+[.)、])\s+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip("*_` ")
    return s


def truncate_title(text: Any, limit: int = TITLE_MAX) -> str:
    s = clean_phrase(text)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        s = "?"
    if len(s) <= limit:
        return s
    return s[: max(1, limit - 1)].rstrip() + "…"


def cut_first_clause(text: str) -> str:
    s = clean_phrase(text)
    s = re.sub(r"^\s*\d+[.)、]\s*", "", s)
    positions = [i for i in (s.find(ch) for ch in "：:；;。") if i >= 0]
    if positions:
        head = s[: min(positions)].strip()
        if head:
            return head
    return s.strip()


def short_sha(sha: Any) -> str | None:
    if not sha:
        return None
    s = str(sha)
    return s[:7]


def heading_slug(text: str) -> str:
    s = re.sub(r"`([^`]*)`", r"\1", text)
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = s.replace("**", "").replace("__", "")
    s = s.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s, flags=re.UNICODE)
    s = s.replace("_", "-")
    s = re.sub(r"\s+", "-", s.strip())
    s = re.sub(r"-+", "-", s)
    return s.strip("-")


def extract_anchor_ids(text: str) -> set[str]:
    return set(re.findall(r"<a\s+[^>]*\b(?:id|name)\s*=\s*[\"']([^\"']+)[\"']", text, re.I))


def anchor_exists(text: str, anchor: str) -> bool:
    if not anchor:
        return True
    if anchor in extract_anchor_ids(text):
        return True
    slugs = {
        heading_slug(m.group(2))
        for line in text.splitlines()
        if (m := re.match(r"^(#{1,6})\s+(.*)$", line))
    }
    return anchor.lower() in slugs


def read_text(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return None


def find_sections(text: str, level: int) -> list[tuple[str, str]]:
    """Return [(heading, body)] for headings at exactly `level` (fence aware)."""
    out: list[tuple[str, str]] = []
    cur_title: str | None = None
    cur_lines: list[str] = []
    in_fence = False

    def flush() -> None:
        nonlocal cur_title, cur_lines
        if cur_title is not None:
            out.append((cur_title, "\n".join(cur_lines)))
        cur_title = None
        cur_lines = []

    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            lvl = len(m.group(1))
            if lvl <= level:
                flush()
                if lvl == level:
                    cur_title = m.group(2).strip()
                    cur_lines = []
                continue
        if cur_title is not None:
            cur_lines.append(line)
    flush()
    return out


def split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def parse_markdown_tables(text: str) -> list[dict[str, Any]]:
    lines = text.splitlines()
    tables: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if (
            line.strip().startswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\s*\|?[\s:|-]+\|?\s*$", lines[i + 1])
            and "-" in lines[i + 1]
        ):
            header = split_table_row(line)
            rows: list[list[str]] = []
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                cells = split_table_row(lines[j])
                if cells:
                    rows.append(cells)
                j += 1
            tables.append({"header": header, "rows": rows})
            i = j
        else:
            i += 1
    return tables


def parse_header_fields(text: str) -> dict[str, str]:
    head_lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            break
        head_lines.append(line)
    fields: dict[str, str] = {}
    for line in head_lines:
        m = re.match(
            r"^\s*[-*]?\s*\*{0,2}([A-Za-z][A-Za-z0-9 _-]*|[一-鿿]+)\*{0,2}\s*[:：]\s*(.+)$",
            line,
        )
        if m:
            key = m.group(1).strip().lower().replace(" ", "-")
            fields.setdefault(key, m.group(2).strip())
    return fields


def parse_verdict(text: str, allowed: tuple[str, ...]) -> str | None:
    if not text:
        return None
    alt = "|".join(re.escape(x) for x in sorted(allowed, key=len, reverse=True))
    lines = text.splitlines()
    for line in lines:
        if re.search(r"结论|verdict", line, re.I):
            m = re.search(rf"(?:结论|verdict)\s*[:：]?\s*\**\s*`?({alt})`?", line, re.I)
            if m:
                return m.group(1).lower()
    for i, line in enumerate(lines):
        if re.match(r"^#{1,6}\s+", line) and re.search(r"结论|verdict|conclusion", line, re.I):
            for nxt in lines[i + 1 : i + 12]:
                if re.match(r"^#{1,6}\s+", nxt):
                    break
                m = re.search(rf"`({alt})`", nxt, re.I)
                if not m:
                    m = re.search(rf"(?<![A-Za-z0-9-])({alt})(?![A-Za-z0-9-])", nxt, re.I)
                if m:
                    return m.group(1).lower()
    for line in lines:
        m = re.fullmatch(rf"\s*`?({alt})`?\s*", line, re.I)
        if m:
            return m.group(1).lower()
    return None


def _parse_acceptance_result_token(cell: str) -> str | None:
    s = clean_phrase(cell).strip("`* ")
    m = re.match(r"^(?:✅|✔|✓)?\s*(pass|fail)(?![A-Za-z0-9-])", s, re.I)
    if not m:
        return None
    return m.group(1).lower()


def parse_gate_item_results(text: str) -> dict[int, str]:
    """Parse explicit per-acceptance results from a GATE report (M2).

    Only explicit results count:
      - table rows whose first cell is exactly `A<n>` and a result cell is `pass`/`fail`;
      - explicit lines like `通过 A1/A2/A3` / `未通过 A4` / `A4 失败`.
    Mere mentions of `A<n>` in prose (e.g. limitation notes) are ignored.
    """
    results: dict[int, str] = {}

    def ids_from(seq: str) -> list[int]:
        return [int(x) for x in re.findall(r"(?<![A-Za-z0-9])A(\d+)(?![0-9])", seq)]

    # 1) explicit result lines (summary prose / bullets); skip markdown table rows.
    id_list = r"(A\d+(?:\s*[/、,，和及]\s*A\d+)*)"
    for line in text.splitlines():
        if line.strip().startswith("|"):
            continue
        for m in re.finditer(rf"(?:未通过|不通过|没有通过|无法通过)\s*[：:]?\s*{id_list}", line):
            for num in ids_from(m.group(1)):
                results[num] = "fail"
        for m in re.finditer(rf"(?<!未)(?<!不)(?<!没有)(?<!无法)(?<!有)通过\s*[：:]?\s*{id_list}", line):
            for num in ids_from(m.group(1)):
                results.setdefault(num, "pass")
        for m in re.finditer(rf"{id_list}\s*(?:未通过|不通过|失败|fail(?:ed)?)\b", line, re.I):
            for num in ids_from(m.group(1)):
                results[num] = "fail"

    # 2) markdown tables are authoritative for per-item verdicts.
    for table in parse_markdown_tables(text):
        header = [clean_phrase(h).lower() for h in table["header"]]
        result_idx = next(
            (
                i
                for i, h in enumerate(header)
                if any(k in h for k in ("结果", "result", "status", "verdict", "判定"))
            ),
            None,
        )
        for row in table["rows"]:
            if not row:
                continue
            first = clean_phrase(row[0]).strip("`* ")
            m = re.fullmatch(r"A(\d+)", first)
            if not m:
                continue
            num = int(m.group(1))
            status: str | None = None
            if result_idx is not None and result_idx < len(row):
                status = _parse_acceptance_result_token(row[result_idx])
            if status is None:
                for cell in row[1:]:
                    status = _parse_acceptance_result_token(cell)
                    if status:
                        break
            if status:
                results[num] = status
    return results


def normalize_doc_status(raw: str | None) -> str | None:
    if not raw:
        return None
    s = clean_phrase(raw).lower()
    s = re.sub(r"[（(].*?[）)]", "", s).strip()
    aliases = {
        "planning": "planning",
        "plan": "planning",
        "draft": "planning",
        "proposed": "planning",
        "ready": "ready",
        "doing": "doing",
        "in progress": "doing",
        "in_progress": "doing",
        "active": "doing",
        "review": "review",
        "in review": "review",
        "gate": "gate",
        "done": "done",
        "complete": "done",
        "completed": "done",
        "released": "done",
        "blocked": "blocked",
    }
    if s in aliases:
        return aliases[s]
    for key, value in aliases.items():
        if re.search(rf"(?<![a-z]){re.escape(key)}(?![a-z])", s):
            return value
    if "待 leader 批准" in s or "待人批准" in s or "待批" in s:
        return "planning"
    return None


def parse_meta_status(raw: str | None) -> tuple[str, str]:
    """Return (doc_stage, label) for meta PLAN header.

    doc_stage is one of: proposed | approved | planning | unknown.
    """
    if not raw:
        return "unknown", "unknown"
    s = clean_phrase(raw)
    low = s.lower()
    proposed = any(k in low for k in ("proposed", "draft", "待", "proposal", "tbd"))
    approved = bool(re.search(r"(?<![a-z])(approved|accepted)(?![a-z])", low)) or "已批准" in s or "已接受" in s
    if proposed:
        return "proposed", "proposed"
    if approved:
        return "approved", "approved"
    norm = normalize_doc_status(raw)
    if norm == "planning":
        return "proposed", "proposed"
    return "unknown", s or "unknown"


def slice_key_sort(key: str) -> tuple[int, str]:
    """Sort slice keys like '1', '4a', '4b' (PLAN §3.3; suffix support per Q3)."""
    m = re.match(r"^(\d+)([a-z]?)$", str(key))
    if not m:
        return (10**9, str(key))
    return (int(m.group(1)), m.group(2))


def _dep_text_is_no_dependency(text: str) -> bool:
    """Return True for explicit no-slice-dependency text (PLAN §3.4)."""
    s = text.strip()
    if not s:
        return True
    if re.match(r"^(?:无|N/?A|none|-|—|–)(?:$|[\s（(])", s, re.I):
        return True
    if re.search(r"并行|本计划批准|无需|不依赖|无依赖", s):
        return True
    # Non-slice prerequisites such as "SPEC/ADR 批准；K-001/K-002" or "D1–D3 决定".
    if not re.search(r"(?<![A-Za-z0-9])S\d", s) and re.search(r"SPEC|ADR-|\bK-\d+|批准|D\d+", s):
        return True
    return False


def parse_slice_deps(raw: str | None, task_id: str) -> tuple[list[str], list[str]]:
    """Parse PLAN dependency cell into slice IDs.

    Returns (depends_on, missing). Unparseable non-empty cells are flagged with
    missing=["depends_on"] instead of silently returning []; explicit no-dependency
    wording ("无", "N/A", "-", "并行", "本计划批准", ...) is accepted without missing.
    """
    if raw is None:
        return [], []
    text = clean_phrase(raw)
    if not text:
        return [], []
    # Drop cross-plan references such as `PLAN-BRIDGE-001` S1+S2 (not this plan's slices).
    text2 = re.sub(
        r"\bPLAN-[A-Za-z]+-\d+\s*[/:]?\s*S\d+(?:\s*[+、,，]\s*S?\d+)*",
        " ",
        text,
        flags=re.I,
    )
    kept = []
    for part in re.split(r"[；;]", text2):
        if "并行" in part or part.strip().startswith("可与"):
            continue
        kept.append(part)
    body = "；".join(kept)
    deps: set[str] = set()

    def take_range(m: re.Match[str]) -> str:
        a, b = int(m.group(1)), int(m.group(3))
        if not m.group(2) and not m.group(4) and a <= b and b - a <= 50:
            for n in range(a, b + 1):
                deps.add(str(n))
            return " "
        return m.group(0)

    body = re.sub(
        r"(?<![A-Za-z0-9])S(\d+)([a-z]?)\s*(?:[–—~]|至|到|-)\s*S?(\d+)([a-z]?)?",
        take_range,
        body,
    )

    def take_token(m: re.Match[str]) -> str:
        deps.add(f"{m.group(1)}{m.group(2)}")
        return " "

    body = re.sub(r"(?<![A-Za-z0-9])S(\d+)([a-z]?)(?![A-Za-z0-9])", take_token, body)

    # Uncertainty markers mean we must not guess a dependency edge.
    if re.search(r"待定|视情况|待确认|未定|TBD|\?|？", text, re.I):
        return [], ["depends_on"]
    if not deps:
        if _dep_text_is_no_dependency(text):
            return [], []
        return [], ["depends_on"]
    missing: list[str] = []
    # Leftover slice-like tokens (typos/fullwidth forms) mean partial parse failure.
    if re.search(r"[SsＳｓ]\s*[0-9０-９]", body):
        missing.append("depends_on")
    ordered = sorted(deps, key=slice_key_sort)
    return [f"{task_id}/S{k}" for k in ordered], missing


def parse_index(text: str) -> dict[str, Any]:
    anchors = extract_anchor_ids(text)
    result: dict[str, Any] = {
        "anchors": anchors,
        "goal_bullets": {},
        "task_anchors": {},
        "slices": {},
        "decisions": {},
        "risks": [],
        "knowledge": [],
    }
    # task headings like: <a id="t-001"></a> then ## T-001 ...
    pending_anchor = ""
    for line in text.splitlines():
        am = re.search(r"<a\s+id=[\"']([^\"']+)[\"']", line)
        if am:
            pending_anchor = am.group(1)
        hm = re.match(r"^##\s+(T-\d+)\b", line)
        if hm:
            result["task_anchors"][hm.group(1)] = pending_anchor or hm.group(1).lower()
            pending_anchor = ""
    for title, body in find_sections(text, 2):
        if "项目目标" in title:
            for line in body.splitlines():
                m = re.match(r"^\s*[-*]\s*\*\*(T-\d+)\*\*\s*[:：]\s*(.+)$", line)
                if not m:
                    continue
                tid, desc = m.group(1), clean_phrase(m.group(2))
                pm = re.search(r"[（(]([^）)]+)[）)]", desc)
                descriptor = pm.group(1) if pm else desc
                descriptor = re.split(r"[；;]", descriptor)[0].strip()
                result["goal_bullets"][tid] = descriptor
        elif "Risks" in title or "风险" in title:
            pending = ""
            for line in body.splitlines():
                am = re.search(r"<a\s+id=[\"']([^\"']+)[\"']", line)
                if am:
                    pending = am.group(1)
                m = re.match(r"^\s*[-*]\s*\*\*(R-\d+)\*\*\s*(.*)$", line)
                if m:
                    raw_title = clean_phrase(m.group(2))
                    proposed = "（提议）" in raw_title or "(提议)" in raw_title
                    title_clean = re.sub(r"^[（(]提议[）)]\s*", "", raw_title)
                    result["risks"].append(
                        {
                            "id": m.group(1),
                            "title": title_clean,
                            "anchor": pending or m.group(1).lower(),
                            "proposed": proposed,
                        }
                    )
                    pending = ""
        elif "Knowledge" in title or "知识" in title:
            pending = ""
            for line in body.splitlines():
                am = re.search(r"<a\s+id=[\"']([^\"']+)[\"']", line)
                if am:
                    pending = am.group(1)
                m = re.match(r"^\s*[-*]\s*\*\*(K-\d+)\*\*\s*(.*)$", line)
                if m:
                    result["knowledge"].append(
                        {"id": m.group(1), "title": clean_phrase(m.group(2)), "anchor": pending or m.group(1).lower()}
                    )
                    pending = ""
    for title, body in find_sections(text, 3):
        m = re.search(r"Slices\s*[（(]\s*(T-\d+)\s*[）)]", title)
        if m:
            tid = m.group(1)
            pending = ""
            items = []
            for line in body.splitlines():
                am = re.search(r"<a\s+id=[\"']([^\"']+)[\"']", line)
                if am:
                    pending = am.group(1)
                bm = re.match(
                    r"^\s*[-*]\s*\*\*(T-\d+)/(S(\d+)([a-z]?))(?:\s+([^*]*?))?\*\*\s*(?:[—–-]\s*(.*))?$",
                    line,
                )
                if bm:
                    key = f"{bm.group(3)}{bm.group(4)}"
                    num = int(bm.group(3))
                    title_part = clean_phrase(bm.group(5) or bm.group(6) or f"S{key}")
                    items.append(
                        {
                            "task_id": tid,
                            "key": key,
                            "num": num,
                            "suffix": bm.group(4),
                            "id": f"{tid}/S{key}",
                            "title": title_part,
                            "anchor": pending or f"{tid.lower()}-s{key}",
                        }
                    )
                    pending = ""
            result["slices"][tid] = items
        dm = re.search(r"Decisions\s*[（(]\s*(T-\d+)", title)
        if dm:
            tid = dm.group(1)
            pending = ""
            items = []
            for line in body.splitlines():
                am = re.search(r"<a\s+id=[\"']([^\"']+)[\"']", line)
                if am:
                    pending = am.group(1)
                bm = re.match(
                    r"^\s*[-*]\s*\*\*(T-\d+)/(D(\d+))(?:\s+([^*]*?))?\*\*\s*(?:[—–-]\s*(.*))?$",
                    line,
                )
                if bm:
                    num = int(bm.group(3))
                    items.append(
                        {
                            "id": f"{tid}/D{num}",
                            "num": num,
                            "title": clean_phrase(bm.group(4) or bm.group(5) or f"D{num}"),
                            "desc": clean_phrase(bm.group(5) or ""),
                            "anchor": pending or f"{tid.lower()}-d{num}",
                            "source": "index",
                        }
                    )
                    pending = ""
            result["decisions"][tid] = items
    return result


def parse_acceptance_bullets(text: str) -> list[dict[str, Any]]:
    section_body: str | None = None
    for title, body in find_sections(text, 2):
        if re.search(r"acceptance|验收", title, re.I):
            section_body = body
            break
    body = section_body if section_body is not None else text
    items: dict[int, dict[str, Any]] = {}
    for line in body.splitlines():
        m = re.match(r"^\s*(?:[-*+]|\d+[.)])\s*\*\*A(\d+)([^*]*?)\*\*\s*(.*)$", line)
        if not m:
            continue
        num = int(m.group(1))
        if num in items:
            continue
        title_part = clean_phrase(m.group(2))
        desc = clean_phrase(m.group(3))
        items[num] = {
            "num": num,
            "id": f"A{num}",
            "title": truncate_title(title_part or desc or f"A{num}"),
            "text": desc or title_part,
        }
    return [items[n] for n in sorted(items)]


def parse_plan_acceptance_tables(text: str) -> list[dict[str, Any]]:
    items: dict[int, dict[str, Any]] = {}
    for table in parse_markdown_tables(text):
        for row in table["rows"]:
            if not row:
                continue
            cell = row[0].strip()
            m = re.match(r"^\*{0,2}A(\d+)\*{0,2}$", cell)
            if not m:
                continue
            num = int(m.group(1))
            if num in items:
                continue
            desc_cell = row[1] if len(row) > 1 else ""
            desc = clean_phrase(desc_cell)
            items[num] = {
                "num": num,
                "id": f"A{num}",
                "title": truncate_title(desc or f"A{num}"),
                "text": desc,
            }
    return [items[n] for n in sorted(items)]


def parse_plan_slices(text: str, task_id: str) -> list[dict[str, Any]]:
    """Parse slice rows like S1..S4a/S4b (stable ID `<task>/S<n>[a-z]?`, Q3)."""
    slices: dict[str, dict[str, Any]] = {}
    for table in parse_markdown_tables(text):
        header = [clean_phrase(h) for h in table["header"]]
        joined = " ".join(header).lower()
        if not any(k in joined for k in ("slice", "依赖", "owner", "reviewer", "gate", "内容", "主要文件")):
            continue
        if not any(
            re.match(r"^\*{0,2}S\d+[a-z]?(?![A-Za-z0-9])", (row[0] if row else "").strip())
            for row in table["rows"]
        ):
            continue
        dep_idx = None
        for idx, h in enumerate(header):
            if "依赖" in h or "depend" in h.lower():
                dep_idx = idx
                break
        for row in table["rows"]:
            if not row:
                continue
            raw = row[0].strip().strip("*").strip()
            m = re.match(r"^S(\d+)([a-z]?)(?![A-Za-z0-9])[\s:：\-—]*(.*)$", raw)
            if not m:
                continue
            key = f"{m.group(1)}{m.group(2)}"
            if key in slices:
                continue
            num = int(m.group(1))
            title = clean_phrase(m.group(3))
            if not title and len(row) > 1:
                title = clean_phrase(row[1])
            dep_raw = row[dep_idx] if dep_idx is not None and dep_idx < len(row) else None
            deps, dep_missing = parse_slice_deps(dep_raw, task_id)
            slices[key] = {
                "key": key,
                "num": num,
                "suffix": m.group(2),
                "slice_id": f"S{key}",
                "title": truncate_title(title or f"S{key}"),
                "depends_on": deps,
                "depends_missing": dep_missing,
                "dep_raw": dep_raw,
            }
    return [slices[k] for k in sorted(slices, key=slice_key_sort)]


def normalize_decision_id(raw_id: str, prefix: str) -> str:
    s = clean_phrase(raw_id)
    m = re.search(r"((?:[A-Za-z]+-\d+)/)?D(\d+)", s)
    if not m:
        return s
    num = m.group(2)
    if m.group(1):
        host = re.sub(r"^PLAN-", "", m.group(1).rstrip("/"), flags=re.I)
        return f"{host}/D{num}"
    return f"{prefix}/D{num}"


def parse_plan_decisions(text: str, task_id: str, prefix: str) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}

    def put(raw_id: str, title: str, desc: str) -> None:
        dec_id = normalize_decision_id(raw_id, prefix)
        m = re.search(r"D(\d+)$", dec_id)
        if not m:
            return
        num = int(m.group(1))
        if dec_id in found:
            if title and not found[dec_id]["title"]:
                found[dec_id]["title"] = clean_phrase(title)
            if desc and not found[dec_id]["desc"]:
                found[dec_id]["desc"] = clean_phrase(desc)
            return
        found[dec_id] = {
            "id": dec_id,
            "num": num,
            "title": clean_phrase(title) or f"D{num}",
            "desc": clean_phrase(desc),
            "anchor": "",
            "source": "plan",
        }

    for table in parse_markdown_tables(text):
        header_join = " ".join(clean_phrase(h) for h in table["header"])
        if not re.search(r"问题|决策|decision", header_join, re.I):
            continue
        for row in table["rows"]:
            if not row:
                continue
            raw_id = row[0].strip()
            if not re.search(r"\bD\d+\b", raw_id):
                continue
            title = row[1] if len(row) > 1 else ""
            desc = row[3] if len(row) > 3 else (row[2] if len(row) > 2 else "")
            put(raw_id, title, desc)
    for line in text.splitlines():
        m = re.match(r"^#{2,6}\s+(.+?/D\d+|D\d+)\b\s*[:：]?\s*(.*)$", line)
        if m:
            put(m.group(1), m.group(2), "")
        m2 = re.match(r"^\s*\d+[.)]\s*\*\*D(\d+)\s+([^*]+?)\*\*\s*[:：]?\s*(.*)$", line)
        if m2:
            put(f"D{m2.group(1)}", m2.group(2), m2.group(3))
    return [found[k] for k in sorted(found, key=lambda x: (int(re.search(r"D(\d+)$", x).group(1)), x))]


def parse_milestones(text: str, task_id: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    for line in text.splitlines():
        m = re.match(r"^\s*[-*]\s*\*\*M(\d+)([^*]*)\*\*\s*[:：]?\s*(.*)$", line)
        if not m:
            continue
        num = int(m.group(1))
        if num in seen:
            continue
        seen.add(num)
        title = clean_phrase(m.group(3) or m.group(2))
        if title.startswith("：") or title.startswith(":"):
            title = title[1:].strip()
        combined = f"{m.group(2)} {m.group(3)}"
        refs, _ = parse_slice_deps(combined, task_id)
        out.append(
            {
                "num": num,
                "id": f"{task_id}/M{num}",
                "title": truncate_title(title or f"M{num}"),
                "slice_refs": refs,
            }
        )
    return sorted(out, key=lambda x: x["num"])


def parse_risks_table(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for table in parse_markdown_tables(text):
        header = [clean_phrase(h) for h in table["header"]]
        if not header or "ID" not in header[0].upper():
            continue
        prob_idx = next((i for i, h in enumerate(header) if "概率" in h or "prob" in h.lower()), None)
        owner_idx = next((i for i, h in enumerate(header) if "owner" in h.lower()), None)
        for row in table["rows"]:
            if not row:
                continue
            rid = clean_phrase(row[0])
            if not re.match(r"^R-\d+$", rid) or rid in seen:
                continue
            seen.add(rid)
            out.append(
                {
                    "id": rid,
                    "title": clean_phrase(row[1]) if len(row) > 1 else rid,
                    "probability": clean_phrase(row[prob_idx]) if prob_idx is not None and prob_idx < len(row) else "",
                    "owner": clean_phrase(row[owner_idx]) if owner_idx is not None and owner_idx < len(row) else "",
                }
            )
    return out


def parse_task_card(text: str, rel_path: str) -> dict[str, Any]:
    stem = Path(rel_path).stem
    m = re.match(r"^(T-\d+)", stem)
    task_id = m.group(1) if m else stem
    heading = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#")), stem)
    title = re.sub(rf"^{re.escape(task_id)}\s*[·:：\-—]?\s*", "", heading).strip() or heading
    fields = parse_header_fields(text)
    acceptance = parse_acceptance_bullets(text)
    links: list[str] = []
    for h, body in find_sections(text, 2):
        if re.search(r"links|链接|参考", h, re.I):
            # Preserve trailing "/" so directory links can use GitHub /tree/ URLs (S3).
            for p in re.findall(r"`((?:docs|src|tests)/[A-Za-z0-9_./-]+)`", body):
                p = p.strip()
                if p and p not in links:
                    links.append(p)
            for p in re.findall(r"\]\(((?:docs|src|tests)/[^)]+)\)", body):
                p = p.strip()
                if p and p not in links:
                    links.append(p)
            break
    return {
        "id": task_id,
        "rel": rel_path,
        "title": truncate_title(title),
        "fields": fields,
        "doc_status_raw": fields.get("status"),
        "doc_status": normalize_doc_status(fields.get("status")),
        "acceptance": acceptance,
        "links": links,
    }


def parse_plan_doc(text: str, rel_path: str) -> dict[str, Any]:
    stem = Path(rel_path).stem
    heading = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#")), stem)
    title = re.sub(rf"^{re.escape(stem)}\s*[·:：\-—]?\s*", "", heading).strip() or heading
    fields = parse_header_fields(text)
    short = re.sub(r"^PLAN-", "", stem)
    doc_stage, status_label = parse_meta_status(fields.get("status"))
    approved_in = clean_phrase(fields.get("approved-in")) or "TBD"
    return {
        "id": stem,
        "short": short,
        "rel": rel_path,
        "title": truncate_title(title),
        "fields": fields,
        "doc_stage": doc_stage,
        "status_label": status_label,
        "approved_in": approved_in,
        "slices": parse_plan_slices(text, stem),
        "milestones": parse_milestones(text, stem),
        "decisions": parse_plan_decisions(text, stem, short),
        "acceptance": parse_plan_acceptance_tables(text),
    }


def parse_adr_doc(text: str, rel_path: str) -> dict[str, Any]:
    stem = Path(rel_path).stem
    heading = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#")), stem)
    m = re.match(r"^(ADR-[A-Za-z]+-\d+|ADR-\d+)\b\s*(.*)$", heading)
    adr_id = m.group(1) if m else stem
    title = clean_phrase(m.group(2)) if m else clean_phrase(heading)
    fields = parse_header_fields(text)
    raw_status = clean_phrase(fields.get("status", ""))
    if re.search(r"proposed|draft|待", raw_status, re.I):
        status = "proposed"
    elif re.search(r"accepted|approved", raw_status, re.I):
        status = "accepted"
    else:
        status = raw_status or "unknown"
    short_core = re.sub(r"^ADR-", "", adr_id)
    return {
        "id": adr_id,
        "short_core": short_core,
        "rel": rel_path,
        "title": truncate_title(title),
        "status": status,
    }


# ---------------------------------------------------------------------------
# link validation + source builders
# ---------------------------------------------------------------------------


def github_source_url(repo: str, branch: str, rel: str, anchor: str = "", *, is_dir: bool = False) -> str:
    """GitHub URL: /blob/ for files, /tree/ for directories (S3/A7)."""
    kind = "tree" if is_dir else "blob"
    url = f"https://github.com/{repo}/{kind}/{branch}/{rel.lstrip('/')}"
    if anchor:
        url += f"#{anchor}"
    return url


def github_blob_url(repo: str, branch: str, rel: str, anchor: str = "") -> str:
    return github_source_url(repo, branch, rel, anchor, is_dir=False)


def github_commit_url(repo: str, sha: str) -> str:
    return f"https://github.com/{repo}/commit/{sha}"


def is_github_repo_url(url: Any, repo: str) -> bool:
    if not isinstance(url, str) or not url:
        return False
    prefix = f"https://github.com/{repo}/"
    if not url.startswith(prefix) or len(url) <= len(prefix):
        return False
    return not re.search(r"\s", url)


class LinkChecker:
    def __init__(
        self,
        *,
        check_links: bool,
        project_root: Path,
        team_root: Path | None,
        repo: str,
        default_branch: str,
        team_repo: str | None,
        team_branch: str,
    ) -> None:
        self.check_links = check_links
        self.project_root = project_root
        self.team_root = team_root
        self.repo = repo
        self.default_branch = default_branch
        self.team_repo = team_repo
        self.team_branch = team_branch
        self.issues: list[dict[str, str]] = []
        self._seen: set[tuple[str, str, str, str, str]] = set()

    def _add_issue(self, path: str, anchor: str, repo: str, url: str, reason: str) -> None:
        key = (path, anchor, repo, url, reason)
        if key in self._seen:
            return
        self._seen.add(key)
        self.issues.append(
            {"path": path, "anchor": anchor, "repo": repo, "url": url, "reason": reason}
        )

    def doc(
        self,
        rel: str,
        *,
        host: str = "project",
        label: str = "",
        anchor: str = "",
        source_type: str = "doc",
        is_dir: bool | None = None,
    ) -> tuple[dict[str, Any], list[str]]:
        raw_rel = str(rel).lstrip("/")
        hint = is_dir
        if hint is None and raw_rel.endswith("/"):
            hint = True
        norm_rel = raw_rel.rstrip("/") or raw_rel
        if host == "team":
            root = self.team_root or self.project_root
            repo = self.team_repo or self.repo
            branch = self.team_branch
        else:
            root = self.project_root
            repo = self.repo
            branch = self.default_branch
        full = root / norm_rel if root is not None else None
        local_is_dir: bool | None = None
        if full is not None and full.exists():
            local_is_dir = full.is_dir()
        if hint is None and local_is_dir is not None:
            hint = local_is_dir
        dir_kind = bool(hint)
        url = github_source_url(repo, branch, norm_rel, anchor, is_dir=dir_kind)
        problems: list[str] = []
        if self.check_links:
            if full is None or not full.exists():
                exists: bool | None = False
                self._add_issue(norm_rel, anchor, repo, url, "missing_path")
                problems.append(f"link:{norm_rel}")
            elif dir_kind and not full.is_dir():
                exists = False
                self._add_issue(norm_rel, anchor, repo, url, "missing_path")
                problems.append(f"link:{norm_rel}")
            elif not dir_kind and not full.is_file():
                exists = False
                self._add_issue(norm_rel, anchor, repo, url, "missing_path")
                problems.append(f"link:{norm_rel}")
            else:
                exists = True
                if anchor:
                    text = read_text(full) if full.is_file() else None
                    if text is None or not anchor_exists(text, anchor):
                        exists = False
                        self._add_issue(norm_rel, anchor, repo, url, "missing_anchor")
                        problems.append("anchor")
        else:
            exists = None
        source = {
            "type": source_type,
            "label": label or Path(norm_rel).name,
            "path": norm_rel,
            "anchor": anchor,
            "url": url,
            "exists": exists,
            "repo": repo,
            "sha": None,
            "meta": {},
        }
        return source, problems

    def platform(
        self,
        *,
        source_type: str,
        label: str,
        url: Any,
        repo: str,
        sha: Any = None,
        meta: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], list[str]]:
        valid = is_github_repo_url(url, repo)
        problems: list[str] = []
        if not valid:
            self._add_issue("", "", repo, str(url or ""), "url_mismatch")
            problems.append("url")
        source = {
            "type": source_type,
            "label": label,
            "path": "",
            "anchor": "",
            "url": url if isinstance(url, str) else "",
            "exists": bool(valid),
            "repo": repo,
            "sha": short_sha(sha),
            "meta": meta or {},
        }
        return source, problems


# ---------------------------------------------------------------------------
# PR / release helpers
# ---------------------------------------------------------------------------


def id_in_text(identifier: str, text: str) -> bool:
    if not identifier or not text:
        return False
    pat = r"(?<![A-Za-z0-9])" + re.escape(identifier) + r"(?![A-Za-z0-9])"
    return re.search(pat, text) is not None


def is_doc_path(path: str) -> bool:
    return path.startswith("docs/") or path.lower().endswith(".md")


def classify_pr(files: list[str] | None) -> str:
    if files is None:
        return "unknown"
    if not files:
        return "unknown"
    if all(is_doc_path(p) for p in files):
        return "doc_only"
    return "code"


def is_module_path(path: str) -> bool:
    if not path or path.startswith("docs/"):
        return False
    low = path.lower()
    if low.endswith(".md") or low in {"pyproject.toml", ".gitignore", "license"}:
        return False
    if path.startswith(".github/"):
        return False
    return True


def sha_matches(a: Any, b: Any) -> bool:
    if not a or not b:
        return False
    sa, sb = str(a).lower(), str(b).lower()
    if sa == sb:
        return True
    short_a, short_b = sa[:7], sb[:7]
    if len(sa) >= 7 and len(sb) >= 7 and (sa.startswith(sb) or sb.startswith(sa)):
        return True
    return short_a == short_b and (len(sa) >= 7 and len(sb) >= 7)


def check_failed(checks: Iterable[dict[str, Any]]) -> bool:
    bad = {"failure", "timed_out", "cancelled", "action_required", "startup_failure"}
    for c in checks or []:
        if isinstance(c, dict) and (c.get("conclusion") or "").lower() in bad:
            return True
    return False


def glob_paths(root: Path, patterns: Iterable[str]) -> list[Path]:
    out: list[Path] = []
    for pat in patterns or []:
        pat = str(pat).lstrip("/")
        for p in sorted(root.glob(pat)):
            if p not in out:
                out.append(p)
    return out


def is_summary_plan(path: Path | str) -> bool:
    """Summary/derivative plan docs (e.g. PLAN-001-summary.md) are never main plans (M1)."""
    stem = Path(path).stem
    return bool(re.search(r"-(?:summary|摘要)$", stem, re.I))


# ---------------------------------------------------------------------------
# view builder
# ---------------------------------------------------------------------------


class ViewBuilder:
    def __init__(
        self,
        project: dict[str, Any],
        facts: dict[str, Any],
        *,
        product_root: str | Path | None = None,
        team_root: str | Path | None = None,
        check_links: bool = True,
        facts_path: str | None = None,
        facts_replay: bool = False,
        generated_at: str | None = None,
    ) -> None:
        if not isinstance(project, dict) or not isinstance(facts, dict):
            raise ValueError("project config and facts must be dicts")
        self.project_cfg = dict(project)
        self.facts = facts
        fp = facts.get("project") if isinstance(facts.get("project"), dict) else {}
        self.name = str(project.get("name") or fp.get("name") or "")
        if not self.name:
            raise ValueError("project name missing")
        self.kind = str(project.get("kind") or "product")
        if self.kind not in ("product", "meta"):
            raise ValueError(f"unknown project kind: {self.kind}")
        self.repo = str(project.get("repo") or fp.get("repo") or "")
        if not self.repo:
            raise ValueError("project repo missing")
        self.team_repo = project.get("team_repo") or fp.get("team_repo")
        self.default_branch = str(
            project.get("default_branch") or fp.get("default_branch") or ("main" if self.kind == "meta" else "develop")
        )
        self.release_branch = project.get("release_branch", fp.get("release_branch"))
        self.team_branch = str(
            project.get("team_default_branch") or ("main" if self.kind == "product" else self.default_branch)
        )
        self.local_dir = project.get("local_dir", fp.get("local_dir"))
        if product_root is not None:
            self.project_root = Path(product_root).resolve()
        else:
            self.project_root = Path(self.local_dir or ".").resolve()
        if team_root is not None:
            self.team_root: Path | None = Path(team_root).resolve()
        elif self.kind == "meta":
            self.team_root = self.project_root
        else:
            self.team_root = None

        as_of = facts.get("generated_at")
        if not isinstance(as_of, str) or not as_of:
            raise ValueError("facts missing generated_at (as_of)")
        self.as_of = as_of
        if generated_at is not None:
            if not isinstance(generated_at, str) or not generated_at.strip():
                raise ValueError("generated_at must be a non-empty ISO8601 string")
            self.generated_at = generated_at.strip()
        else:
            # S1 has no wall clock access; replay/deterministic mode fixes generated_at to as_of.
            self.generated_at = as_of
        git = facts.get("local_git") if isinstance(facts.get("local_git"), dict) else {}
        branch = git.get("branch") or self.default_branch
        sha = git.get("head") or ""
        self.head = f"{branch}@{short_sha(sha)}" if branch and sha else (short_sha(sha) or f"{branch}@unknown")
        raw_team_head = facts.get("team_head")
        self.team_head: str | None = None
        if isinstance(raw_team_head, str) and raw_team_head.strip():
            self.team_head = raw_team_head.strip()
        elif self.repo == self.team_repo:
            # Meta project: local repo is the team repo, so self.head is the team head.
            self.team_head = self.head
        self.meta_missing: list[str] = [] if self.team_head else ["team_head"]
        self.facts_path = facts_path if facts_path is not None else facts.get("facts_path")
        self.facts_replay = bool(facts_replay)

        self.view_conf: dict[str, Any] = dict(DEFAULT_VIEW_CONFIG[self.kind])
        raw_view = project.get("view")
        if isinstance(raw_view, dict):
            self.view_conf.update(raw_view)

        github = facts.get("github")
        if not isinstance(github, dict):
            # PLAN §3.5/§6.4: platform unavailable -> fail closed, never build a doc-only facade.
            raise PlatformUnavailableError(
                f"platform facts unavailable for {self.name}: facts.github missing or invalid"
            )
        self.github = github
        self.platform_status = "ok"
        self.merged_prs: list[dict[str, Any]] = list(self.github.get("merged_prs") or [])
        self.open_prs: list[dict[str, Any]] = list(self.github.get("open_prs") or [])
        self.releases_raw: list[dict[str, Any]] = list(self.github.get("releases") or [])

        self.checker = LinkChecker(
            check_links=check_links,
            project_root=self.project_root,
            team_root=self.team_root,
            repo=self.repo,
            default_branch=self.default_branch,
            team_repo=self.team_repo,
            team_branch=self.team_branch,
        )
        self.nodes: dict[str, dict[str, Any]] = {}
        self._sort: dict[str, tuple[Any, ...]] = {}
        self._children: dict[str, list[str]] = {}
        self.root_id = f"project:{self.name}"
        self.goal_id = f"goal:{self.name}"
        self.tasks: dict[str, dict[str, Any]] = {}
        self.task_order: list[str] = []
        self.prs: list[dict[str, Any]] = []
        self.releases: list[dict[str, Any]] = []
        self.milestones_all: list[dict[str, Any]] = []
        self.goal_title = "项目定位"
        self.goal_sources: list[dict[str, Any]] = []
        self.goal_missing: list[str] = []
        self.goal_existing = False
        self.goal_problems: list[str] = []
        self.knowledge_entries: list[dict[str, Any]] = []
        self.risk_entries: list[dict[str, Any]] = []
        self.commit_canonical_owner: dict[str, str] = {}

    # -- small node helpers -------------------------------------------------

    def _add_node(
        self,
        node_id: str,
        kind: str,
        title: str,
        *,
        status: str,
        parent_id: str | None,
        sort_key: tuple[Any, ...],
        lifecycle: str | None = None,
        bucket: str = "",
        label: str = "",
        milestone_id: str | None = None,
        provenance: str = "derived",
        depends_on: list[str] | None = None,
        conflicts: list[dict[str, Any]] | None = None,
        missing: list[str] | None = None,
        blockers: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if node_id in self.nodes:
            raise ValueError(f"duplicate node id: {node_id}")
        if not label:
            label = title
        node = {
            "id": node_id,
            "kind": kind,
            "title": truncate_title(title),
            "lifecycle": lifecycle,
            "status": status,
            "parent_id": parent_id,
            "children": [],
            "order": 0,
            "position": {
                "parent_id": parent_id,
                "path": [],
                "bucket": bucket,
                "milestone_id": milestone_id,
                "label": truncate_title(label),
            },
            "depends_on": list(depends_on or []),
            "sources": [],
            "provenance": provenance,
            "conflicts": list(conflicts or []),
            "missing": list(missing or []),
            "blockers": list(blockers or []),
            "as_of": self.as_of,
            "head": self.head,
        }
        self.nodes[node_id] = node
        self._sort[node_id] = sort_key
        self._children[node_id] = []
        if parent_id is not None:
            if parent_id not in self.nodes:
                raise ValueError(f"parent missing: {parent_id} for {node_id}")
            self._children[parent_id].append(node_id)
        return node

    def _attach_doc(
        self,
        node: dict[str, Any],
        rel: str,
        *,
        host: str = "project",
        label: str = "",
        anchor: str = "",
        source_type: str = "doc",
        is_dir: bool | None = None,
    ) -> None:
        source, problems = self.checker.doc(
            rel,
            host=host,
            label=label,
            anchor=anchor,
            source_type=source_type,
            is_dir=is_dir,
        )
        self._attach_source(node, source, problems)

    def _attach_source(self, node: dict[str, Any], source: dict[str, Any], problems: list[str] | None = None) -> None:
        key = (source.get("type"), source.get("path"), source.get("anchor"), source.get("url"))
        for existing in node["sources"]:
            if (existing.get("type"), existing.get("path"), existing.get("anchor"), existing.get("url")) == key:
                break
        else:
            node["sources"].append(source)
        for token in problems or []:
            if token not in node["missing"]:
                node["missing"].append(token)

    # -- phase 1: parse docs + facts ----------------------------------------

    def _discover(self) -> None:
        if self.kind == "product":
            self._discover_product()
        else:
            self._discover_meta()
        self._parse_prs_releases()
        if self.kind == "product":
            self._map_product_platform()
        else:
            self._map_meta_platform()
        self._parse_risks_and_knowledge_product() if self.kind == "product" else self._parse_risks_meta()

    def _read_goal_file(self, rel: str, host: str, label: str) -> bool:
        path = (self.team_root if host == "team" else self.project_root) / rel
        exists = path.exists() if self.checker.check_links else True
        if exists:
            self.goal_existing = True
            self.goal_sources.append(self.checker.doc(rel, host=host, label=label)[0])
            return True
        self.goal_missing.append(f"link:{rel}")
        self.goal_problems.append(f"link:{rel}")
        # Still record the configured source so missing link is visible (❓, not hidden).
        self.goal_sources.append(self.checker.doc(rel, host=host, label=label)[0])
        return False

    def _discover_product(self) -> None:
        # INDEX
        index_rel = "docs/INDEX.md"
        index_path = self.project_root / index_rel
        index_text = read_text(index_path) if index_path.exists() else None
        index_data = parse_index(index_text) if index_text else None
        self.index_text = index_text
        self.index_rel = index_rel if index_data is not None else None
        self.index_data = index_data or {}

        # Task cards
        task_paths = glob_paths(self.project_root, self.view_conf.get("task_globs") or [])
        for p in task_paths:
            if not p.is_file():
                continue
            rel = p.relative_to(self.project_root).as_posix()
            text = read_text(p)
            if text is None:
                continue
            card = parse_task_card(text, rel)
            tid = card["id"]
            if tid in self.tasks:
                continue
            card.update(
                {
                    "project_kind": "product",
                    "host": "project",
                    "plan_rel": None,
                    "plan_text": None,
                    "plan_slices": {},
                    "plan_decisions": [],
                    "plan_milestones": [],
                    "slices": {},
                    "decisions": {},
                    "reviews": [],
                    "gates": [],
                    "evidence": [],
                    "prs": [],
                    "releases": [],
                    "modules": {},
                    "adr_rels": [],
                    "platform_approved": False,
                    "platform_conflicts": [],
                    "platform_missing": [],
                    "platform_stage": None,
                    "platform_status_label": None,
                    "platform_provenance": None,
                    "platform_evidence": [],
                    "lifecycle": None,
                    "status": None,
                    "provenance": "derived",
                    "conflicts": [],
                    "missing": [],
                    "blockers": [],
                }
            )
            self.tasks[tid] = card
        self.task_order = sorted(self.tasks, key=self._task_sort_key)

        # Product plans (map to tasks). Summary files (PLAN-001-summary.md) are excluded;
        # main plans are ranked (Task: header > PLAN-<n> stem > header mention) so a summary
        # can never take over the main PLAN binding (M1).
        plan_paths = [
            p
            for p in glob_paths(self.project_root, self.view_conf.get("plan_globs") or [])
            if p.is_file() and not is_summary_plan(p)
        ]
        plan_candidates: list[tuple[Path, str, str, dict[str, str]]] = []
        for p in plan_paths:
            rel = p.relative_to(self.project_root).as_posix()
            text = read_text(p)
            if text is None:
                continue
            plan_candidates.append((p, rel, text, parse_header_fields(text)))
        plan_texts: list[tuple[Path, str, str]] = [
            (p, rel, text) for p, rel, text, _ in plan_candidates
        ]
        for tid in self.task_order:
            card = self.tasks[tid]
            best: tuple[int, str, Path, str, dict[str, str]] | None = None
            for p, rel, text, fields in plan_candidates:
                score = 0
                task_path = clean_phrase(fields.get("task", ""))
                if task_path and task_path == card["rel"]:
                    score = max(score, 100)
                m = re.fullmatch(r"PLAN-(\d+)", p.stem)
                if m and f"T-{m.group(1)}" == tid:
                    score = max(score, 60)
                if id_in_text(tid, text.split("\n##", 1)[0]):
                    score = max(score, 30)
                if score <= 0:
                    continue
                if parse_plan_slices(text, tid):
                    score += 5
                if fields.get("task"):
                    score += 2
                cand = (score, rel, p, text, fields)
                if best is None or cand[0] > best[0] or (cand[0] == best[0] and cand[1] < best[1]):
                    best = cand
            if best is None:
                continue
            _, rel, _p, text, fields = best
            card["plan_rel"] = rel
            card["plan_text"] = text
            card["plan_slices"] = {s["key"]: s for s in parse_plan_slices(text, tid)}
            card["plan_decisions"] = parse_plan_decisions(text, tid, tid)
            card["plan_milestones"] = parse_milestones(text, tid)
            card["plan_fields"] = fields
        # Goal extraction: prefer first plan with a 目标 section, then INDEX/SPEC
        self.goal_title = self._product_goal_title(plan_texts)
        self.goal_sources = []
        self.goal_missing = []
        self.goal_existing = False
        goal_paths: list[str] = []
        for rel in list(self.project_cfg.get("goal_files") or []) + list(self.view_conf.get("goal_files") or []):
            rel = str(rel).lstrip("/")
            if rel and rel not in goal_paths:
                goal_paths.append(rel)
        for rel in goal_paths:
            self._read_goal_file(rel, "project", rel)
        if not self.goal_existing:
            self.goal_missing.append("goal")

        # INDEX-driven slices / decisions / task anchors
        for tid in self.task_order:
            task = self.tasks[tid]
            # slices from INDEX merged with PLAN
            idx_slices = {s["key"]: s for s in (self.index_data.get("slices", {}).get(tid) or [])}
            merged_slices: dict[str, dict[str, Any]] = {}
            for key in sorted(set(idx_slices) | set(task["plan_slices"]), key=slice_key_sort):
                idx_s = idx_slices.get(key, {})
                plan_s = task["plan_slices"].get(key, {})
                title = idx_s.get("title") or plan_s.get("title") or f"S{key}"
                num = plan_s.get("num", idx_s.get("num", int(re.match(r"\d+", key).group(0))))
                entry = {
                    "key": key,
                    "num": num,
                    "suffix": plan_s.get("suffix", idx_s.get("suffix", "")),
                    "id": f"{tid}/S{key}",
                    "title": truncate_title(title),
                    "anchor": idx_s.get("anchor", ""),
                    "in_index": key in idx_slices,
                    "in_plan": key in task["plan_slices"],
                    "depends_on": list(plan_s.get("depends_on") or []),
                    "depends_missing": list(plan_s.get("depends_missing") or []),
                    "dep_raw": plan_s.get("dep_raw"),
                    "lifecycle": "unknown",
                    "status": "pending",
                    "provenance": "doc",
                    "prs": [],
                    "missing": list(plan_s.get("depends_missing") or []),
                    "milestone_id": None,
                }
                merged_slices[key] = entry
            task["slices"] = merged_slices
            # decisions from INDEX + PLAN merge
            decisions: dict[str, dict[str, Any]] = {}
            for d in self.index_data.get("decisions", {}).get(tid) or []:
                decisions[d["id"]] = dict(d)
            for d in task["plan_decisions"]:
                did = d["id"]
                if did in decisions:
                    if not decisions[did].get("desc") and d.get("desc"):
                        decisions[did]["desc"] = d["desc"]
                    if not decisions[did].get("title"):
                        decisions[did]["title"] = d["title"]
                    decisions[did]["in_plan"] = True
                else:
                    decisions[did] = dict(d)
                    decisions[did]["in_plan"] = True
            for d in decisions.values():
                d.setdefault("anchor", "")
                d.setdefault("source", "plan" if not d["anchor"] else "index")
                d["in_index"] = bool(d["anchor"])
            task["decisions"] = decisions
            # task index anchor
            task["index_anchor"] = (self.index_data.get("task_anchors") or {}).get(tid) or tid.lower()

        # Milestones
        for tid in self.task_order:
            task = self.tasks[tid]
            task["milestones"] = task.get("plan_milestones") or []
            for ms in task["milestones"]:
                self.milestones_all.append({**ms, "task_id": tid})
            # slice -> milestone mapping
            for ms in sorted(task["milestones"], key=lambda x: x["num"]):
                for ref in ms.get("slice_refs") or []:
                    m = re.match(r"^(.+)/S(\d+[a-z]?)$", ref)
                    if m and m.group(1) == tid:
                        key = m.group(2)
                        if key in task["slices"] and not task["slices"][key].get("milestone_id"):
                            task["slices"][key]["milestone_id"] = ms["id"]

        # Product ADR ids for documentation PR mapping (optional)
        self._discover_reviews_gates_evidence("product")

    def _task_sort_key(self, tid: str) -> tuple[Any, ...]:
        m = re.match(r"^T-(\d+)$", tid)
        if m:
            return (0, int(m.group(1)), tid)
        return (1, 0, tid)

    def _product_goal_title(self, plan_texts: list[tuple[Path, str, str]]) -> str:
        # 1) plan with 目标 section
        for _, _, text in plan_texts:
            for title, body in find_sections(text, 2):
                if "目标" in title and "非目标" not in title:
                    for line in body.splitlines():
                        if line.strip():
                            phrase = cut_first_clause(line)
                            if phrase:
                                return truncate_title(phrase)
        # 2) INDEX 项目目标 bullets
        if self.index_text:
            for title, body in find_sections(self.index_text, 2):
                if "项目目标" in title:
                    for line in body.splitlines():
                        m = re.match(r"^\s*[-*]\s*\*\*(T-\d+)\*\*\s*[:：]\s*(.+)$", line)
                        if m:
                            return truncate_title(clean_phrase(m.group(2)))
        # 3) SPEC/legacy goal files 目标 section
        for rel in self.view_conf.get("goal_files") or []:
            text = read_text(self.project_root / rel)
            if not text:
                continue
            for title, body in find_sections(text, 2):
                if "目标" in title and "非目标" not in title:
                    for line in body.splitlines():
                        if line.strip() and not line.strip().startswith("-"):
                            return truncate_title(cut_first_clause(line))
        return "项目定位"

    def _discover_meta(self) -> None:
        self.index_rel = None
        self.index_text = None
        self.index_data = {}
        # ADRs
        adr_paths = [
            p for p in glob_paths(self.project_root, self.view_conf.get("adr_globs") or []) if p.is_file()
        ]
        self.adrs: list[dict[str, Any]] = []
        for p in adr_paths:
            rel = p.relative_to(self.project_root).as_posix()
            text = read_text(p)
            if text is None:
                continue
            self.adrs.append(parse_adr_doc(text, rel))

        # Plans -> work items (summary docs are not work items)
        plan_paths = [
            p
            for p in glob_paths(self.project_root, self.view_conf.get("plan_globs") or [])
            if p.is_file() and not is_summary_plan(p)
        ]
        for p in plan_paths:
            rel = p.relative_to(self.project_root).as_posix()
            text = read_text(p)
            if text is None:
                continue
            plan = parse_plan_doc(text, rel)
            tid = plan["id"]
            adr_rels = [a["rel"] for a in self.adrs if a["short_core"] == plan["short"]]
            adr_docs = [a for a in self.adrs if a["short_core"] == plan["short"]]
            task = {
                **plan,
                "rel": rel,
                "host": "team",
                "project_kind": "meta",
                "plan_rel": rel,
                "plan_text": text,
                "index_anchor": None,
                "position_label": "",
                "doc_status": "planning" if plan["doc_stage"] == "proposed" else (
                    "ready" if plan["doc_stage"] == "approved" else "planning"
                ),
                "doc_status_raw": plan["fields"].get("status"),
                "slices_map": {
                    s["key"]: {
                        "key": s["key"],
                        "num": s["num"],
                        "suffix": s["suffix"],
                        "id": f"{tid}/S{s['key']}",
                        "title": s["title"],
                        "anchor": "",
                        "in_index": False,
                        "in_plan": True,
                        "depends_on": s["depends_on"],
                        "depends_missing": s["depends_missing"],
                        "dep_raw": s.get("dep_raw"),
                        "lifecycle": "unknown",
                        "status": "pending",
                        "provenance": "doc",
                        "prs": [],
                        "missing": list(s["depends_missing"]),
                        "milestone_id": None,
                    }
                    for s in plan["slices"]
                },
                "adr_rels": adr_rels,
                "adr_docs": adr_docs,
                "reviews": [],
                "gates": [],
                "evidence": [],
                "prs": [],
                "releases": [],
                "modules": {},
                "platform_approved": False,
                "approval_prs": [],
                "open_design_prs": [],
                "platform_conflicts": [],
                "platform_missing": [],
                "platform_stage": None,
                "platform_status_label": None,
                "platform_provenance": None,
                "platform_evidence": [],
                "lifecycle": None,
                "status": None,
                "provenance": "derived",
                "conflicts": [],
                "missing": [],
                "blockers": [],
            }
            # decisions status pending initially; ADR nodes list
            for d in task["decisions"]:
                d["status"] = "pending"
            task["slices"] = task["slices_map"]
            self.tasks[tid] = task
        self.task_order = sorted(self.tasks, key=lambda x: x)
        for tid in self.task_order:
            task = self.tasks[tid]
            task["milestones"] = task.get("milestones") or []
            for ms in task["milestones"]:
                self.milestones_all.append({**ms, "task_id": tid})
            for ms in sorted(task["milestones"], key=lambda x: x["num"]):
                for ref in ms.get("slice_refs") or []:
                    m = re.match(r"^(.+)/S(\d+[a-z]?)$", ref)
                    if m and m.group(1) == tid:
                        key = m.group(2)
                        if key in task["slices"] and not task["slices"][key].get("milestone_id"):
                            task["slices"][key]["milestone_id"] = ms["id"]

        # Goal from README / CHARTER / INDEX
        self.goal_title = self._meta_goal_title()
        goal_paths: list[str] = []
        for rel in list(self.view_conf.get("goal_files") or []) + list(self.project_cfg.get("goal_files") or []):
            rel = str(rel).lstrip("/")
            if rel and rel not in goal_paths:
                goal_paths.append(rel)
        for rel in goal_paths:
            self._read_goal_file(rel, "team", rel)
        if not self.goal_existing:
            self.goal_missing.append("goal")

        self._discover_reviews_gates_evidence("meta")

    def _meta_goal_title(self) -> str:
        readme_rel = self.view_conf.get("position_from") or "README.md"
        text = read_text(self.project_root / readme_rel)
        if text:
            for line in text.splitlines():
                st = line.strip()
                if not st or st.startswith("#") or st.startswith(">"):
                    continue
                phrase = cut_first_clause(st)
                if phrase:
                    return truncate_title(phrase)
        charter = read_text(self.project_root / "CHARTER.md")
        if charter:
            for title, body in find_sections(charter, 2):
                if "使命" in title:
                    for line in body.splitlines():
                        if line.strip():
                            return truncate_title(cut_first_clause(line))
        return "项目定位"

    def _discover_reviews_gates_evidence(self, kind: str) -> None:
        view = self.view_conf
        host = "project" if kind == "product" else "team"
        root = self.project_root if kind == "product" else (self.team_root or self.project_root)
        # reviews
        for p in [x for x in glob_paths(root, view.get("review_globs") or []) if x.is_file()]:
            rel = p.relative_to(root).as_posix()
            text = read_text(p) or ""
            stem = p.stem
            owner = self._match_owner(stem)
            if owner is None:
                continue
            verdict = parse_verdict(text, REVIEW_VERDICTS)
            m = re.search(r"-r(\d+)$", stem)
            rnd = int(m.group(1)) if m else 1
            self.tasks[owner]["reviews"].append(
                {
                    "id": stem,
                    "rel": rel,
                    "host": host,
                    "round": rnd,
                    "verdict": verdict,
                    "text": text,
                    "title": stem,
                }
            )
        # gates
        for p in [x for x in glob_paths(root, view.get("gate_globs") or []) if x.is_file()]:
            rel = p.relative_to(root).as_posix()
            text = read_text(p) or ""
            stem = p.stem
            owner = self._match_owner(stem)
            if owner is None:
                continue
            verdict = parse_verdict(text, GATE_VERDICTS)
            self.tasks[owner]["gates"].append(
                {"id": stem, "rel": rel, "host": host, "verdict": verdict, "text": text, "title": stem}
            )
        for tid in self.task_order:
            t = self.tasks[tid]
            t["reviews"].sort(key=lambda x: (x["round"], x["id"]))
            t["gates"].sort(key=lambda x: x["id"])
        # evidence
        ev_matches = glob_paths(root, view.get("evidence_globs") or [])
        for p in ev_matches:
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            # evidence/<task>/<file>
            parts = rel.split("/")
            try:
                idx = parts.index("evidence")
            except ValueError:
                continue
            if idx + 1 >= len(parts):
                continue
            owner_dir = parts[idx + 1]
            owner = self._owner_alias(owner_dir)
            if owner is None:
                continue
            self.tasks[owner]["evidence"].append(
                {
                    "id": f"{owner}/evidence/{p.stem}",
                    "rel": rel,
                    "host": host,
                    "filename": p.name,
                    "stem": p.stem,
                    "dir_rel": "/".join(parts[: idx + 2]),
                }
            )
        for tid in self.task_order:
            self.tasks[tid]["evidence"].sort(key=lambda x: (x["rel"], x["id"]))

    def _owner_alias(self, name: str) -> str | None:
        if name in self.tasks:
            return name
        for tid, t in self.tasks.items():
            if self.kind == "meta":
                short = t.get("short")
                if short and name in (short, f"PLAN-{short}"):
                    return tid
        return None

    def _match_owner(self, stem: str) -> str | None:
        # exact task id or short code embedded in file stem
        candidates: list[tuple[int, str]] = []
        for tid, t in self.tasks.items():
            keys = [tid]
            if self.kind == "meta" and t.get("short"):
                keys.append(t["short"])
            for key in keys:
                if id_in_text(key, stem):
                    candidates.append((len(key), tid))
        if not candidates:
            return None
        candidates.sort(key=lambda x: (-x[0], x[1]))
        return candidates[0][1]

    def _parse_risks_and_knowledge_product(self) -> None:
        risk_rows: list[dict[str, Any]] = []
        for p in glob_paths(self.project_root, self.view_conf.get("risk_files") or []):
            if not p.is_file():
                continue
            rel = p.relative_to(self.project_root).as_posix()
            text = read_text(p) or ""
            for row in parse_risks_table(text):
                risk_rows.append({**row, "rel": rel})
        index_risks = {r["id"]: r for r in self.index_data.get("risks") or []}
        seen: set[str] = set()
        for order_idx, row in enumerate(risk_rows):
            idx = index_risks.get(row["id"])
            entry = {
                "id": row["id"],
                "num": int(row["id"].split("-")[1]),
                "order": order_idx,
                "title": truncate_title(row["title"] or row["id"]),
                "rel": row["rel"],
                "anchor": idx["anchor"] if idx else "",
                "has_index": bool(idx),
                "status": row["probability"] or "tracked",
                "provenance": "doc",
            }
            self.risk_entries.append(entry)
            seen.add(row["id"])
        for order_idx, (rid, idx) in enumerate(index_risks.items(), start=len(risk_rows)):
            if rid in seen:
                continue
            entry = {
                "id": rid,
                "num": int(rid.split("-")[1]),
                "order": order_idx,
                "title": truncate_title(idx["title"] or rid),
                "rel": self.index_rel or "docs/INDEX.md",
                "anchor": idx["anchor"],
                "has_index": True,
                "status": "proposed" if idx.get("proposed") else "tracked",
                "provenance": "doc",
            }
            self.risk_entries.append(entry)
        # Preserve RISKS.md table order (PLAN §3.6) rather than re-sorting by number.

        knowledge_files = list(self.view_conf.get("knowledge_files") or [])
        k_file_rel = knowledge_files[0] if knowledge_files else None
        for k in self.index_data.get("knowledge") or []:
            self.knowledge_entries.append(
                {
                    "id": k["id"],
                    "title": truncate_title(k["title"] or k["id"]),
                    "anchor": k["anchor"],
                    "has_index": True,
                    "file_rel": k_file_rel,
                }
            )

    def _parse_risks_meta(self) -> None:
        # meta risk_files are optional; parse if configured
        for p in glob_paths(self.project_root, self.view_conf.get("risk_files") or []):
            if not p.is_file():
                continue
            rel = p.relative_to(self.project_root).as_posix()
            text = read_text(p) or ""
            for order_idx, row in enumerate(parse_risks_table(text)):
                self.risk_entries.append(
                    {
                        "id": row["id"],
                        "num": int(row["id"].split("-")[1]),
                        "order": order_idx,
                        "title": truncate_title(row["title"] or row["id"]),
                        "rel": rel,
                        "anchor": "",
                        "has_index": False,
                        "status": row["probability"] or "tracked",
                        "provenance": "doc",
                    }
                )

    def _parse_prs_releases(self) -> None:
        for raw in self.merged_prs + self.open_prs:
            if not isinstance(raw, dict):
                continue
            number = raw.get("number")
            if number is None:
                continue
            raw_files = raw.get("files")
            files = [str(f) for f in raw_files] if isinstance(raw_files, list) else None
            classification = classify_pr(files)
            merged = bool(raw.get("merged")) or raw.get("state") == "closed" and bool(raw.get("merged_at"))
            state = "merged" if merged else ("open" if raw.get("state") == "open" else (raw.get("state") or "unknown"))
            body_excerpt = str(raw.get("body_excerpt") or "")
            title_raw = str(raw.get("title") or "")
            head_ref = str(raw.get("head") or "")
            ref_text = " ".join([title_raw, body_excerpt, head_ref])
            self.prs.append(
                {
                    "number": int(number),
                    "repo": self.repo,
                    "title": clean_phrase(title_raw),
                    "html_url": raw.get("html_url"),
                    "state": raw.get("state"),
                    "state_label": state,
                    "merged": bool(merged),
                    "merged_at": raw.get("merged_at"),
                    "merged_by": raw.get("merged_by"),
                    "merge_commit_sha": raw.get("merge_commit_sha"),
                    "head": head_ref,
                    "head_sha": raw.get("head_sha"),
                    "base": raw.get("base"),
                    "checks": list(raw.get("checks") or []),
                    "reviews": list(raw.get("reviews") or []),
                    "files": files or [],
                    "files_known": files is not None,
                    "files_truncated": bool(raw.get("files_truncated")),
                    "body_excerpt": body_excerpt,
                    "classification": classification,
                    "ref_text": ref_text,
                    "id": f"PR:{self.repo}#{number}",
                    "matched_tasks": [],
                    "approval_tasks": [],
                    "ambiguous_tasks": [],
                    "slice_refs": [],
                }
            )
        self.prs.sort(key=lambda x: x["number"])
        for raw in self.releases_raw:
            if not isinstance(raw, dict):
                continue
            tag = raw.get("tag_name")
            if not tag:
                continue
            rel = {
                "tag": str(tag),
                "name": raw.get("name"),
                "html_url": raw.get("html_url"),
                "created_at": raw.get("created_at"),
                "published_at": raw.get("published_at"),
                "target_commitish": raw.get("target_commitish"),
                "commit_sha": raw.get("commit_sha"),
                "commit_sha_source": raw.get("commit_sha_source"),
                "commit_sha_error": raw.get("commit_sha_error"),
                "repo": self.repo,
                "id": f"REL:{self.repo}@{tag}",
                "matched_tasks": [],
                "ambiguous_tasks": [],
            }
            if rel["commit_sha"]:
                rel["commit_id"] = f"COMMIT:{self.repo}@{short_sha(rel['commit_sha'])}"
            self.releases.append(rel)
        self.releases.sort(key=lambda x: (str(x.get("published_at") or x.get("created_at") or ""), x["tag"]))
        # Multiple releases may point at the same commit; create COMMIT:<repo>@<sha7>
        # exactly once under its canonical (first in deterministic release order) release.
        for rel in self.releases:
            cid = rel.get("commit_id")
            if cid and cid not in self.commit_canonical_owner:
                self.commit_canonical_owner[cid] = rel["id"]

    def _task_aliases(self, task: dict[str, Any]) -> list[str]:
        out = [task["id"]]
        if self.kind == "meta" and task.get("short"):
            out.append(task["short"])
        return out

    def _update_slice_states(self, task: dict[str, Any]) -> None:
        for sl in task["slices"].values():
            code_prs = [p for p in sl["prs"] if p["classification"] == "code"]
            merged = [p for p in code_prs if p["merged"]]
            openp = [p for p in code_prs if not p["merged"] and p["state_label"] == "open"]
            if merged:
                sl["lifecycle"] = "done"
                sl["status"] = "merged"
                sl["provenance"] = "fact"
            elif openp:
                # Align slice open-PR state with task rule 3b (checks failing -> doing).
                if any(check_failed(p["checks"]) for p in openp):
                    sl["lifecycle"] = "doing"
                    sl["status"] = "fixing_must_fix"
                else:
                    sl["lifecycle"] = "review"
                    sl["status"] = "pr_open"
                sl["provenance"] = "fact"

    def _map_product_platform(self) -> None:
        for pr in self.prs:
            matched = []
            for tid in self.task_order:
                task = self.tasks[tid]
                refs = self._task_aliases(task)
                hit = any(id_in_text(a, pr["ref_text"]) for a in refs)
                if not hit and task.get("rel") in pr["files"]:
                    hit = True
                if not hit and task.get("plan_rel") and task["plan_rel"] in pr["files"]:
                    hit = True
                if hit:
                    matched.append(tid)
            if len(matched) > 1:
                # Ambiguous multi-task ownership: never guess; keep unmapped with marker (M3/Q2).
                pr["ambiguous_tasks"] = matched
                pr["matched_tasks"] = []
                continue
            pr["matched_tasks"] = matched
            for tid in matched:
                self.tasks[tid]["prs"].append(pr)
            # slice references (explicit <task>/S<n>[a-z]? or short)
            for tid in self.task_order:
                task = self.tasks[tid]
                for key, sl in task["slices"].items():
                    if id_in_text(sl["id"], pr["ref_text"]) or (
                        self.kind == "meta" and id_in_text(f"{task.get('short')}/S{key}", pr["ref_text"])
                    ):
                        pr["slice_refs"].append(sl["id"])
                        if pr not in sl["prs"]:
                            sl["prs"].append(pr)
        # release mapping via merge commit sha or tag/name reference
        for rel in self.releases:
            matched: set[str] = set()
            for pr in self.prs:
                if pr["merged"] and sha_matches(rel["commit_sha"], pr["merge_commit_sha"]):
                    matched.update(pr["matched_tasks"])
            if not matched:
                ref_text = f"{rel['tag']} {rel.get('name') or ''}"
                for tid in self.task_order:
                    if any(id_in_text(a, ref_text) for a in self._task_aliases(self.tasks[tid])):
                        matched.add(tid)
            if len(matched) > 1:
                rel["ambiguous_tasks"] = sorted(matched, key=self._task_sort_key)
                rel["matched_tasks"] = []
                continue
            rel["matched_tasks"] = sorted(matched, key=self._task_sort_key)
            for tid in rel["matched_tasks"]:
                self.tasks[tid]["releases"].append(rel)

        for tid in self.task_order:
            task = self.tasks[tid]
            self._update_slice_states(task)
            # lifecycle + conflict
            self._compute_product_task_state(task)

    def _product_plan_approved(self, task: dict[str, Any]) -> bool:
        plan_rel = task.get("plan_rel")
        if not plan_rel:
            return False
        for pr in self.prs:
            if pr["merged"] and plan_rel in pr["files"]:
                return True
        return False

    def _compute_product_task_state(self, task: dict[str, Any]) -> None:
        prs = task["prs"]
        merged_code = [p for p in prs if p["merged"] and p["classification"] == "code"]
        open_code = [p for p in prs if not p["merged"] and p["state_label"] == "open" and p["classification"] == "code"]
        merged_all = [p for p in prs if p["merged"]]
        merged_unknown = [p for p in prs if p["merged"] and p["classification"] == "unknown"]
        releases = task["releases"]
        doc_status = task.get("doc_status")
        conflicts: list[dict[str, Any]] = []
        missing: list[str] = []
        if any(p["classification"] == "unknown" for p in prs):
            # Mapped PR with missing/unknown files cannot be classified: flag, never pretend "none".
            missing.append("pr_files")
        evidence: list[str] = []
        latest_gate = task["gates"][-1] if task["gates"] else None
        gate_verdict = latest_gate["verdict"] if latest_gate else None
        latest_review = task["reviews"][-1] if task["reviews"] else None
        review_verdict = latest_review["verdict"] if latest_review else None

        stage: str | None = None
        status: str | None = None
        provenance = "derived"
        if releases and (merged_code or merged_all):
            stage = "done"
            latest_rel = max(releases, key=lambda r: (str(r.get("published_at") or r.get("created_at") or ""), r["tag"]))
            status = f"released:{latest_rel['tag']}"
            provenance = "fact"
            evidence = sorted({p["id"] for p in merged_code}, key=self._pr_id_key) + [latest_rel["id"]]
        elif merged_code:
            stage = "done"
            status = "merged"
            provenance = "fact"
            evidence = sorted((p["id"] for p in merged_code), key=self._pr_id_key)
        elif open_code:
            checks_failed = any(check_failed(p["checks"]) for p in open_code)
            if gate_verdict == "pass" and review_verdict in ("no-blocking-issues", "pass-with-issues") and not checks_failed:
                stage = "gate"
                status = "gate_pass_awaiting_merge"
            elif review_verdict == "blocked" or checks_failed:
                stage = "doing"
                status = "fixing_must_fix"
            else:
                stage = "review"
                status = "pr_open"
            provenance = "fact"
            evidence = sorted((p["id"] for p in open_code), key=self._pr_id_key)
        if stage is not None:
            lifecycle = stage
            if doc_status and doc_status != stage:
                conflicts.append(
                    {
                        "field": "lifecycle",
                        "doc_value": doc_status,
                        "platform_value": stage,
                        "resolution": "platform",
                        "evidence": evidence,
                    }
                )
            node_status = status or stage
        else:
            if doc_status in LIFECYCLES:
                if doc_status == "done":
                    lifecycle = "unknown"
                    node_status = "unknown"
                    provenance = "derived"
                    missing.append("platform_evidence")
                    if merged_unknown:
                        # Platform has merged PR(s) but files/classification unknown;
                        # do not emit a misleading platform_value "none" conflict (S4).
                        conflicts.append(
                            {
                                "field": "lifecycle",
                                "doc_value": "done",
                                "platform_value": "merged:files_unknown",
                                "resolution": "platform",
                                "evidence": sorted(
                                    (p["id"] for p in merged_unknown), key=self._pr_id_key
                                ),
                            }
                        )
                    else:
                        conflicts.append(
                            {
                                "field": "lifecycle",
                                "doc_value": "done",
                                "platform_value": "none",
                                "resolution": "platform",
                                "evidence": [],
                            }
                        )
                else:
                    lifecycle = doc_status
                    node_status = f"doc:{doc_status}"
                    provenance = "doc"
                    if doc_status in ("doing", "review", "gate"):
                        missing.append("platform_evidence")
            else:
                lifecycle = "unknown"
                node_status = "unknown"
                provenance = "derived"
                missing.append("doc_status")
        expected_gate = lifecycle in ("gate", "done") or bool(merged_code) or bool(releases)
        if expected_gate and (not task["gates"] or gate_verdict is None):
            if "gate" not in missing:
                missing.append("gate")
        if lifecycle == "done" and not task["evidence"]:
            if "evidence" not in missing:
                missing.append("evidence")
        # decision statuses depend on the computed lifecycle
        plan_approved = bool(task.get("plan_rel") and self._product_plan_approved(task))
        for d in task["decisions"].values():
            if lifecycle == "done":
                d["status"] = "resolved"
            elif plan_approved:
                d["status"] = "approved"
            else:
                d["status"] = "pending"
            d["provenance"] = "derived" if d["status"] != "pending" else "doc"
        # blockers = pending decisions + failing open PR checks
        blockers: list[dict[str, Any]] = []
        for d in sorted(task["decisions"].values(), key=lambda x: x["num"]):
            if d.get("status") == "pending":
                src = task.get("rel") if d.get("source") == "plan" else (
                    self.index_rel or "docs/INDEX.md"
                )
                blockers.append({"id": d["id"], "text": truncate_title(d["title"]), "source": src or "docs/INDEX.md"})
        for p in sorted(open_code, key=lambda x: x["number"]):
            if check_failed(p["checks"]):
                blockers.append(
                    {
                        "id": p["id"],
                        "text": truncate_title(f"PR #{p['number']} checks failing"),
                        "source": p.get("html_url") or p["id"],
                    }
                )
        # modules from merged code PR files
        modules: dict[str, dict[str, Any]] = {}
        for p in sorted(merged_code, key=lambda x: x["number"]):
            for path in p["files"]:
                if not is_module_path(path):
                    continue
                entry = modules.setdefault(path, {"path": path, "prs": [], "merge_commit_sha": p.get("merge_commit_sha")})
                if p["number"] not in entry["prs"]:
                    entry["prs"].append(p["number"])
        task["modules"] = modules
        task["merge_commit_prs"] = merged_code
        task["lifecycle"] = lifecycle
        task["status"] = node_status
        task["provenance"] = provenance
        task["conflicts"] = conflicts
        task["missing"] = missing
        task["blockers"] = blockers
        task["platform_stage"] = stage
        task["platform_evidence"] = evidence
        task["latest_review_verdict"] = review_verdict
        task["latest_gate_verdict"] = gate_verdict

    def _pr_id_key(self, pr_id: str) -> tuple[int, str]:
        m = re.search(r"#(\d+)$", pr_id)
        return (int(m.group(1)) if m else 0, pr_id)

    def _map_meta_platform(self) -> None:
        for pr in self.prs:
            pr["approval_tasks"] = []
            file_tasks: list[str] = []
            ref_tasks: list[str] = []
            for tid in self.task_order:
                task = self.tasks[tid]
                plan_rel = task["plan_rel"]
                doc_files = [plan_rel] + list(task.get("adr_rels") or [])
                # file-match approval/design PR (same plan's PLAN + ADR files stay one plan)
                if any(f in pr["files"] for f in doc_files):
                    file_tasks.append(tid)
                # code implementation PR by reference
                if pr["classification"] == "code" and any(
                    id_in_text(a, pr["ref_text"]) for a in self._task_aliases(task)
                ):
                    ref_tasks.append(tid)
            matched_any = sorted(set(file_tasks) | set(ref_tasks))
            if len(matched_any) > 1:
                # Multi-task / multi-plan ambiguity: do not attach to any task (M3/Q2).
                pr["ambiguous_tasks"] = matched_any
                pr["matched_tasks"] = []
                pr["approval_tasks"] = []
                continue
            if matched_any:
                tid = matched_any[0]
                task = self.tasks[tid]
                if tid in file_tasks:
                    if pr["merged"]:
                        pr["approval_tasks"].append(tid)
                        task["approval_prs"].append(pr)
                    elif pr["state_label"] == "open":
                        task["open_design_prs"].append(pr)
                    if pr not in task["prs"]:
                        task["prs"].append(pr)
                if tid in ref_tasks:
                    pr["matched_tasks"].append(tid)
                    if pr not in task["prs"]:
                        task["prs"].append(pr)
            # slice refs (only for unambiguously mapped PRs)
            for tid in matched_any:
                task = self.tasks[tid]
                for key, sl in task["slices"].items():
                    if id_in_text(sl["id"], pr["ref_text"]) or id_in_text(
                        f"{task.get('short')}/S{key}", pr["ref_text"]
                    ):
                        pr["slice_refs"].append(sl["id"])
                        if pr not in sl["prs"]:
                            sl["prs"].append(pr)
        # releases mapping
        for rel in self.releases:
            matched: set[str] = set()
            for pr in self.prs:
                if pr["merged"] and sha_matches(rel["commit_sha"], pr["merge_commit_sha"]):
                    matched.update(pr["matched_tasks"])
                    matched.update(pr["approval_tasks"])
            if not matched:
                ref_text = f"{rel['tag']} {rel.get('name') or ''}"
                for tid in self.task_order:
                    if any(id_in_text(a, ref_text) for a in self._task_aliases(self.tasks[tid])):
                        matched.add(tid)
            if len(matched) > 1:
                rel["ambiguous_tasks"] = sorted(matched)
                rel["matched_tasks"] = []
                continue
            rel["matched_tasks"] = sorted(matched)
            for tid in rel["matched_tasks"]:
                self.tasks[tid]["releases"].append(rel)

        for tid in self.task_order:
            task = self.tasks[tid]
            self._update_slice_states(task)
            task["approval_prs"] = sorted(task["approval_prs"], key=lambda x: x["number"])
            task["open_design_prs"] = sorted(task["open_design_prs"], key=lambda x: x["number"])
            task["platform_approved"] = bool(task["approval_prs"])
            self._compute_meta_task_state(task)

    def _compute_meta_task_state(self, task: dict[str, Any]) -> None:
        prs = task["prs"]
        impl_merged = [
            p for p in prs if p["merged"] and p["classification"] == "code" and p["number"] not in {a["number"] for a in task["approval_prs"]}
        ]
        impl_open = [
            p for p in prs if not p["merged"] and p["state_label"] == "open" and p["classification"] == "code"
        ]
        doc_stage = task.get("doc_stage", "unknown")
        approved_in = task.get("approved_in", "TBD")
        doc_value = f"{doc_stage}/{approved_in}"
        platform_approved = bool(task["platform_approved"])
        latest_gate = task["gates"][-1] if task["gates"] else None
        gate_verdict = latest_gate["verdict"] if latest_gate else None
        latest_review = task["reviews"][-1] if task["reviews"] else None
        review_verdict = latest_review["verdict"] if latest_review else None
        conflicts: list[dict[str, Any]] = []
        missing: list[str] = []
        if any(p["classification"] == "unknown" for p in prs):
            missing.append("pr_files")
        stage: str | None = None
        status: str
        provenance: str
        evidence: list[str] = []

        if impl_merged:
            stage = "done"
            status = "merged"
            provenance = "fact"
            evidence = sorted((p["id"] for p in impl_merged), key=self._pr_id_key)
        elif impl_open:
            checks_failed = any(check_failed(p["checks"]) for p in impl_open)
            if gate_verdict == "pass" and review_verdict in ("no-blocking-issues", "pass-with-issues") and not checks_failed:
                stage = "gate"
                status = "gate_pass_awaiting_merge"
            elif review_verdict == "blocked" or checks_failed:
                stage = "doing"
                status = "fixing_must_fix"
            else:
                stage = "review"
                status = "pr_open"
            provenance = "fact"
            evidence = sorted((p["id"] for p in impl_open), key=self._pr_id_key)
        elif platform_approved:
            stage = "ready"
            status = "approved_design"
            provenance = "fact"
            evidence = [task["approval_prs"][0]["id"]]
        elif doc_stage == "approved":
            stage = None
            status = "doc:approved"
            provenance = "derived"
            missing.append("platform_evidence")
            conflicts.append(
                {
                    "field": "approval",
                    "doc_value": doc_value,
                    "platform_value": "no merged PR",
                    "resolution": "platform",
                    "evidence": [],
                }
            )
        elif task["open_design_prs"]:
            stage = "review"
            status = "design_review"
            provenance = "fact"
            evidence = [p["id"] for p in task["open_design_prs"]]
        else:
            stage = None
            status = "doc:planning"
            provenance = "doc"

        lifecycle = stage if stage is not None else "planning"
        if platform_approved and doc_stage != "approved":
            ap = task["approval_prs"][0]
            conflicts.append(
                {
                    "field": "approval",
                    "doc_value": doc_value,
                    "platform_value": f"PR #{ap['number']} merged",
                    "resolution": "platform",
                    "evidence": [ap["id"]],
                }
            )
        if lifecycle == "done":
            if not task["gates"] or gate_verdict is None:
                missing.append("gate")
            if not task["evidence"]:
                missing.append("evidence")
        for d in task["decisions"]:
            d["status"] = "approved" if platform_approved else "pending"
            d["provenance"] = "derived" if platform_approved else "doc"
        blockers: list[dict[str, Any]] = []
        for d in sorted(task["decisions"], key=lambda x: x["num"]):
            if d.get("status") == "pending":
                blockers.append(
                    {
                        "id": d["id"],
                        "text": truncate_title(d["title"]),
                        "source": task["plan_rel"],
                    }
                )
        task["lifecycle"] = lifecycle
        task["status"] = status
        task["provenance"] = provenance
        task["conflicts"] = conflicts
        task["missing"] = missing
        task["blockers"] = blockers
        task["platform_stage"] = stage
        task["platform_evidence"] = evidence
        task["latest_review_verdict"] = review_verdict
        task["latest_gate_verdict"] = gate_verdict
        task["modules"] = {}

    # -- phase 2: create nodes ----------------------------------------------

    def build(self) -> dict[str, Any]:
        self._discover()
        self._create_nodes()
        self._finalize()
        view = self._assemble()
        errors = validate_view_model(view)
        if errors:
            raise ValueError("invalid view model: " + "; ".join(errors[:5]))
        return view

    def _create_nodes(self) -> None:
        # root
        root = self._add_node(
            self.root_id,
            "project",
            f"{self.name} · {self.goal_title}",
            status="active",
            parent_id=None,
            sort_key=(0, 0, ""),
            bucket="root",
            label=self.name,
            provenance="derived",
        )
        root["position"]["path"] = [self.root_id]
        # project root sources = goal sources (read-only references)
        for src in self.goal_sources:
            self._attach_source(root, dict(src), [])
        # goal
        goal = self._add_node(
            self.goal_id,
            "goal",
            self.goal_title,
            status="defined" if self.goal_existing else "unknown",
            parent_id=self.root_id,
            sort_key=(0, 0, ""),
            bucket="goal",
            label="项目定位",
            provenance="doc",
            missing=list(self.goal_missing),
        )
        for src in self.goal_sources:
            self._attach_source(goal, dict(src), [])
        if not self.goal_existing and "goal" not in goal["missing"]:
            goal["missing"].append("goal")
        if self.knowledge_entries:
            kb = self._add_node(
                f"{self.goal_id}/g:knowledge",
                "group",
                "知识",
                status=f"{len(self.knowledge_entries)} entries",
                parent_id=self.goal_id,
                sort_key=(0, 0, ""),
                bucket="knowledge",
                label="知识",
            )
            for k in self.knowledge_entries:
                kn = self._add_node(
                    k["id"],
                    "knowledge",
                    k["title"],
                    status="documented",
                    parent_id=kb["id"],
                    sort_key=(0, self._num_suffix(k["id"]), k["id"]),
                    bucket="knowledge",
                    label="知识条目",
                    provenance="doc",
                )
                if k.get("has_index") and self.index_rel:
                    self._attach_doc(
                        kn, self.index_rel, host="project", label="INDEX", anchor=k["anchor"]
                    )
                if k.get("file_rel") and (self.project_root / k["file_rel"]).exists():
                    self._attach_doc(kn, k["file_rel"], host="project", label="KNOWLEDGE")

        # milestones
        if self.milestones_all:
            mb = self._add_node(
                f"{self.root_id}/g:milestones",
                "group",
                "里程碑",
                status=f"{len(self.milestones_all)} items",
                parent_id=self.root_id,
                sort_key=(1, 0, ""),
                bucket="milestones",
                label="里程碑",
            )
            for ms in sorted(
                self.milestones_all,
                key=lambda x: (self._task_sort_key(x["task_id"]), x["num"], x["id"]),
            ):
                mn = self._add_node(
                    ms["id"],
                    "milestone",
                    ms["title"],
                    status="planned",
                    parent_id=mb["id"],
                    sort_key=(self._task_sort_key(ms["task_id"]), ms["num"], ms["id"]),
                    bucket="milestones",
                    label=f"{ms['task_id']} 里程碑",
                    milestone_id=ms["id"],
                    provenance="doc",
                )
                task = self.tasks[ms["task_id"]]
                rel = task.get("plan_rel")
                if rel:
                    self._attach_doc(
                        mn,
                        rel,
                        host="project" if self.kind == "product" else "team",
                        label="PLAN",
                    )

        # tasks bucket + task nodes
        if self.task_order:
            tb = self._add_node(
                f"{self.root_id}/g:tasks",
                "group",
                "任务",
                status=f"{len(self.task_order)} items",
                parent_id=self.root_id,
                sort_key=(2, 0, ""),
                bucket="tasks",
                label="任务",
            )
            for tid in self.task_order:
                task = self.tasks[tid]
                tn = self._add_node(
                    tid,
                    "task",
                    task["title"],
                    status=task["status"],
                    lifecycle=task["lifecycle"],
                    parent_id=tb["id"],
                    sort_key=self._task_sort_key(tid),
                    bucket="tasks",
                    label=task.get("position_label") or task["title"],
                    provenance=task["provenance"],
                    conflicts=task["conflicts"],
                    missing=task["missing"],
                    blockers=task["blockers"],
                )
                self._attach_task_sources(tn, task)
                self._create_task_children(tn, task)

        # root decisions (pending summary)
        self._create_root_decisions()
        # root risks
        if self.risk_entries:
            rb = self._add_node(
                f"{self.root_id}/g:risks",
                "group",
                "风险",
                status=f"{len(self.risk_entries)} risks",
                parent_id=self.root_id,
                sort_key=(4, 0, ""),
                bucket="risks",
                label="风险",
            )
            for r in self.risk_entries:
                rn = self._add_node(
                    r["id"],
                    "risk",
                    r["title"],
                    status=r["status"],
                    parent_id=rb["id"],
                    sort_key=(r.get("order", r["num"]), r["id"]),
                    bucket="risks",
                    label="项目风险",
                    provenance=r["provenance"],
                )
                if r.get("rel"):
                    self._attach_doc(
                        rn,
                        r["rel"],
                        host="project" if self.kind == "product" else "team",
                        label="RISKS",
                    )
                if r.get("has_index") and self.index_rel:
                    self._attach_doc(
                        rn, self.index_rel, host="project", label="INDEX", anchor=r["anchor"]
                    )
        # root platform bucket
        self._create_platform_bucket()

    def _num_suffix(self, ident: str) -> int:
        m = re.search(r"(\d+)$", ident)
        return int(m.group(1)) if m else 0

    def _attach_task_sources(self, tn: dict[str, Any], task: dict[str, Any]) -> None:
        host = "project" if self.kind == "product" else "team"
        if task.get("rel"):
            self._attach_doc(
                tn,
                task["rel"],
                host=host,
                label="任务卡" if self.kind == "product" else "PLAN",
            )
        if self.kind == "product" and self.index_rel:
            self._attach_doc(
                tn,
                self.index_rel,
                host="project",
                label="INDEX",
                anchor=task.get("index_anchor") or "",
            )
        if task.get("plan_rel") and task["plan_rel"] != task.get("rel"):
            self._attach_doc(tn, task["plan_rel"], host=host, label="PLAN")
        for adr_rel in task.get("adr_rels") or []:
            self._attach_doc(tn, adr_rel, host=host, label="ADR")
        for link_rel in task.get("links") or []:
            if self.kind == "product":
                self._attach_doc(tn, link_rel, host="project", label=link_rel.rstrip("/"))

    def _ensure_task_bucket(
        self, task_node: dict[str, Any], task_id: str, name: str, order: int, title: str, status: str
    ) -> dict[str, Any]:
        bid = f"{task_id}/g:{name}"
        if bid not in self.nodes:
            self._add_node(
                bid,
                "group",
                title,
                status=status,
                parent_id=task_node["id"],
                sort_key=(order, 0, ""),
                bucket=name,
                label=title,
            )
        return self.nodes[bid]

    def _create_task_children(self, tn: dict[str, Any], task: dict[str, Any]) -> None:
        host = "project" if self.kind == "product" else "team"
        tid = task["id"]
        label = task.get("position_label") or task["title"]
        # position bucket (always)
        pos_label = self._position_label(task)
        pb = self._add_node(
            f"{tid}/g:position",
            "group",
            f"位置：{pos_label}",
            status=task["lifecycle"] or "unknown",
            parent_id=tn["id"],
            sort_key=(0, 0, ""),
            bucket="position",
            label=pos_label,
            blockers=task["blockers"],
        )
        tn["position"]["label"] = pos_label
        # slices
        if task["slices"]:
            sb = self._ensure_task_bucket(
                tn, tid, "slices", 1, "切片", f"{len(task['slices'])} slices"
            )
            for key in sorted(task["slices"], key=slice_key_sort):
                sl = task["slices"][key]
                sn = self._add_node(
                    sl["id"],
                    "slice",
                    sl["title"],
                    status=sl["status"],
                    lifecycle=sl["lifecycle"],
                    parent_id=sb["id"],
                    sort_key=(slice_key_sort(key), sl["id"]),
                    bucket="slices",
                    label=pos_label,
                    milestone_id=sl.get("milestone_id"),
                    provenance=sl["provenance"],
                    depends_on=sl["depends_on"],
                    missing=sl["missing"],
                )
                if sl.get("in_index") and self.index_rel:
                    self._attach_doc(
                        sn, self.index_rel, host="project", label="INDEX", anchor=sl["anchor"]
                    )
                if task.get("plan_rel"):
                    self._attach_doc(sn, task["plan_rel"], host=host, label="PLAN")
                for pr in sl.get("prs") or []:
                    if pr["classification"] == "code":
                        src, probs = self._make_pr_source(pr)
                        self._attach_source(sn, src, probs)
        # decisions (+ meta ADR decision nodes)
        decision_nodes: list[dict[str, Any]] = []
        if self.kind == "product":
            decision_nodes = list(task["decisions"].values())
        else:
            decision_nodes = list(task["decisions"]) + [
                {**a, "kind_hint": "adr"} for a in task.get("adr_docs") or []
            ]
        if decision_nodes:
            db = self._ensure_task_bucket(
                tn, tid, "decisions", 2, "决策", f"{len(decision_nodes)} decisions"
            )
            for d in decision_nodes:
                if d.get("kind_hint") == "adr":
                    dn = self._add_node(
                        d["id"],
                        "decision",
                        d["title"],
                        status=d["status"],
                        parent_id=db["id"],
                        sort_key=(1, 0, d["id"]),
                        bucket="decisions",
                        label=pos_label,
                        provenance="doc",
                    )
                    self._attach_doc(dn, d["rel"], host=host, label="ADR")
                    continue
                anchor = d.get("anchor") or ""
                dn = self._add_node(
                    d["id"],
                    "decision",
                    d["title"],
                    status=d.get("status") or "pending",
                    parent_id=db["id"],
                    sort_key=(0, d["num"], d["id"]),
                    bucket="decisions",
                    label=pos_label,
                    provenance=d.get("provenance", "doc"),
                )
                if d.get("in_index") and self.index_rel:
                    self._attach_doc(dn, self.index_rel, host="project", label="INDEX", anchor=anchor)
                if task.get("plan_rel"):
                    self._attach_doc(dn, task["plan_rel"], host=host, label="PLAN")
                if not dn["sources"] and task.get("rel"):
                    self._attach_doc(dn, task["rel"], host=host, label="任务卡")
        # acceptance
        if task["acceptance"]:
            latest_gate = task["gates"][-1] if task["gates"] else None
            gate_results = parse_gate_item_results(latest_gate["text"]) if latest_gate else {}
            ab = self._ensure_task_bucket(
                tn, tid, "acceptance", 3, "验收", f"{len(task['acceptance'])} items"
            )
            for acc in task["acceptance"]:
                num = acc["num"]
                result = gate_results.get(num)
                if latest_gate and result in ("pass", "fail"):
                    status = result
                    prov = "fact"
                else:
                    status = "pending"
                    prov = "doc"
                an = self._add_node(
                    f"{tid}/A{num}",
                    "acceptance",
                    acc["title"],
                    status=status,
                    parent_id=ab["id"],
                    sort_key=(num, f"{tid}/A{num}"),
                    bucket="acceptance",
                    label=pos_label,
                    provenance=prov,
                )
                if task.get("rel"):
                    self._attach_doc(
                        an,
                        task["rel"],
                        host=host,
                        label="任务卡" if self.kind == "product" else "PLAN",
                    )
                if status in ("pass", "fail") and latest_gate:
                    self._attach_doc(an, latest_gate["rel"], host=host, label="GATE")
        # reviews
        if task["reviews"]:
            rb = self._ensure_task_bucket(
                tn, tid, "reviews", 4, "评审", f"{len(task['reviews'])} reviews"
            )
            for rv in task["reviews"]:
                status = rv["verdict"] or "unknown"
                rn = self._add_node(
                    rv["id"],
                    "review",
                    rv["title"],
                    status=status,
                    parent_id=rb["id"],
                    sort_key=(rv["round"], rv["id"]),
                    bucket="reviews",
                    label=pos_label,
                    provenance="fact",
                    missing=[] if rv["verdict"] else ["verdict"],
                )
                self._attach_doc(rn, rv["rel"], host=rv["host"], label="REVIEW")
        # gates
        if task["gates"]:
            gb = self._ensure_task_bucket(
                tn, tid, "gates", 5, "门禁", f"{len(task['gates'])} gates"
            )
            for gt in task["gates"]:
                status = gt["verdict"] or "unknown"
                gn = self._add_node(
                    gt["id"],
                    "gate",
                    gt["title"],
                    status=status,
                    parent_id=gb["id"],
                    sort_key=(0, gt["id"]),
                    bucket="gates",
                    label=pos_label,
                    provenance="fact",
                    missing=[] if gt["verdict"] else ["verdict"],
                )
                self._attach_doc(gn, gt["rel"], host=gt["host"], label="GATE")
        # evidence
        if task["evidence"]:
            eb = self._ensure_task_bucket(
                tn, tid, "evidence", 6, "证据", f"{len(task['evidence'])} files"
            )
            ev_dir_rel = task["evidence"][0]["dir_rel"]
            ev_host = task["evidence"][0]["host"]
            dir_node = self._add_node(
                f"{tid}/evidence",
                "evidence",
                f"{tid} 证据目录",
                status=f"{len(task['evidence'])} files",
                parent_id=eb["id"],
                sort_key=(0, f"{tid}/evidence"),
                bucket="evidence",
                label=pos_label,
                provenance="fact",
            )
            self._attach_doc(
                dir_node,
                ev_dir_rel,
                host=ev_host,
                label="evidence",
                source_type="evidence",
                is_dir=True,
            )
            for ev in task["evidence"]:
                fn = self._add_node(
                    ev["id"],
                    "evidence",
                    ev["filename"],
                    status="present",
                    parent_id=dir_node["id"],
                    sort_key=(ev["rel"], ev["id"]),
                    bucket="evidence",
                    label=pos_label,
                    provenance="fact",
                )
                self._attach_doc(
                    fn,
                    ev["rel"],
                    host=ev["host"],
                    label=ev["filename"],
                    source_type="evidence",
                )
        # modules
        if task["modules"]:
            mb = self._ensure_task_bucket(
                tn, tid, "modules", 7, "模块", f"{len(task['modules'])} modules"
            )
            for path in sorted(task["modules"]):
                mod = task["modules"][path]
                slug = path.replace("/", "-")
                mid = f"{tid}/module/{slug}"
                mn = self._add_node(
                    mid,
                    "module",
                    path,
                    status="merged",
                    parent_id=mb["id"],
                    sort_key=(path, mid),
                    bucket="modules",
                    label=pos_label,
                    provenance="fact",
                )
                source, problems = self.checker.doc(
                    path,
                    host="project",
                    label=path,
                    source_type="test" if path.startswith("tests/") or "/tests/" in path else "url",
                )
                source["meta"] = {
                    "prs": sorted(mod["prs"]),
                    "merge_commit_sha": short_sha(mod.get("merge_commit_sha")),
                }
                self._attach_source(mn, source, problems)
        # mapped prs + releases
        mapped_prs = sorted(task["prs"], key=lambda x: x["number"])
        mapped_releases = sorted(task["releases"], key=lambda x: x["tag"])
        if mapped_prs or mapped_releases:
            prb = self._ensure_task_bucket(
                tn, tid, "prs", 8, "PR / Release", f"{len(mapped_prs)} PR · {len(mapped_releases)} release"
            )
            for pr in mapped_prs:
                self._create_pr_node(pr, prb["id"], "prs", pos_label)
            for rel in mapped_releases:
                self._create_release_node(rel, prb["id"], "prs", pos_label)

    def _position_label(self, task: dict[str, Any]) -> str:
        if self.kind == "meta":
            if task.get("platform_approved"):
                return f"PLAN 批准 → {task.get('short') or task['id']}"
            return f"计划 → {task.get('short') or task['id']}"
        descriptor = (self.index_data.get("goal_bullets") or {}).get(task["id"], "")
        if not descriptor:
            descriptor = task["title"]
        label = clean_phrase(descriptor)
        if task.get("plan_rel"):
            plan_stem = Path(task["plan_rel"]).stem
            label = f"{label} → {plan_stem}" if label else plan_stem
        return label

    def _make_pr_source(self, pr: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        meta = {
            "number": pr["number"],
            "state": pr["state"],
            "merged": pr["merged"],
            "merged_by": pr.get("merged_by"),
            "merge_commit_sha": short_sha(pr.get("merge_commit_sha")),
            "head_sha": short_sha(pr.get("head_sha")),
            "base": pr.get("base"),
            "head": pr.get("head"),
            "classification": pr["classification"],
            "files_count": len(pr["files"]),
            "files_truncated": pr["files_truncated"],
        }
        if pr.get("ambiguous_tasks"):
            meta["ambiguous_tasks"] = list(pr["ambiguous_tasks"])
        return self.checker.platform(
            source_type="github_pr",
            label=f"PR #{pr['number']}",
            url=pr.get("html_url"),
            repo=self.repo,
            sha=pr.get("merge_commit_sha") or pr.get("head_sha"),
            meta=meta,
        )

    def _create_pr_node(
        self, pr: dict[str, Any], parent_id: str, bucket: str, label: str
    ) -> dict[str, Any]:
        title = truncate_title(f"#{pr['number']} {pr.get('title') or 'PR'}")
        missing: list[str] = []
        if not pr["files_known"] or pr["classification"] == "unknown":
            missing.append("files")
        if pr.get("ambiguous_tasks"):
            missing.append("ambiguous_task_mapping")
        # A PR node is created exactly once per view (M3); if it was already attached,
        # keep the canonical parent instead of raising duplicate node id.
        if pr["id"] in self.nodes:
            node = self.nodes[pr["id"]]
            for token in missing:
                if token not in node["missing"]:
                    node["missing"].append(token)
            return node
        node = self._add_node(
            pr["id"],
            "pr",
            title,
            status=pr["state_label"],
            parent_id=parent_id,
            sort_key=(0, pr["number"], pr["id"]),
            bucket=bucket,
            label=label,
            provenance="fact",
            missing=missing,
        )
        source, problems = self._make_pr_source(pr)
        self._attach_source(node, source, problems)
        return node

    def _create_release_node(
        self, rel: dict[str, Any], parent_id: str, bucket: str, label: str
    ) -> dict[str, Any]:
        missing: list[str] = []
        if not rel.get("commit_sha"):
            missing.append("commit_sha")
        if rel.get("ambiguous_tasks"):
            missing.append("ambiguous_task_mapping")
        if rel["id"] in self.nodes:
            node = self.nodes[rel["id"]]
            for token in missing:
                if token not in node["missing"]:
                    node["missing"].append(token)
            return node
        node = self._add_node(
            rel["id"],
            "release",
            f"release {rel['tag']}",
            status=f"released:{rel['tag']}",
            parent_id=parent_id,
            sort_key=(1, 0, rel["id"]),
            bucket=bucket,
            label=label,
            provenance="fact",
            missing=missing,
        )
        meta = {
            "tag_name": rel["tag"],
            "name": rel.get("name"),
            "target_commitish": rel.get("target_commitish"),
            "commit_sha": short_sha(rel.get("commit_sha")),
            "published_at": rel.get("published_at"),
            "created_at": rel.get("created_at"),
        }
        if rel.get("ambiguous_tasks"):
            meta["ambiguous_tasks"] = list(rel["ambiguous_tasks"])
        source, problems = self.checker.platform(
            source_type="github_release",
            label=f"release {rel['tag']}",
            url=rel.get("html_url"),
            repo=self.repo,
            sha=rel.get("commit_sha"),
            meta=meta,
        )
        self._attach_source(node, source, problems)
        if rel.get("commit_sha"):
            full_sha = str(rel["commit_sha"])
            cid = rel["commit_id"]
            # Create the commit node exactly once, under the canonical release (M3);
            # releases sharing a commit sha still get their own release node.
            if self.commit_canonical_owner.get(cid) == rel["id"] and cid not in self.nodes:
                cnode = self._add_node(
                    cid,
                    "commit",
                    f"{short_sha(full_sha)} · release commit",
                    status="commit",
                    parent_id=node["id"],
                    sort_key=(0, 0, cid),
                    bucket=bucket,
                    label=label,
                    provenance="fact",
                )
                curl = github_commit_url(self.repo, full_sha)
                valid = is_github_repo_url(curl, self.repo)
                csrc = {
                    "type": "git_commit",
                    "label": f"commit {short_sha(full_sha)}",
                    "path": "",
                    "anchor": "",
                    "url": curl,
                    "exists": bool(valid),
                    "repo": self.repo,
                    "sha": short_sha(full_sha),
                    "meta": {"message": "release commit"},
                }
                if not valid:
                    self.checker._add_issue("", "", self.repo, curl, "url_mismatch")
                self._attach_source(cnode, csrc, [] if valid else ["url"])
        return node

    def _create_root_decisions(self) -> None:
        summaries: list[dict[str, Any]] = []
        for tid in self.task_order:
            task = self.tasks[tid]
            pending = [
                d for d in (
                    task["decisions"].values() if isinstance(task["decisions"], dict) else task["decisions"]
                )
                if d.get("status") == "pending"
            ]
            if not pending:
                continue
            pending.sort(key=lambda d: (d.get("num", 0), d.get("id", "")))
            sources: list[dict[str, Any]] = []
            if task.get("rel"):
                host = "project" if self.kind == "product" else "team"
                sources.append(
                    self.checker.doc(task["rel"], host=host, label="任务卡" if self.kind == "product" else "PLAN")[0]
                )
            blockers = [
                {
                    "id": d["id"],
                    "text": truncate_title(d["title"]),
                    "source": task["plan_rel"] if task.get("plan_rel") else (self.index_rel or task.get("rel") or ""),
                }
                for d in pending
            ]
            summaries.append(
                {
                    "task_id": tid,
                    "title": f"{tid} · {len(pending)} 项待决定",
                    "status": "pending",
                    "sources": sources,
                    "blockers": blockers,
                }
            )
        if not summaries:
            return
        db = self._add_node(
            f"{self.root_id}/g:decisions",
            "group",
            "待决定",
            status=f"{sum(len(s['blockers']) for s in summaries)} pending",
            parent_id=self.root_id,
            sort_key=(3, 0, ""),
            bucket="decisions",
            label="待决定",
        )
        for s in sorted(summaries, key=lambda x: self._task_sort_key(x["task_id"])):
            sid = f"{self.root_id}/g:decisions/{s['task_id']}"
            sn = self._add_node(
                sid,
                "group",
                s["title"],
                status="pending",
                parent_id=db["id"],
                sort_key=(self._task_sort_key(s["task_id"]), 0, sid),
                bucket="decisions",
                label="待决定",
                blockers=s["blockers"],
            )
            for src in s["sources"]:
                self._attach_source(sn, dict(src), [])

    def _create_platform_bucket(self) -> None:
        mapped_pr_ids = {
            pr["id"] for tid in self.task_order for pr in self.tasks[tid]["prs"]
        }
        mapped_rel_ids = {
            rel["id"] for tid in self.task_order for rel in self.tasks[tid]["releases"]
        }
        unmapped_prs = [pr for pr in self.prs if pr["id"] not in mapped_pr_ids]
        unmapped_rels = [rel for rel in self.releases if rel["id"] not in mapped_rel_ids]
        merged_n = sum(1 for p in self.prs if p["merged"])
        open_n = sum(1 for p in self.prs if not p["merged"] and p["state_label"] == "open")
        latest_tag = self.releases[-1]["tag"] if self.releases else "none"
        missing = ["platform_evidence"] if self.platform_status != "ok" else []
        pb = self._add_node(
            f"{self.root_id}/g:platform",
            "group",
            "平台概览",
            status=(
                f"merged:{merged_n} open:{open_n} release:{latest_tag}"
                if self.platform_status == "ok"
                else "unavailable"
            ),
            parent_id=self.root_id,
            sort_key=(5, 0, ""),
            bucket="platform",
            label="平台",
            missing=missing,
        )
        for pr in unmapped_prs:
            self._create_pr_node(pr, pb["id"], "platform", "未映射")
        for rel in unmapped_rels:
            self._create_release_node(rel, pb["id"], "platform", "未映射")

    # -- finalize & assemble ------------------------------------------------

    def _finalize(self) -> None:
        # sort children recursively by stored sort key
        def walk(node_id: str) -> None:
            children = self._children.get(node_id, [])
            ordered = sorted(children, key=lambda cid: (self._sort.get(cid, (0, 0, "")), cid))
            self.nodes[node_id]["children"] = ordered
            for idx, cid in enumerate(ordered):
                self.nodes[cid]["order"] = idx
                walk(cid)

        self.nodes[self.root_id]["order"] = 0
        walk(self.root_id)
        # compute positions path + validate milestone refs
        for nid, node in self.nodes.items():
            chain: list[str] = []
            cur: str | None = nid
            seen: set[str] = set()
            while cur is not None:
                if cur in seen:
                    break
                seen.add(cur)
                chain.append(cur)
                cur = self.nodes[cur]["parent_id"] if cur in self.nodes else None
            chain.reverse()
            node["position"]["path"] = chain
            node["position"]["parent_id"] = node["parent_id"]
            node["as_of"] = self.as_of
            node["head"] = self.head
            # dedupe missing preserving order
            node["missing"] = list(dict.fromkeys(node["missing"]))

    def _assemble(self) -> dict[str, Any]:
        issues = sorted(
            self.checker.issues,
            key=lambda x: (x["reason"], x["path"], x["anchor"], x["repo"], x["url"]),
        )
        meta = {
            "as_of": self.as_of,
            "generated_at": self.generated_at,
            "head": self.head,
            "team_head": self.team_head,
            "facts_path": self.facts_path,
            "facts_replay": self.facts_replay,
            "platform_status": self.platform_status,
            "link_issues": issues,
            "missing": list(self.meta_missing),
            "polish": {"enabled": False, "status": "disabled"},
        }
        project = {
            "name": self.name,
            "kind": self.kind,
            "repo": self.repo,
            "default_branch": self.default_branch,
            "release_branch": self.release_branch,
            "local_dir": self.local_dir,
            "team_repo": self.team_repo,
            "as_of": self.as_of,
            "head": self.head,
        }
        # nodes mapping sorted by id for deterministic dict iteration
        nodes = {nid: self.nodes[nid] for nid in sorted(self.nodes)}
        return {
            "schema_version": SCHEMA_VERSION,
            "meta": meta,
            "project": project,
            "root_id": self.root_id,
            "nodes": nodes,
        }


# ---------------------------------------------------------------------------
# schema validation + serialization
# ---------------------------------------------------------------------------


def validate_view_model(view: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(view, dict):
        return ["view must be an object"]
    for key in ("schema_version", "meta", "project", "root_id", "nodes"):
        if key not in view:
            errors.append(f"missing top-level key: {key}")
    if errors:
        return errors
    if view["schema_version"] != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    meta = view["meta"]
    project = view["project"]
    nodes = view["nodes"]
    if not isinstance(meta, dict):
        errors.append("meta must be object")
        return errors
    for key in (
        "as_of",
        "generated_at",
        "head",
        "team_head",
        "platform_status",
        "facts_replay",
        "link_issues",
        "polish",
    ):
        if key not in meta:
            errors.append(f"meta missing key: {key}")
    if not isinstance(meta.get("as_of"), str) or not meta.get("as_of"):
        errors.append("meta.as_of must be non-empty string")
    if not isinstance(meta.get("generated_at"), str) or not meta.get("generated_at"):
        errors.append("meta.generated_at must be non-empty string")
    if not isinstance(meta.get("head"), str) or not meta.get("head"):
        errors.append("meta.head must be non-empty string")
    team_head = meta.get("team_head")
    if team_head is not None and (not isinstance(team_head, str) or not team_head):
        errors.append("meta.team_head must be non-empty string or null")
    if meta.get("platform_status") not in ("ok", "unavailable"):
        errors.append("meta.platform_status must be ok|unavailable")
    if "missing" in meta and (
        not isinstance(meta["missing"], list) or not all(isinstance(x, str) for x in meta["missing"])
    ):
        errors.append("meta.missing must be list[str]")
    if not isinstance(meta.get("facts_replay"), bool):
        errors.append("meta.facts_replay must be bool")
    if not isinstance(meta.get("link_issues"), list):
        errors.append("meta.link_issues must be list")
    polish = meta.get("polish")
    if not isinstance(polish, dict) or "enabled" not in polish or "status" not in polish:
        errors.append("meta.polish must be {enabled,status}")
    elif polish.get("enabled"):
        errors.append("S1 does not support enabled polish")
    if not isinstance(project, dict):
        errors.append("project must be object")
        return errors
    for key in ("name", "kind", "repo", "default_branch", "as_of", "head"):
        if key not in project:
            errors.append(f"project missing key: {key}")
    if project.get("kind") not in ("product", "meta"):
        errors.append("project.kind must be product|meta")
    if not isinstance(nodes, dict) or not nodes:
        errors.append("nodes must be non-empty object")
        return errors
    root_id = view.get("root_id")
    if root_id not in nodes:
        errors.append(f"root_id not in nodes: {root_id}")
        return errors
    if not isinstance(meta.get("link_issues"), list):
        return errors
    for issue in meta["link_issues"]:
        if not isinstance(issue, dict):
            errors.append("link_issues entries must be objects")
            continue
        for key in ("path", "anchor", "repo", "url", "reason"):
            if key not in issue:
                errors.append("link_issue missing key: " + key)
    # node checks
    for nid, node in nodes.items():
        prefix = f"node {nid}: "
        if not isinstance(node, dict):
            errors.append(prefix + "must be object")
            continue
        if node.get("id") != nid:
            errors.append(prefix + "id must match key")
        missing_fields = NODE_FIELDS - set(node)
        if missing_fields:
            errors.append(prefix + "missing fields: " + ",".join(sorted(missing_fields)))
            continue
        extra = set(node) - NODE_FIELDS - {"original_title", "source_refs"}
        if extra:
            errors.append(prefix + "unexpected fields: " + ",".join(sorted(extra)))
        kind = node["kind"]
        if kind not in NODE_KINDS:
            errors.append(prefix + f"invalid kind: {kind}")
        title = node["title"]
        if not isinstance(title, str) or not title or "\n" in title:
            errors.append(prefix + "title must be non-empty single line")
        elif len(title) > TITLE_MAX:
            errors.append(prefix + f"title exceeds {TITLE_MAX} chars")
        lc = node["lifecycle"]
        if lc is not None:
            if lc not in LIFECYCLES:
                errors.append(prefix + f"invalid lifecycle: {lc}")
            if kind not in ("task", "slice"):
                errors.append(prefix + "lifecycle only valid for task/slice")
        if not isinstance(node["status"], str) or not node["status"]:
            errors.append(prefix + "status must be non-empty string")
        if node["provenance"] not in PROVENANCES:
            errors.append(prefix + f"invalid provenance: {node['provenance']}")
        if node["provenance"] == "llm":
            if not node.get("original_title") or not isinstance(node.get("source_refs"), list):
                errors.append(prefix + "llm provenance requires original_title/source_refs")
        if node["as_of"] != meta["as_of"]:
            errors.append(prefix + "as_of must match meta.as_of")
        if node["head"] != meta["head"]:
            errors.append(prefix + "head must match meta.head")
        if not isinstance(node["order"], int) or node["order"] < 0:
            errors.append(prefix + "order must be non-negative int")
        # children / parent
        if not isinstance(node["children"], list):
            errors.append(prefix + "children must be list")
        else:
            if len(set(node["children"])) != len(node["children"]):
                errors.append(prefix + "duplicate children")
            for child_id in node["children"]:
                if child_id not in nodes:
                    errors.append(prefix + f"unknown child: {child_id}")
                elif nodes[child_id].get("parent_id") != nid:
                    errors.append(prefix + f"child parent mismatch: {child_id}")
            for i, child_id in enumerate(node["children"]):
                if child_id in nodes and nodes[child_id].get("order") != i:
                    errors.append(prefix + f"child order mismatch: {child_id}")
        parent = node["parent_id"]
        if nid == root_id:
            if parent is not None:
                errors.append(prefix + "root parent_id must be null")
            if kind != "project":
                errors.append(prefix + "root kind must be project")
        else:
            if parent is None or parent not in nodes:
                errors.append(prefix + "parent_id missing/unknown")
            elif nid not in nodes[parent].get("children", []):
                errors.append(prefix + "not listed in parent children")
        # position
        pos = node["position"]
        if not isinstance(pos, dict):
            errors.append(prefix + "position must be object")
        else:
            for key in ("parent_id", "path", "bucket", "milestone_id", "label"):
                if key not in pos:
                    errors.append(prefix + f"position missing key: {key}")
            if pos.get("parent_id") != parent:
                errors.append(prefix + "position.parent_id mismatch")
            if pos.get("milestone_id") is not None and pos.get("milestone_id") not in nodes:
                errors.append(prefix + "position.milestone_id unknown")
            if not isinstance(pos.get("label"), str):
                errors.append(prefix + "position.label must be string")
            if not isinstance(pos.get("bucket"), str):
                errors.append(prefix + "position.bucket must be string")
            path = pos.get("path")
            if not isinstance(path, list) or not path:
                errors.append(prefix + "position.path must be non-empty list")
            else:
                # expected ancestor chain
                chain = [nid]
                cur = parent
                guard = 0
                while cur is not None and guard < len(nodes) + 2:
                    chain.append(cur)
                    cur = nodes.get(cur, {}).get("parent_id") if cur in nodes else None
                    guard += 1
                expected = list(reversed(chain))
                if path != expected:
                    errors.append(prefix + f"position.path mismatch (expected {expected})")
        # depends_on
        if not isinstance(node["depends_on"], list):
            errors.append(prefix + "depends_on must be list")
        else:
            for dep in node["depends_on"]:
                if dep not in nodes:
                    errors.append(prefix + f"depends_on unknown: {dep}")
                if dep == nid:
                    errors.append(prefix + "depends_on self")
        # sources
        sources = node["sources"]
        if not isinstance(sources, list):
            errors.append(prefix + "sources must be list")
        else:
            if kind not in ("group", "project") and not sources:
                errors.append(prefix + "non-group node needs >=1 source")
            for src in sources:
                if not isinstance(src, dict):
                    errors.append(prefix + "source must be object")
                    continue
                miss = SOURCE_FIELDS - set(src)
                if miss:
                    errors.append(prefix + "source missing fields: " + ",".join(sorted(miss)))
                    continue
                if src["type"] not in SOURCE_TYPES:
                    errors.append(prefix + f"invalid source type: {src['type']}")
                if not isinstance(src["exists"], bool) and src["exists"] is not None:
                    errors.append(prefix + "source exists must be bool")
                if not isinstance(src["url"], str) or not src["url"]:
                    errors.append(prefix + "source url must be non-empty")
                elif not re.match(r"^https://github\.com/[^/\s]+/[^/\s]+/", src["url"]):
                    errors.append(prefix + "source url must be a GitHub URL")
                if isinstance(src["repo"], str) and src["repo"]:
                    if isinstance(src["url"], str) and src["url"] and not is_github_repo_url(
                        src["url"], src["repo"]
                    ):
                        errors.append(prefix + "source url repo mismatch")
                as_text = src["path"] if isinstance(src["path"], str) else ""
                if as_text:
                    tail = src["url"].split(f"/{src['repo']}/", 1)[-1] if isinstance(src["url"], str) else ""
                    if not (tail.startswith("blob/") or tail.startswith("tree/")):
                        errors.append(prefix + "local source url must use /blob/ or /tree/")
                if src["exists"] is False and not meta.get("link_issues"):
                    errors.append(prefix + "source exists=false but meta.link_issues empty")
                if src["exists"] is False and src["url"] and not any(
                    iss.get("url") == src["url"] for iss in meta.get("link_issues", []) if isinstance(iss, dict)
                ):
                    errors.append(prefix + "source exists=false not recorded in link_issues")
                if not isinstance(src["meta"], dict):
                    errors.append(prefix + "source meta must be object")
        # conflicts
        if not isinstance(node["conflicts"], list):
            errors.append(prefix + "conflicts must be list")
        else:
            for c in node["conflicts"]:
                if not isinstance(c, dict):
                    errors.append(prefix + "conflict must be object")
                    continue
                for key in ("field", "doc_value", "platform_value", "resolution", "evidence"):
                    if key not in c:
                        errors.append(prefix + f"conflict missing key: {key}")
                if "resolution" in c and c["resolution"] != "platform":
                    errors.append(prefix + "conflict resolution must be platform")
                if "evidence" in c and not isinstance(c["evidence"], list):
                    errors.append(prefix + "conflict evidence must be list")
        if not isinstance(node["missing"], list) or not all(isinstance(x, str) for x in node["missing"]):
            errors.append(prefix + "missing must be list[str]")
        if not isinstance(node["blockers"], list):
            errors.append(prefix + "blockers must be list")
        else:
            for b in node["blockers"]:
                if not isinstance(b, dict):
                    errors.append(prefix + "blocker must be object")
                    continue
                for key in ("id", "text", "source"):
                    if key not in b:
                        errors.append(prefix + f"blocker missing key: {key}")
    # connectivity / cycles
    if root_id in nodes:
        reachable: set[str] = set()
        stack = [root_id]
        while stack:
            cur = stack.pop()
            if cur in reachable:
                continue
            reachable.add(cur)
            for cid in nodes.get(cur, {}).get("children", []):
                if cid in nodes:
                    stack.append(cid)
        if len(reachable) != len(nodes):
            errors.append(f"unreachable nodes from root: {sorted(set(nodes) - reachable)}")
    return errors


def serialize_view_model(view: dict[str, Any], *, indent: int = 2) -> str:
    """Canonical deterministic JSON serialization."""
    return json.dumps(view, ensure_ascii=False, indent=indent, sort_keys=True) + "\n"


def build_view_model(
    project: dict[str, Any],
    facts: dict[str, Any],
    *,
    product_root: str | Path | None = None,
    team_root: str | Path | None = None,
    check_links: bool = True,
    facts_path: str | None = None,
    facts_replay: bool = False,
    generated_at: str | None = None,
) -> dict[str, Any]:
    return ViewBuilder(
        project,
        facts,
        product_root=product_root,
        team_root=team_root,
        check_links=check_links,
        facts_path=facts_path,
        facts_replay=facts_replay,
        generated_at=generated_at,
    ).build()
