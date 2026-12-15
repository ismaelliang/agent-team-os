#!/usr/bin/env python3
"""Deterministic renderers for PLAN-VIEW-001 S2.

Pure functions for Markmap Markdown, 10-line text/delta, canonical JSON,
optional title-polish validation, offline HTML invocation (markmap-cli) and
runtime output path/prune helpers.

No network, no LLM, and no environment reads at import time. Runtime env reads:
MARKMAP_BIN inside discover_markmap_command(), and secret env values inside
_redact_secrets() only when redacting markmap stderr/stdout on failure.
"""
from __future__ import annotations

import copy
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import view_model  # noqa: E402

TITLE_MAX = view_model.TITLE_MAX
TEXT_LINE_WIDTH = 100
DEFAULT_DEPTH = 2
DEFAULT_FANOUT = 10
DEFAULT_KEEP = 20

# PLAN §1.3 生命周期图标；delta 变化行单独使用 🔄。
LIFECYCLE_ICONS = {
    "planning": "⏳",
    "ready": "🧭",
    "doing": "🔨",
    "review": "👀",
    "gate": "🚦",
    "done": "✅",
    "blocked": "⛔",
    "unknown": "❓",
}

CONFLICT_MARK = "⚠️"
MISSING_MARK = "❓"
PLATFORM_NOTE = "（以平台为准）"
_VIEW_PATHS_PREFIX = "完整 HTML/JSON："

STATUS_ICONS = {
    "pending": "⏳",
    "pass": "✅",
    "fail": "❌",
    "pass-with-issues": "⚠️",
    "no-blocking-issues": "✅",
    "blocked": "🛑",
    "approved": "✅",
    "resolved": "✅",
    "proposed": "❓",
    "merged": "✅",
    "open": "👀",
    "closed": "⚪",
    "released": "✅",
    "present": "✅",
    "commit": "📌",
    "documented": "📚",
    "planned": "🏁",
    "defined": "🎯",
    "active": "🟢",
}

KIND_ICONS = {
    "project": "🗂️",
    "goal": "🎯",
    "milestone": "🏁",
    "task": "📋",
    "slice": "🔹",
    "module": "🧩",
    "acceptance": "✅",
    "evidence": "📄",
    "review": "🔍",
    "gate": "🚦",
    "decision": "❓",
    "risk": "🛡️",
    "knowledge": "📚",
    "pr": "🔀",
    "release": "🏷️",
    "commit": "📌",
    "group": "📁",
    "unknown": "❓",
}

STATUS_WORDS = sorted(
    set(view_model.LIFECYCLES)
    | {
        "pending",
        "merged",
        "open",
        "closed",
        "released",
        "pass",
        "fail",
        "failed",
        "failure",
        "proposed",
        "approved",
        "accepted",
        "resolved",
        "present",
        "documented",
        "planned",
        "active",
        "defined",
        "pass-with-issues",
        "no-blocking-issues",
        "approved_design",
        "pr_open",
        "fixing_must_fix",
        "gate_pass_awaiting_merge",
        "rejected",
        "cancelled",
        "archived",
        "reopened",
    },
    key=len,
    reverse=True,
)

MARKMAP_INSTALL_HINT = (
    "Install markmap-cli locally (e.g. `npm install -g markmap-cli`) "
    "or set MARKMAP_BIN / --markmap-bin; no implicit `npx -y` network fallback."
)

PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
STAMP_RE = re.compile(r"^\d{8}-\d{6}$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


class RenderError(RuntimeError):
    """Raised when a rendered artifact (offline HTML) cannot be produced."""


class PolishError(ValueError):
    """Raised when title polish proposals violate PLAN-VIEW-001 §3.8."""


# ---------------------------------------------------------------------------
# 基础文本 / 图标 / 链接辅助
# ---------------------------------------------------------------------------


def lifecycle_icon(lifecycle: Any) -> str:
    """Icon for a lifecycle value; unknown/missing -> ❓."""
    if lifecycle is None:
        return LIFECYCLE_ICONS["unknown"]
    return LIFECYCLE_ICONS.get(str(lifecycle), LIFECYCLE_ICONS["unknown"])


def status_icon(status: Any) -> str:
    """Icon for a non-lifecycle status string."""
    s = "" if status is None else str(status).strip()
    low = s.lower()
    if low in STATUS_ICONS:
        return STATUS_ICONS[low]
    if low.startswith("released:"):
        return STATUS_ICONS["released"]
    base = low.split(":", 1)[0]
    if base in STATUS_ICONS:
        return STATUS_ICONS[base]
    return ""


def node_icon(node: dict[str, Any]) -> str:
    """Icon for a node: lifecycle icon first, then status, then kind."""
    if not isinstance(node, dict):
        return "❓"
    lc = node.get("lifecycle")
    if lc is not None:
        return lifecycle_icon(lc)
    icon = status_icon(node.get("status"))
    if icon:
        return icon
    kind = str(node.get("kind") or "unknown")
    return KIND_ICONS.get(kind, "•")


def _plain(value: Any, *, limit: int | None = None, fallback: str = "") -> str:
    """Single-line safe plain text (newlines/control chars collapsed)."""
    s = "" if value is None else str(value)
    s = _CONTROL_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        s = fallback
    if limit is not None and len(s) > limit:
        if limit <= 1:
            s = "…" if limit == 1 else ""
        else:
            s = s[: limit - 1].rstrip() + "…"
    return s


def _md_inline(value: Any, *, limit: int | None = None, fallback: str = "") -> str:
    """Escape text for inline Markdown (no raw HTML/links/line breaks)."""
    s = _plain(value, limit=limit, fallback=fallback)
    s = s.replace("\\", "\\\\")
    s = s.replace("`", "\\`")
    s = s.replace("[", "\\[").replace("]", "\\]")
    s = s.replace("<", "&lt;").replace(">", "&gt;")
    return s


def _clip_line(line: str, width: int = TEXT_LINE_WIDTH) -> str:
    s = _plain(line)
    if len(s) <= width:
        return s
    return s[: max(0, width - 1)].rstrip() + "…"


def _safe_url(url: Any) -> str:
    """Only render explicit http(s) URLs; encode Markdown-breaking chars."""
    if not isinstance(url, str):
        return ""
    s = url.strip()
    if not s or re.search(r"\s", s):
        return ""
    if not re.match(r"^https?://", s, re.I):
        return ""
    for ch, repl in (
        ("(", "%28"),
        (")", "%29"),
        ("<", "%3C"),
        (">", "%3E"),
        ('"', "%22"),
        ("[", "%5B"),
        ("]", "%5D"),
    ):
        s = s.replace(ch, repl)
    return s


def format_source_link(source: dict[str, Any]) -> str:
    """Render one node source as a Markdown link; missing links keep ❓."""
    if not isinstance(source, dict):
        return "❓ invalid-source"
    label = _md_inline(
        source.get("label") or source.get("path") or source.get("type") or "source",
        fallback="source",
    )
    url = _safe_url(source.get("url"))
    exists_missing = source.get("exists") is False
    if url:
        prefix = "❓ " if exists_missing else ""
        return f"{prefix}[{label}]({url})"
    # 不伪造链接：无合法 URL 时只保留标签并标缺失。
    return f"❓ {label}"


def _node_source_links(node: dict[str, Any]) -> list[str]:
    links = []
    for src in node.get("sources") or []:
        if isinstance(src, dict):
            links.append(format_source_link(src))
    return links


def _node_state_text(node: dict[str, Any]) -> str:
    lc = node.get("lifecycle")
    status = _plain(node.get("status"), fallback="unknown")
    if lc is not None:
        lc_s = _plain(lc, fallback="unknown")
        if status and status != lc_s:
            return f"{lc_s} ({status})"
        return lc_s
    return status or "unknown"


def _conflict_inline(conflict: Any) -> str:
    if not isinstance(conflict, dict):
        return f"conflict{PLATFORM_NOTE}"
    field = _plain(conflict.get("field"), fallback="conflict")
    doc_v = _plain(conflict.get("doc_value"), fallback="?")
    plat_v = _plain(conflict.get("platform_value"), fallback="?")
    return f"{field}: {doc_v}→{plat_v}{PLATFORM_NOTE}"


def _compact_conflict_values(conflicts: Any) -> str:
    """Compact `doc→platform` pairs for plain-text lines (N4)."""
    pairs: list[str] = []
    for conflict in conflicts or []:
        if not isinstance(conflict, dict):
            continue
        doc_v = _plain(conflict.get("doc_value"), fallback="?")
        plat_v = _plain(conflict.get("platform_value"), fallback="?")
        pairs.append(f"{doc_v}→{plat_v}")
    return "；".join(pairs)


def _conflict_marker(conflicts: Any, *, compact: bool) -> str:
    if compact:
        pairs = _compact_conflict_values(conflicts)
        if pairs:
            return f"{CONFLICT_MARK} {pairs}{PLATFORM_NOTE}"
    return f"{CONFLICT_MARK}{PLATFORM_NOTE}"


def _node_missing_tokens(node: dict[str, Any]) -> list[str]:
    out = []
    for token in node.get("missing") or []:
        s = _plain(token)
        if s:
            out.append(s)
    return out


def _blocker_ids(node: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for b in node.get("blockers") or []:
        if not isinstance(b, dict):
            continue
        bid = _plain(b.get("id") or b.get("text"), fallback="")
        if bid and bid not in seen:
            seen.add(bid)
            ids.append(bid)
    return ids


def _dep_ids(node: dict[str, Any]) -> list[str]:
    out = []
    for dep in node.get("depends_on") or []:
        s = _plain(dep)
        if s:
            out.append(s)
    return out


def _validate_view_basic(view: Any) -> None:
    if not isinstance(view, dict):
        raise ValueError("view must be a dict")
    for key in ("meta", "project", "nodes", "root_id"):
        if key not in view:
            raise ValueError(f"view missing required key: {key}")
    if not isinstance(view["nodes"], dict) or not view["nodes"]:
        raise ValueError("view.nodes must be a non-empty object")
    if view["root_id"] not in view["nodes"]:
        raise ValueError(f"view.root_id not in nodes: {view['root_id']}")


def _validate_depth(depth: Any) -> None:
    if depth == "all":
        return
    if isinstance(depth, bool) or not isinstance(depth, int) or depth < 0:
        raise ValueError("depth must be a non-negative int or 'all'")


def _validate_fanout(fanout: Any) -> None:
    if isinstance(fanout, bool) or not isinstance(fanout, int) or fanout < 1:
        raise ValueError("fanout must be an int >= 1")


def _validate_max_lines(max_lines: Any) -> None:
    if isinstance(max_lines, bool) or not isinstance(max_lines, int) or max_lines < 1:
        raise ValueError("max_lines must be an int >= 1")


def _validate_project_name(project: Any) -> str:
    if not isinstance(project, str) or not PROJECT_NAME_RE.match(project):
        raise ValueError(f"invalid project name: {project!r}")
    return project


def _validate_stamp(stamp: Any) -> str:
    if not isinstance(stamp, str) or not STAMP_RE.match(stamp):
        raise ValueError(f"stamp must match YYYYMMDD-HHMMSS: {stamp!r}")
    return stamp


def _tree_order(view: dict[str, Any]) -> list[str]:
    nodes = view.get("nodes") if isinstance(view, dict) else {}
    if not isinstance(nodes, dict):
        return []
    order: list[str] = []
    seen: set[str] = set()

    def walk(nid: str) -> None:
        if nid in seen or nid not in nodes:
            return
        seen.add(nid)
        order.append(nid)
        node = nodes.get(nid)
        if isinstance(node, dict):
            for child in node.get("children") or []:
                walk(str(child))

    root = view.get("root_id") if isinstance(view, dict) else None
    if isinstance(root, str):
        walk(root)
    for nid in sorted(nodes):
        if nid not in seen:
            walk(nid)
    return order


# ---------------------------------------------------------------------------
# Markmap Markdown
# ---------------------------------------------------------------------------


def _markmap_node_text(node: dict[str, Any]) -> str:
    nid = _md_inline(node.get("id"), fallback="?")
    title = _md_inline(node.get("title"), limit=TITLE_MAX, fallback="?")
    state = _md_inline(_node_state_text(node), fallback="unknown")
    parts = [f"{node_icon(node)} {nid} · {title} · {state}"]
    markers: list[str] = []
    for conflict in node.get("conflicts") or []:
        markers.append(f"{CONFLICT_MARK} {_md_inline(_conflict_inline(conflict))}")
    missing = _node_missing_tokens(node)
    if missing:
        markers.append(f"{MISSING_MARK} missing: " + ", ".join(_md_inline(m) for m in missing))
    blockers = _blocker_ids(node)
    if blockers:
        markers.append("待定: " + ", ".join(_md_inline(b) for b in blockers))
    deps = _dep_ids(node)
    if deps:
        markers.append("依赖: " + ", ".join(_md_inline(d) for d in deps))
    if markers:
        parts.append(" · ".join(markers))
    links = _node_source_links(node)
    if links:
        parts.append(" ".join(links))
    return " · ".join(parts)


def render_markmap(
    view: dict[str, Any],
    depth: int | str = DEFAULT_DEPTH,
    fanout: int = DEFAULT_FANOUT,
    node_id: str | None = None,
) -> str:
    """Render a Markmap-compatible Markdown tree.

    depth (root=0) defaults to 2; "all" renders the full tree. Each level shows
    at most `fanout` rows including one overflow row `… +N 项` when children
    exceed the limit. Unknown node_id raises ValueError.
    """
    _validate_view_basic(view)
    _validate_depth(depth)
    _validate_fanout(fanout)
    nodes = view["nodes"]
    start = view["root_id"] if node_id is None else node_id
    if not isinstance(start, str) or start not in nodes:
        raise ValueError(f"unknown node_id: {node_id}")

    lines: list[str] = []
    visiting: set[str] = set()

    def visit(nid: str, rel_depth: int) -> None:
        if nid in visiting:
            raise ValueError(f"cycle detected in view children at node: {nid}")
        node = nodes[nid]
        if not isinstance(node, dict):
            raise ValueError(f"node {nid} must be an object")
        text = _markmap_node_text(node)
        if rel_depth == 0:
            lines.append(f"# {text}")
        else:
            lines.append("  " * (rel_depth - 1) + f"- {text}")
        if depth != "all" and rel_depth >= depth:
            return
        raw_children = node.get("children") or []
        children: list[str] = []
        for child in raw_children:
            if child not in nodes:
                raise ValueError(f"node {nid} references unknown child: {child}")
            children.append(child)
        total = len(children)
        if total <= fanout:
            shown = children
        else:
            shown = children[: max(fanout - 1, 0)]
        visiting.add(nid)
        try:
            for child in shown:
                visit(child, rel_depth + 1)
        finally:
            visiting.discard(nid)
        if total > fanout:
            remaining = total - len(shown)
            overflow = (
                f"… +{remaining} 项（--node {_md_inline(nid)} "
                f"--fanout {total} 展开）"
            )
            lines.append("  " * rel_depth + f"- {overflow}")

    visit(start, 0)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 10 行文本 / 下钻 / delta
# ---------------------------------------------------------------------------


def _header_line(view: dict[str, Any]) -> str:
    project = view.get("project") if isinstance(view.get("project"), dict) else {}
    meta = view.get("meta") if isinstance(view.get("meta"), dict) else {}
    name = _plain(project.get("name"), fallback="unknown")
    as_of = _plain(meta.get("as_of"), fallback="?")
    head = _plain(meta.get("head") or project.get("head"), fallback="?")
    return _clip_line(f"{name} · 项目状态视图 · as_of {as_of} · {head}")


def _task_nodes(view: dict[str, Any]) -> list[dict[str, Any]]:
    nodes = view["nodes"]
    root = nodes.get(view["root_id"])
    root_children = list(root.get("children") or []) if isinstance(root, dict) else []
    task_groups = []
    for cid in root_children:
        node = nodes.get(cid)
        if not isinstance(node, dict) or node.get("kind") != "group":
            continue
        if _bucket_of(node) == "tasks":
            task_groups.append(node)
    if task_groups:
        out = []
        for cid in task_groups[0].get("children") or []:
            node = nodes.get(cid)
            if isinstance(node, dict) and node.get("kind") == "task":
                out.append(node)
        return out
    return [
        nodes[cid]
        for cid in root_children
        if isinstance(nodes.get(cid), dict) and nodes[cid].get("kind") == "task"
    ]


def _bucket_of(node: dict[str, Any]) -> str:
    pos = node.get("position") if isinstance(node.get("position"), dict) else {}
    bucket = pos.get("bucket")
    if isinstance(bucket, str) and bucket:
        return bucket
    nid = str(node.get("id") or "")
    if "/g:" in nid:
        return nid.rsplit("/g:", 1)[1]
    return ""


def _task_line(node: dict[str, Any]) -> str:
    base = (
        f"{node_icon(node)} {_plain(node.get('id'), fallback='?')} · "
        f"{_plain(node.get('title'), limit=TITLE_MAX, fallback='?')} · "
        f"{_node_state_text(node)}"
    )
    conflicts = node.get("conflicts") or []

    def assemble(compact_conflict: bool) -> str:
        extras: list[str] = []
        if conflicts:
            extras.append(_conflict_marker(conflicts, compact=compact_conflict))
        missing = _node_missing_tokens(node)
        if missing:
            extras.append(f"{MISSING_MARK} missing: " + ", ".join(missing))
        blockers = _blocker_ids(node)
        if blockers:
            extras.append(f"待定 {len(blockers)} 项")
        if extras:
            return base + " · " + " · ".join(extras)
        return base

    line = assemble(True)
    if conflicts and len(line) > TEXT_LINE_WIDTH:
        line = assemble(False)
    return _clip_line(line)


def _goal_line(view: dict[str, Any]) -> str:
    nodes = view["nodes"]
    goal = None
    for nid in _tree_order(view):
        node = nodes.get(nid)
        if isinstance(node, dict) and node.get("kind") == "goal":
            goal = node
            break
    if goal is None:
        return f"定位：{MISSING_MARK} 未找到目标节点"
    title = _plain(goal.get("title"), limit=TITLE_MAX, fallback="?")
    line = f"定位：{title}"
    missing = _node_missing_tokens(goal)
    if missing:
        line += f" · {MISSING_MARK} missing: " + ", ".join(missing)
    return _clip_line(line)


def _decpos_line(tasks: list[dict[str, Any]]) -> str:
    blocker_ids: list[str] = []
    seen: set[str] = set()
    positions: list[str] = []
    for task in tasks:
        for bid in _blocker_ids(task):
            if bid not in seen:
                seen.add(bid)
                blocker_ids.append(bid)
        pos = task.get("position") if isinstance(task.get("position"), dict) else {}
        label = _plain(pos.get("label"), fallback="")
        if not label or label in (_plain(task.get("title")), _plain(task.get("id"))):
            continue
        positions.append(f"{_plain(task.get('id'))} {label}")
    parts = []
    if blocker_ids:
        parts.append("待决定：" + ", ".join(blocker_ids) + f"（{len(blocker_ids)} 项）")
    else:
        parts.append("待决定：无")
    if positions:
        parts.append("位置：" + " · ".join(positions))
    return _clip_line(" · ".join(parts))


def _format_gates_reviews(
    gates: list[dict[str, Any]], reviews: list[dict[str, Any]]
) -> str:
    if not gates and not reviews:
        return ""
    gate_parts = [
        f"{node_icon(g)} {_plain(g.get('id'))} {_plain(g.get('status'))}" for g in gates
    ]
    review_parts = [
        f"{node_icon(r)} {_plain(r.get('id'))} {_plain(r.get('status'))}" for r in reviews
    ]
    body: list[str] = []
    if gate_parts:
        body.append(" · ".join(gate_parts))
    if review_parts:
        body.append(" → ".join(review_parts))
    if gate_parts and review_parts:
        prefix = "门禁/评审："
    elif gate_parts:
        prefix = "门禁："
    else:
        prefix = "评审："
    return _clip_line(prefix + " · ".join(body))


def _gates_reviews_line(view: dict[str, Any]) -> str:
    nodes = view["nodes"]
    gates: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    for nid in _tree_order(view):
        node = nodes.get(nid)
        if not isinstance(node, dict):
            continue
        if node.get("kind") == "gate":
            gates.append(node)
        elif node.get("kind") == "review":
            reviews.append(node)
    return _format_gates_reviews(gates, reviews)


def _platform_line(view: dict[str, Any]) -> str:
    nodes = view["nodes"]
    root = nodes.get(view["root_id"]) if isinstance(nodes.get(view["root_id"]), dict) else {}
    platform_group = None
    for cid in root.get("children") or []:
        node = nodes.get(cid)
        if not isinstance(node, dict) or node.get("kind") != "group":
            continue
        if _bucket_of(node) == "platform" or str(cid).endswith("/g:platform"):
            platform_group = node
            break
    if platform_group is not None:
        status = _plain(platform_group.get("status"), fallback="unknown")
    else:
        merged = open_n = 0
        releases: list[str] = []
        for nid in _tree_order(view):
            node = nodes.get(nid)
            if not isinstance(node, dict):
                continue
            if node.get("kind") == "pr":
                st = _plain(node.get("status")).lower()
                if st == "merged":
                    merged += 1
                elif st == "open":
                    open_n += 1
            elif node.get("kind") == "release":
                tag = _plain(node.get("id")).rsplit("@", 1)[-1]
                releases.append(tag or _plain(node.get("title"), fallback="release"))
        rel = releases[-1] if releases else "none"
        status = f"merged:{merged} open:{open_n} release:{rel}"
    return _clip_line("平台概览：" + status)


def _risks_line(view: dict[str, Any]) -> str:
    nodes = view["nodes"]
    root = nodes.get(view["root_id"]) if isinstance(nodes.get(view["root_id"]), dict) else {}
    risk_nodes: list[dict[str, Any]] = []
    for cid in root.get("children") or []:
        node = nodes.get(cid)
        if not isinstance(node, dict) or node.get("kind") != "group":
            continue
        if _bucket_of(node) == "risks":
            for rid in node.get("children") or []:
                rnode = nodes.get(rid)
                if isinstance(rnode, dict) and rnode.get("kind") == "risk":
                    risk_nodes.append(rnode)
            break
    if not risk_nodes:
        return ""
    shown = risk_nodes[:3]
    items = [
        f"{_plain(r.get('id'))} {_plain(r.get('title'), limit=TITLE_MAX)}" for r in shown
    ]
    suffix = f"（共 {len(risk_nodes)} 项）" if len(risk_nodes) > len(shown) else ""
    return _clip_line("风险：" + " · ".join(items) + suffix)


def _drill_target(nodes: dict[str, Any], nid: str) -> str:
    node = nodes.get(nid)
    children = [c for c in (node.get("children") if isinstance(node, dict) else []) or [] if c in nodes]
    for cid in children:
        child = nodes.get(cid)
        if isinstance(child, dict) and child.get("children"):
            return cid
    if children:
        return children[0]
    return nid


def _drill_line(view: dict[str, Any], target: str) -> str:
    project = _plain((view.get("project") or {}).get("name"), fallback="?")
    return _clip_line(
        f"下钻：python scripts/project_view.py --project {project} --node {_plain(target)}"
    )


def _viewhint_line(view: dict[str, Any], paths: dict[str, Any] | None = None) -> str:
    if paths is not None:
        if not isinstance(paths, dict):
            raise ValueError("paths must be a dict")
        parts: list[str] = []
        for key in ("html", "json"):
            val = paths.get(key)
            if isinstance(val, (str, os.PathLike)) and str(val).strip():
                parts.append(f"{key}={_plain(str(val))}")
        if parts:
            # 完整路径优先展示；行宽允许超 100（PLAN §4.7 路径可略长），不截断。
            return _VIEW_PATHS_PREFIX + " · ".join(parts)
    project = _plain((view.get("project") or {}).get("name"), fallback="?")
    return _clip_line(
        f"Markmap/HTML：python scripts/project_view.py --project {project} --format html"
    )


def _root_text_body(
    view: dict[str, Any],
    body_budget: int,
    paths: dict[str, Any] | None = None,
) -> list[str]:
    if body_budget <= 0:
        return []
    tasks = _task_nodes(view)
    task_lines = [_task_line(t) for t in tasks]
    fixed = [
        {"key": "goal", "line": _goal_line(view), "drop": 80},
        {"key": "decpos", "line": _decpos_line(tasks), "drop": 50},
        {"key": "gates", "line": _gates_reviews_line(view), "drop": 30},
        {"key": "platform", "line": _platform_line(view), "drop": 70},
        {"key": "risks", "line": _risks_line(view), "drop": 20},
        {
            "key": "drill",
            "line": _drill_line(
                view,
                _plain(tasks[0].get("id"))
                if tasks
                else _drill_target(view["nodes"], view["root_id"]),
            ),
            "drop": 40,
        },
        {"key": "viewhint", "line": _viewhint_line(view, paths), "drop": 10},
    ]
    work = [f for f in fixed if f["line"]]
    desired_tasks = min(len(task_lines), 5)
    # 先压缩可选固定行，保证任务行预算优先；预算极小时再丢弃固定行。
    while work and len(work) + desired_tasks > body_budget:
        victim = min(work, key=lambda f: f["drop"])
        work.remove(victim)
    while len(work) > body_budget:
        victim = min(work, key=lambda f: f["drop"])
        work.remove(victim)

    task_slots = max(0, body_budget - len(work))
    chosen_tasks: list[str] = []
    if task_slots > 0 and task_lines:
        if len(task_lines) <= task_slots:
            chosen_tasks = list(task_lines)
        else:
            shown_n = task_slots - 1
            shown = task_lines[:shown_n]
            remaining = len(task_lines) - shown_n
            first_id = _plain(tasks[0].get("id"), fallback="?")
            overflow = _clip_line(f"… +{remaining} 项任务（--node {first_id} 展开）")
            chosen_tasks = shown + [overflow]

    work_by_key = {f["key"]: f["line"] for f in work}
    lines: list[str] = []
    if "goal" in work_by_key:
        lines.append(work_by_key["goal"])
    lines.extend(chosen_tasks)
    for key in ("decpos", "gates", "platform", "risks", "drill", "viewhint"):
        if key in work_by_key:
            lines.append(work_by_key[key])
    return [
        x if x.startswith(_VIEW_PATHS_PREFIX) else _clip_line(x)
        for x in lines[:body_budget]
    ]


def _node_summary_line(node: dict[str, Any], *, include_deps: bool = False) -> str:
    base = (
        f"{node_icon(node)} {_plain(node.get('id'), fallback='?')} · "
        f"{_plain(node.get('title'), limit=TITLE_MAX, fallback='?')} · "
        f"{_node_state_text(node)}"
    )
    conflicts = node.get("conflicts") or []

    def assemble(compact_conflict: bool) -> str:
        extras: list[str] = []
        if conflicts:
            extras.append(_conflict_marker(conflicts, compact=compact_conflict))
        missing = _node_missing_tokens(node)
        if missing:
            extras.append(f"{MISSING_MARK} missing: " + ", ".join(missing))
        if include_deps:
            deps = _dep_ids(node)
            if deps:
                extras.append("依赖：" + ", ".join(deps))
        if extras:
            return base + " · " + " · ".join(extras)
        return base

    line = assemble(True)
    if conflicts and len(line) > TEXT_LINE_WIDTH:
        line = assemble(False)
    return _clip_line(line)


def _decisions_line(decisions: list[dict[str, Any]]) -> str:
    done_statuses = {"approved", "resolved", "accepted"}
    any_pending = any(
        _plain(d.get("status")).lower() not in done_statuses for d in decisions
    )
    prefix = "待决定：" if any_pending else "决策："
    items = []
    for d in decisions:
        title = _plain(d.get("title"), limit=24, fallback="")
        item = f"{node_icon(d)} {_plain(d.get('id'), fallback='?')}"
        if title:
            item += f" {title}"
        items.append(item)
    return _clip_line(prefix + " · ".join(items))


def _acceptance_line(accs: list[dict[str, Any]]) -> str:
    total = len(accs)
    counts = {"pass": 0, "fail": 0, "pending": 0, "other": 0}
    pending_ids: list[str] = []
    for a in accs:
        st = _plain(a.get("status")).lower()
        if st == "pass":
            counts["pass"] += 1
        elif st in ("fail", "failed"):
            counts["fail"] += 1
        elif st in ("pending", "unknown", ""):
            counts["pending"] += 1
            pending_ids.append(_plain(a.get("id"), fallback="?"))
        else:
            counts["other"] += 1
    parts = [f"验收：{total} 项"]
    if counts["pass"]:
        parts.append(f"✅ {counts['pass']}")
    if counts["fail"]:
        parts.append(f"❌ {counts['fail']}")
    if counts["pending"]:
        parts.append(f"⏳ {counts['pending']}")
    if counts["other"]:
        parts.append(f"❓ {counts['other']}")
    line = " · ".join(parts)
    if pending_ids and len(pending_ids) <= 3:
        line += f"（待: {', '.join(pending_ids)}）"
    return _clip_line(line)


def _leaves_below(nodes: dict[str, Any], nid: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def walk(cur: str) -> None:
        if cur in seen or cur not in nodes:
            return
        seen.add(cur)
        node = nodes.get(cur)
        if not isinstance(node, dict):
            return
        children = [c for c in node.get("children") or [] if c in nodes]
        if not children:
            out.append(node)
        else:
            for child in children:
                walk(child)

    walk(nid)
    return out


def _evidence_line(leaves: list[dict[str, Any]]) -> str:
    names = [
        _plain(n.get("title") or n.get("id"), limit=TITLE_MAX, fallback="?") for n in leaves
    ]
    line = f"证据：{len(leaves)} files"
    if names:
        line += f"（{', '.join(names)}）"
    return _clip_line(line)


def _modules_line(mods: list[dict[str, Any]]) -> str:
    names = [
        _plain(m.get("title") or m.get("id"), limit=TITLE_MAX, fallback="?") for m in mods
    ]
    line = f"模块：{len(mods)} 项"
    if names:
        line += f"（{', '.join(names)}）"
    return _clip_line(line)


def _prs_line(items: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for node in items:
        kind = node.get("kind")
        if kind == "pr":
            num = None
            for src in node.get("sources") or []:
                if not isinstance(src, dict):
                    continue
                meta = src.get("meta")
                if isinstance(meta, dict) and meta.get("number") is not None:
                    num = meta["number"]
                    break
            if num is None:
                m = re.search(r"#(\d+)$", str(node.get("id") or ""))
                num = m.group(1) if m else None
            label = f"PR #{num}" if num is not None else _plain(node.get("id"), fallback="PR")
            parts.append(f"{label} {_plain(node.get('status'))}")
        elif kind == "release":
            parts.append(_plain(node.get("title") or node.get("id"), fallback="release"))
        elif kind == "commit":
            parts.append(_plain(node.get("title") or node.get("id"), fallback="commit"))
        else:
            parts.append(f"{_plain(node.get('id'), fallback='?')} {_plain(node.get('status'))}")
    return _clip_line("PR/Release：" + " · ".join(parts))


def _generic_group_line(group: dict[str, Any], children: list[dict[str, Any]]) -> str:
    pos = group.get("position") if isinstance(group.get("position"), dict) else {}
    label = _plain(pos.get("label") or group.get("title"), fallback="items")
    items = [f"{_plain(n.get('id'), fallback='?')} {_plain(n.get('status'))}" for n in children]
    return _clip_line(f"{label}：{len(children)} 项（{', '.join(items)}）")


def _collect_gate_review_nodes(
    nodes: dict[str, Any], child_ids: Iterable[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    gates: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    for cid in child_ids:
        child = nodes.get(cid)
        if not isinstance(child, dict):
            continue
        if child.get("kind") == "gate":
            gates.append(child)
        elif child.get("kind") == "review":
            reviews.append(child)
        elif child.get("kind") == "group" and _bucket_of(child) in ("reviews", "gates"):
            for sid in child.get("children") or []:
                sub = nodes.get(sid)
                if not isinstance(sub, dict):
                    continue
                if sub.get("kind") == "gate":
                    gates.append(sub)
                elif sub.get("kind") == "review":
                    reviews.append(sub)
    return gates, reviews


def _node_drill_body(view: dict[str, Any], nid: str, body_budget: int) -> list[str]:
    if body_budget <= 0:
        return []
    nodes = view["nodes"]
    node = nodes[nid]
    if not isinstance(node, dict):
        raise ValueError(f"node {nid} must be an object")
    candidates: list[dict[str, Any]] = []
    order_idx = 0

    def add(line: str, priority: int, mandatory: bool = False) -> None:
        nonlocal order_idx
        if not line:
            return
        candidates.append(
            {
                "line": _clip_line(line),
                "priority": priority,
                "order": order_idx,
                "mandatory": mandatory,
            }
        )
        order_idx += 1

    add(_node_summary_line(node), 1000, mandatory=True)

    pos_parts: list[str] = []
    pos = node.get("position") if isinstance(node.get("position"), dict) else {}
    label = _plain(pos.get("label"), fallback="")
    if label and label not in (_plain(node.get("title")), _plain(node.get("id"))):
        pos_parts.append("位置：" + label)
    blockers = _blocker_ids(node)
    if blockers:
        pos_parts.append("待定：" + ", ".join(blockers))
    deps = _dep_ids(node)
    if deps:
        pos_parts.append("依赖：" + ", ".join(deps))
    if pos_parts:
        add(" · ".join(pos_parts), 900, mandatory=True)

    children = [cid for cid in node.get("children") or [] if cid in nodes]
    gates, reviews = _collect_gate_review_nodes(nodes, children)
    gates_reviews_done = False
    for cid in children:
        child = nodes[cid]
        if not isinstance(child, dict):
            continue
        if child.get("kind") != "group":
            add(_node_summary_line(child, include_deps=True), 92)
            continue
        bucket = _bucket_of(child)
        sub_nodes = [
            nodes[x]
            for x in child.get("children") or []
            if x in nodes and isinstance(nodes.get(x), dict)
        ]
        if bucket == "slices":
            for sc in sub_nodes:
                add(_node_summary_line(sc, include_deps=True), 95)
        elif bucket == "decisions":
            if sub_nodes:
                add(_decisions_line(sub_nodes), 80)
        elif bucket == "acceptance":
            if sub_nodes:
                add(_acceptance_line(sub_nodes), 50)
        elif bucket in ("reviews", "gates"):
            if not gates_reviews_done:
                gr_line = _format_gates_reviews(gates, reviews)
                if gr_line:
                    add(gr_line, 75)
                gates_reviews_done = True
        elif bucket == "evidence":
            leaves = _leaves_below(nodes, cid)
            if leaves:
                add(_evidence_line(leaves), 70)
        elif bucket == "modules":
            if sub_nodes:
                add(_modules_line(sub_nodes), 60)
        elif bucket == "prs":
            if sub_nodes:
                add(_prs_line(sub_nodes), 65)
        else:
            if sub_nodes:
                add(_generic_group_line(child, sub_nodes), 55)

    add(_drill_line(view, _drill_target(nodes, nid)), 800, mandatory=True)

    if len(candidates) <= body_budget:
        selected = candidates
    else:
        mandatory = [c for c in candidates if c["mandatory"]]
        optional = [c for c in candidates if not c["mandatory"]]
        selected = sorted(mandatory, key=lambda x: (-x["priority"], x["order"]))[
            :body_budget
        ]
        remaining = body_budget - len(selected)
        if remaining > 0:
            optional_sorted = sorted(
                optional, key=lambda x: (-x["priority"], x["order"])
            )
            selected.extend(optional_sorted[:remaining])
    selected.sort(key=lambda x: x["order"])
    return [c["line"] for c in selected][:body_budget]


def _coerce_prev_view(since: Any) -> dict[str, Any]:
    if isinstance(since, dict):
        return since
    if isinstance(since, (str, Path)):
        path = Path(since)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(f"cannot read since view file {path}: {exc}") from exc
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid since view JSON {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"since view JSON must be an object: {path}")
        return data
    raise TypeError("since must be a view dict or a path to a view JSON file")


def diff_views(prev_view: dict[str, Any], current_view: dict[str, Any]) -> list[str]:
    """Return deterministic delta lines between two view models ([] if none)."""
    if not isinstance(prev_view, dict) or not isinstance(current_view, dict):
        raise ValueError("prev_view and current_view must be dicts")
    prev_nodes = prev_view.get("nodes") if isinstance(prev_view.get("nodes"), dict) else {}
    cur_nodes = current_view.get("nodes") if isinstance(current_view.get("nodes"), dict) else {}
    cur_order = _tree_order(current_view)
    prev_order = _tree_order(prev_view)
    lines: list[str] = []

    # 1) task/slice lifecycle + status changes
    for nid in cur_order:
        cur = cur_nodes.get(nid)
        prev = prev_nodes.get(nid)
        if not isinstance(cur, dict) or not isinstance(prev, dict):
            continue
        if cur.get("kind") not in ("task", "slice"):
            continue
        old_lc, new_lc = prev.get("lifecycle"), cur.get("lifecycle")
        old_st, new_st = prev.get("status"), cur.get("status")
        if old_lc == new_lc and old_st == new_st:
            continue
        title = _plain(cur.get("title"), limit=TITLE_MAX, fallback=nid)
        if old_lc != new_lc:
            change = f"{_plain(old_lc, fallback='none')}→{_plain(new_lc, fallback='none')}"
            if old_st != new_st:
                change += f"（status: {_plain(old_st)}→{_plain(new_st)}）"
        else:
            change = f"{_plain(old_st)}→{_plain(new_st)}"
        lines.append(_clip_line(f"🔄 {_plain(nid)} · {title} · {change}"))

    # 2) new conflicts
    for nid in cur_order:
        cur = cur_nodes.get(nid)
        if not isinstance(cur, dict):
            continue
        prev = prev_nodes.get(nid) if isinstance(prev_nodes.get(nid), dict) else {}
        prev_conflicts = prev.get("conflicts") if isinstance(prev.get("conflicts"), list) else []

        def ckey(c: Any) -> tuple[str, str, str] | None:
            if not isinstance(c, dict):
                return None
            return (
                str(c.get("field")),
                str(c.get("doc_value")),
                str(c.get("platform_value")),
            )

        seen = {k for k in (ckey(c) for c in prev_conflicts) if k is not None}
        for conflict in cur.get("conflicts") or []:
            key = ckey(conflict)
            if key is None or key in seen:
                continue
            seen.add(key)
            lines.append(
                _clip_line(
                    f"{CONFLICT_MARK} 新冲突 {_plain(nid)} · {_conflict_inline(conflict)}"
                )
            )

    # 3) added nodes (groups are renderer-only buckets; skip them)
    extra_cur = sorted(set(cur_nodes) - set(cur_order))
    for nid in list(cur_order) + extra_cur:
        if nid in prev_nodes:
            continue
        node = cur_nodes.get(nid)
        if not isinstance(node, dict) or node.get("kind") == "group":
            continue
        title = _plain(node.get("title"), limit=TITLE_MAX, fallback="?")
        state = _node_state_text(node)
        lines.append(_clip_line(f"➕ {_plain(nid)} · {title} · {state}"))

    # 4) removed nodes
    extra_prev = sorted(set(prev_nodes) - set(prev_order))
    for nid in list(prev_order) + extra_prev:
        if nid in cur_nodes:
            continue
        node = prev_nodes.get(nid)
        if not isinstance(node, dict) or node.get("kind") == "group":
            continue
        title = _plain(node.get("title"), limit=TITLE_MAX, fallback="?")
        lines.append(_clip_line(f"➖ {_plain(nid)} · {title} · 已移除"))
    return lines


def render_delta(
    prev_view: dict[str, Any],
    current_view: dict[str, Any],
    max_lines: int | None = 10,
) -> str:
    """Render delta lines only (no header/summary); explicit no-change line.

    Defaults to at most 10 lines (PLAN §4.7); pass max_lines=None for the full
    deterministic change list.
    """
    if max_lines is not None:
        _validate_max_lines(max_lines)
    lines = diff_views(prev_view, current_view)
    if not lines:
        lines = ["状态变化：无状态变化"]
    if max_lines is not None and len(lines) > max_lines:
        if max_lines == 1:
            lines = [f"… 另有 {len(lines)} 项变化"]
        else:
            kept = lines[: max_lines - 1]
            lines = kept + [f"… 另有 {len(lines) - len(kept)} 项变化"]
    return "\n".join(_clip_line(x) for x in lines) + "\n"


def render_text(
    view: dict[str, Any],
    node_id: str | None = None,
    since: dict[str, Any] | str | Path | None = None,
    max_lines: int = 10,
    paths: dict[str, Any] | None = None,
) -> str:
    """Render the <= max_lines plain-text summary or a node drilldown.

    Optional `paths` (e.g. {"html": ..., "json": ...}) replaces the root view
    hint command with the generated artifact paths when provided.
    """
    _validate_view_basic(view)
    _validate_max_lines(max_lines)
    if paths is not None and not isinstance(paths, dict):
        raise ValueError("paths must be a dict")
    nodes = view["nodes"]
    if node_id is not None and (not isinstance(node_id, str) or node_id not in nodes):
        raise ValueError(f"unknown node_id: {node_id}")

    header = _header_line(view)
    remaining = max_lines - 1
    if remaining <= 0:
        return header + "\n"

    delta_used: list[str] = []
    if since is not None:
        prev = _coerce_prev_view(since)
        raw_delta = [_clip_line(x) for x in diff_views(prev, view)]
        if not raw_delta:
            delta_used = ["状态变化：无状态变化"]
        else:
            cap = max(1, remaining // 2)
            if len(raw_delta) > cap:
                kept = raw_delta[: max(0, cap - 1)]
                delta_used = kept + [f"… 另有 {len(raw_delta) - len(kept)} 项变化"]
            else:
                delta_used = raw_delta
            delta_used = [_clip_line(x) for x in delta_used]

    body_budget = remaining - len(delta_used)
    if body_budget <= 0:
        body: list[str] = []
    elif node_id is None or node_id == view["root_id"]:
        body = _root_text_body(view, body_budget, paths)
    else:
        body = _node_drill_body(view, node_id, body_budget)

    lines = [header] + delta_used + body
    lines = [
        x if x.startswith(_VIEW_PATHS_PREFIX) else _clip_line(x)
        for x in lines[:max_lines]
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# canonical JSON
# ---------------------------------------------------------------------------


def render_json(view: dict[str, Any]) -> str:
    """Canonical deterministic view JSON (reuses view_model serializer)."""
    if not isinstance(view, dict):
        raise ValueError("view must be a dict")
    return view_model.serialize_view_model(view)


# ---------------------------------------------------------------------------
# runtime output paths / retention
# ---------------------------------------------------------------------------


def output_paths(out_dir: str | Path, project: str, stamp: str) -> dict[str, Path]:
    """Return runtime paths for <project>-<YYYYMMDD-HHMMSS>.{view.json,md,html,facts.json}."""
    _validate_project_name(project)
    _validate_stamp(stamp)
    base = Path(out_dir)
    return {
        "view_json": base / f"{project}-{stamp}.view.json",
        "md": base / f"{project}-{stamp}.md",
        "html": base / f"{project}-{stamp}.html",
        "facts_json": base / f"{project}-{stamp}.facts.json",
    }


def _unlink_path(path: Path) -> None:
    path.unlink()


def prune_runtime_views(
    out_dir: str | Path, project: str, keep: int = DEFAULT_KEEP
) -> dict[str, Any]:
    """Remove old timestamp groups for one project only.

    keep == 0 keeps everything. Other projects' files and unrelated files are
    never touched. Deletion failures are collected in `errors` instead of
    raising, so the main render result is never masked.
    """
    _validate_project_name(project)
    if isinstance(keep, bool) or not isinstance(keep, int) or keep < 0:
        raise ValueError("keep must be a non-negative int")
    out = Path(out_dir)
    result: dict[str, Any] = {
        "removed": [],
        "removed_stamps": [],
        "kept_stamps": [],
        "errors": [],
    }
    if not out.exists() or not out.is_dir():
        return result

    pattern = re.compile(
        rf"^{re.escape(project)}-(\d{{8}}-\d{{6}})\.(?:view\.json|facts\.json|md|html)$"
    )
    groups: dict[str, list[Path]] = {}
    try:
        entries = sorted(out.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        result["errors"].append({"path": str(out), "error": str(exc)})
        return result
    for entry in entries:
        if not entry.is_file():
            continue
        m = pattern.match(entry.name)
        if not m:
            continue
        groups.setdefault(m.group(1), []).append(entry)
    stamps = sorted(groups)
    if keep == 0 or len(stamps) <= keep:
        result["kept_stamps"] = stamps
        return result

    keep_stamps = stamps[-keep:]
    drop_stamps = stamps[:-keep]
    for stamp in drop_stamps:
        stamp_ok = True
        for path in groups[stamp]:
            try:
                _unlink_path(path)
                result["removed"].append(str(path))
            except OSError as exc:
                stamp_ok = False
                result["errors"].append({"path": str(path), "error": str(exc)})
        if stamp_ok:
            result["removed_stamps"].append(stamp)
    result["removed"].sort()
    result["kept_stamps"] = keep_stamps
    return result


# ---------------------------------------------------------------------------
# offline HTML via markmap-cli
# ---------------------------------------------------------------------------


def discover_markmap_command(
    markmap_bin: str | None = None,
    *,
    env: Any = None,
    which: Any = None,
) -> list[str]:
    """Executable discovery per PLAN §4.6 (never implicit `npx -y`)."""
    if markmap_bin is not None:
        if not isinstance(markmap_bin, str) or not markmap_bin.strip():
            raise RenderError("markmap_bin must be a non-empty string")
        return [markmap_bin.strip()]
    env_map = os.environ if env is None else env
    env_bin = env_map.get("MARKMAP_BIN") if hasattr(env_map, "get") else None
    if isinstance(env_bin, str) and env_bin.strip():
        return [env_bin.strip()]
    which_fn = shutil.which if which is None else which
    found = which_fn("markmap")
    if found:
        return [str(found)]
    return ["npx", "--no-install", "markmap"]


_SECRET_ENV_KEY_RE = re.compile(
    r"(?:TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|API_KEY|PRIVATE_KEY)", re.I
)
_SECRET_TOKEN_PATTERNS = (
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{10,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
)
_SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_KEY|CREDENTIAL)[A-Z0-9_]*)"
    r"\s*=\s*\S+"
)


def _redact_secrets(text: Any) -> str:
    """Redact common credential shapes and sensitive env values (S3/A11)."""
    if not isinstance(text, str) or not text:
        return ""
    out = text
    try:
        env_items = list(os.environ.items())
    except Exception:
        env_items = []
    # 先按长度降序替换敏感 env 值，避免短值先破坏长值。
    for key, value in sorted(
        env_items, key=lambda kv: len(kv[1] or ""), reverse=True
    ):
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if len(value) >= 4 and _SECRET_ENV_KEY_RE.search(key):
            out = out.replace(value, "[REDACTED]")
    for pat in _SECRET_TOKEN_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    out = _SECRET_ASSIGNMENT_RE.sub("[REDACTED]", out)
    return out


def validate_offline_html(html: str) -> list[str]:
    """Return issues for external http(s)/protocol-relative script/link refs."""
    issues: list[str] = []
    if not isinstance(html, str) or not html.strip():
        return ["empty HTML"]
    tag_re = re.compile(r"<(script|link)\b([^>]*)>", re.I)
    for m in tag_re.finditer(html):
        tag = m.group(1).lower()
        attrs = m.group(2) or ""
        attr_name = "src" if tag == "script" else "href"
        am = re.search(
            rf"(?<![\w-]){attr_name}\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))",
            attrs,
            re.I,
        )
        if not am:
            continue
        value = next((v for v in am.groups() if v is not None), "")
        if re.match(r"^(?:https?:)?//", value.strip(), re.I):
            issues.append(f"external {tag} {attr_name}: {value.strip()}")
    return issues


def _inject_html_meta(
    html: str, view: dict[str, Any], project: str, stamp: str
) -> str:
    meta = view.get("meta") if isinstance(view.get("meta"), dict) else {}
    as_of = _plain(meta.get("as_of"), fallback="?")
    head = _plain(meta.get("head"), fallback="?")
    platform_status = _plain(meta.get("platform_status"), fallback="unknown")
    comment = (
        "<!-- derived view (not a source of truth): "
        f"project={project}; as_of={as_of}; head={head}; "
        f"platform_status={platform_status}; stamp={stamp} -->"
    ).replace("--", "- -")
    esc = lambda v: html_lib.escape(str(v), quote=True)  # noqa: E731
    tags = (
        f'<meta name="derived-view" content="{esc(f"project={project}; as_of={as_of}; head={head}")}">'
        f'<meta name="view-project" content="{esc(project)}">'
        f'<meta name="view-as_of" content="{esc(as_of)}">'
        f'<meta name="view-head" content="{esc(head)}">'
    )
    snippet = f"\n{comment}\n{tags}\n"
    m = re.search(r"<head\b[^>]*>", html, re.I)
    if m:
        return html[: m.end()] + snippet + html[m.end() :]
    m = re.search(r"</head\s*>", html, re.I)
    if m:
        return html[: m.start()] + snippet + html[m.start() :]
    return snippet + html


def _now_stamp() -> str:
    tz = timezone(timedelta(hours=8))
    return datetime.now(tz).strftime("%Y%m%d-%H%M%S")


def _default_runner(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)


def render_html(
    view: dict[str, Any],
    out_dir: str | Path,
    *,
    project: str | None = None,
    stamp: str | None = None,
    markmap_bin: str | None = None,
    runner: Any = None,
    depth: int | str = DEFAULT_DEPTH,
    fanout: int = DEFAULT_FANOUT,
    node_id: str | None = None,
) -> dict[str, Any]:
    """Write <project>-<stamp>.md and invoke markmap to produce offline HTML.

    runner(cmd) -> CompletedProcess-like (.returncode/.stdout/.stderr) may be
    injected for tests. On any failure RenderError is raised, the .md file is
    kept, temporary files and any stale same-stamp .html are removed, and no
    broken .html is produced. The returned `command` points at the final html.
    """
    _validate_view_basic(view)
    meta = view.get("meta") if isinstance(view.get("meta"), dict) else {}
    proj_meta = view.get("project") if isinstance(view.get("project"), dict) else {}
    proj = project if project is not None else proj_meta.get("name")
    _validate_project_name(proj)
    if stamp is None:
        stamp = _now_stamp()
    _validate_stamp(stamp)

    out = Path(out_dir)
    if out.exists() and not out.is_dir():
        raise ValueError(f"out_dir is not a directory: {out}")
    out.mkdir(parents=True, exist_ok=True)
    paths = output_paths(out, proj, stamp)
    md_path = paths["md"]
    html_path = paths["html"]

    tmp_path: Path | None = None
    cmd_base: list[str] = []
    try:
        markdown = render_markmap(
            view, depth=depth, fanout=fanout, node_id=node_id
        )
        md_path.write_text(markdown, encoding="utf-8")

        cmd_base = discover_markmap_command(markmap_bin)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{proj}-{stamp}.", suffix=".html.tmp", dir=str(out)
        )
        os.close(fd)
        tmp_path = Path(tmp_name)
        cmd = cmd_base + [
            str(md_path),
            "-o",
            str(tmp_path),
            "--no-open",
            "--offline",
        ]
        run_fn = runner if runner is not None else _default_runner
        try:
            result = run_fn(cmd)
        except FileNotFoundError as exc:
            raise RenderError(
                f"markmap executable not found ({cmd_base[0]}): {_redact_secrets(str(exc))}. {MARKMAP_INSTALL_HINT}"
            ) from exc
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RenderError(
                f"markmap invocation failed: {_redact_secrets(str(exc))}. {MARKMAP_INSTALL_HINT}"
            ) from exc
        rc = getattr(result, "returncode", None)
        if rc is None:
            raise RenderError(
                f"markmap runner returned invalid result (missing returncode). {MARKMAP_INSTALL_HINT}"
            )
        if rc != 0:
            stderr = _plain(
                _redact_secrets(getattr(result, "stderr", "") or ""), limit=400
            )
            stdout = _plain(
                _redact_secrets(getattr(result, "stdout", "") or ""), limit=400
            )
            detail = stderr or stdout
            msg = f"markmap failed with exit code {rc}"
            if detail:
                msg += f": {detail}"
            raise RenderError(f"{msg}. {MARKMAP_INSTALL_HINT}")
        if not tmp_path.exists():
            raise RenderError(
                f"markmap exited 0 but produced no HTML output. {MARKMAP_INSTALL_HINT}"
            )
        try:
            html_text = tmp_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise RenderError(
                f"cannot read markmap HTML output: {_redact_secrets(str(exc))}. {MARKMAP_INSTALL_HINT}"
            ) from exc
        if not html_text.strip():
            raise RenderError(
                f"markmap exited 0 but produced no HTML output. {MARKMAP_INSTALL_HINT}"
            )
        if not re.search(r"<html\b", html_text, re.I):
            raise RenderError(
                "markmap produced invalid HTML output (missing <html>). "
                f"{MARKMAP_INSTALL_HINT}"
            )
        offline_issues = validate_offline_html(html_text)
        if offline_issues:
            raise RenderError(
                "markmap produced non-offline HTML: "
                + "; ".join(offline_issues)
                + f". {MARKMAP_INSTALL_HINT}"
            )
        final_html = _inject_html_meta(html_text, view, proj, stamp)
        tmp_path.write_text(final_html, encoding="utf-8")
        os.replace(tmp_path, html_path)
    except BaseException:
        if html_path.exists():
            try:
                html_path.unlink()
            except OSError:
                pass
        raise
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    final_cmd = cmd_base + [
        str(md_path),
        "-o",
        str(html_path),
        "--no-open",
        "--offline",
    ]
    return {
        "project": proj,
        "stamp": stamp,
        "as_of": _plain(meta.get("as_of"), fallback=""),
        "head": _plain(meta.get("head"), fallback=""),
        "md": str(md_path),
        "html": str(html_path),
        "command": final_cmd,
    }


# ---------------------------------------------------------------------------
# optional LLM title polish validator (no model call here)
# ---------------------------------------------------------------------------


_ID_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_/-])"
    r"(?=[A-Za-z0-9/-]*\d)"
    r"[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)*"
    r"(?![A-Za-z0-9_])"
)
_SHORT_ID_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]\d+[a-z]?(?![A-Za-z0-9_])")
_HEX_RE = re.compile(r"(?<![A-Za-z0-9_])[0-9a-f]{7,40}(?![A-Za-z0-9_])")
_PR_NUM_RE = re.compile(r"#\d+")
_NUMBER_RE = re.compile(r"\d+")
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\([^)]*\)")
_URL_RE = re.compile(r"https?://|www\.", re.I)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_STATUS_WORD_LOWER = {w.lower(): w for w in STATUS_WORDS}


def _looks_like_sha_token(token: str) -> bool:
    # 7 位纯十六进制字母（如 acceded）多为普通英文词；SHA 至少含数字或 >=8 位。
    return any(ch.isdigit() for ch in token) or len(token) >= 8


def _status_words_in(text: str) -> set[str]:
    lowered = text.lower()
    found: set[str] = set()
    for word in _STATUS_WORD_LOWER:
        pat = rf"(?<![a-z0-9_-]){re.escape(word)}(?![a-z0-9_-])"
        if re.search(pat, lowered):
            found.add(word)
    return found


def _polish_tokens(text: str) -> dict[str, set[str]]:
    """Extract exact token sets (numbers/IDs/SHA/PR/status) from text."""
    return {
        "numbers": set(_NUMBER_RE.findall(text)),
        "ids": set(_ID_TOKEN_RE.findall(text)) | set(_SHORT_ID_RE.findall(text)),
        "shas": {t for t in _HEX_RE.findall(text) if _looks_like_sha_token(t)},
        "prs": set(_PR_NUM_RE.findall(text)),
        "status_words": _status_words_in(text),
    }


def _node_polish_corpus(
    node: Any, pid: str, excerpts: dict[str, list[str]] | None
) -> str:
    """Per-node polish corpus: current_title + that node's source_excerpts only."""
    parts: list[str] = []
    if isinstance(node, dict):
        title = node.get("title")
        if not isinstance(title, str):
            title = node.get("current_title")
        if isinstance(title, str):
            parts.append(title)
        own_excerpts = node.get("source_excerpts")
        if isinstance(own_excerpts, list):
            parts.extend(x for x in own_excerpts if isinstance(x, str))
    if isinstance(excerpts, dict):
        extra = excerpts.get(pid)
        if isinstance(extra, list):
            parts.extend(x for x in extra if isinstance(x, str))
    return "\n".join(parts)


def _source_refs_for_node(node: dict[str, Any]) -> list[str]:
    # 先收集 URL，再收集本地路径，顺序确定且去重。
    refs: list[str] = []
    sources = [s for s in (node.get("sources") or []) if isinstance(s, dict)]
    for key in ("url", "path"):
        for src in sources:
            val = src.get(key)
            if isinstance(val, str) and val and val not in refs:
                refs.append(val)
    return refs


def validate_polish(
    view: Any,
    proposals: Any,
    excerpts: dict[str, list[str]] | None = None,
) -> list[str]:
    """Return error messages for LLM title polish proposals (empty == valid).

    Rules (PLAN §3.8): exact ID set (no missing/extra/duplicate), only id+title
    keys, title non-empty single-line <= 40 chars, no Markdown links/HTML/URLs,
    and no numeric/ID/SHA/PR/status tokens absent from that node's corpus
    (`current_title` + its `source_excerpts`, optionally passed via `excerpts`).
    """
    errors: list[str] = []
    if not isinstance(view, dict) or not isinstance(view.get("nodes"), dict):
        return ["view must be a dict with nodes"]
    if not isinstance(proposals, list):
        return ["proposals must be a list of {id, title} objects"]
    if excerpts is not None and not isinstance(excerpts, dict):
        errors.append("excerpts must be a dict mapping node id to list of strings")
        excerpts = None
    if isinstance(excerpts, dict):
        for eid, vals in excerpts.items():
            if not isinstance(vals, list) or not all(isinstance(x, str) for x in vals):
                errors.append(f"excerpts[{eid}]: must be a list of strings")

    nodes = view["nodes"]
    proposed: dict[str, str] = {}
    for idx, item in enumerate(proposals):
        prefix = f"proposal[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        keys = set(item.keys())
        extra = keys - {"id", "title"}
        missing = {"id", "title"} - keys
        if missing:
            errors.append(f"{prefix}: missing keys: {','.join(sorted(missing))}")
        if extra:
            errors.append(
                f"{prefix}: only id/title allowed; unexpected keys: {','.join(sorted(extra))}"
            )
        pid = item.get("id")
        title = item.get("title")
        if "id" in item and (not isinstance(pid, str) or not pid):
            errors.append(f"{prefix}: id must be a non-empty string")
            pid = None
        if "title" in item:
            if not isinstance(title, str):
                errors.append(f"{prefix}: title must be a string")
                title = None
            else:
                if not title.strip():
                    errors.append(f"{prefix}: title must be non-empty")
                elif title != title.strip():
                    errors.append(f"{prefix}: title must not have leading/trailing whitespace")
                if "\n" in title or "\r" in title:
                    errors.append(f"{prefix}: title must be single-line")
                if len(title) > TITLE_MAX:
                    errors.append(
                        f"{prefix}: title exceeds {TITLE_MAX} chars ({len(title)})"
                    )
                if _MD_LINK_RE.search(title):
                    errors.append(f"{prefix}: title must not contain Markdown links")
                if _URL_RE.search(title):
                    errors.append(f"{prefix}: title must not contain URLs")
                if _HTML_TAG_RE.search(title):
                    errors.append(f"{prefix}: title must not contain HTML")
        if isinstance(pid, str) and pid:
            if pid in proposed:
                errors.append(f"duplicate proposal id: {pid}")
            elif isinstance(title, str):
                proposed[pid] = title
                # 按节点语料做精确 token 集合比对（不跨节点、不做子串匹配）。
                corpus = _node_polish_corpus(nodes.get(pid), pid, excerpts)
                corpus_tokens = _polish_tokens(corpus)
                title_tokens = _polish_tokens(title)
                for num in sorted(title_tokens["numbers"] - corpus_tokens["numbers"]):
                    errors.append(f"{pid}: title introduces number not in view: {num}")
                for tok in sorted(title_tokens["ids"] - corpus_tokens["ids"]):
                    errors.append(
                        f"{pid}: title introduces ID/code not in view: {tok}"
                    )
                for sha in sorted(title_tokens["shas"] - corpus_tokens["shas"]):
                    errors.append(
                        f"{pid}: title introduces SHA not in view: {sha}"
                    )
                for pr in sorted(title_tokens["prs"] - corpus_tokens["prs"]):
                    errors.append(
                        f"{pid}: title introduces PR number not in view: {pr}"
                    )
                for word in sorted(
                    title_tokens["status_words"] - corpus_tokens["status_words"]
                ):
                    errors.append(
                        f"{pid}: title introduces status word not in view: "
                        f"{_STATUS_WORD_LOWER.get(word, word)}"
                    )
    view_ids = set(nodes.keys())
    missing_ids = sorted(view_ids - set(proposed))
    extra_ids = sorted(set(proposed) - view_ids)
    for pid in missing_ids:
        errors.append(f"missing proposal id: {pid}")
    for pid in extra_ids:
        errors.append(f"extra proposal id: {pid}")
    return errors


def apply_title_polish(
    view: Any,
    proposals: Any,
    excerpts: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Validate and apply title-only polish on a deep copy; fail loud otherwise."""
    errors = validate_polish(view, proposals, excerpts=excerpts)
    if errors:
        raise PolishError("polish validation failed: " + "; ".join(errors))
    result = copy.deepcopy(view)
    nodes = result["nodes"]
    for item in proposals:
        pid = item["id"]
        title = item["title"]
        node = nodes[pid]
        original = node.get("original_title") or node.get("title")
        node["title"] = title
        node["provenance"] = "llm"
        node["original_title"] = original
        node["source_refs"] = _source_refs_for_node(node)
    return result


__all__ = [
    "CONFLICT_MARK",
    "DEFAULT_DEPTH",
    "DEFAULT_FANOUT",
    "DEFAULT_KEEP",
    "LIFECYCLE_ICONS",
    "MARKMAP_INSTALL_HINT",
    "MISSING_MARK",
    "PLATFORM_NOTE",
    "PolishError",
    "RenderError",
    "TEXT_LINE_WIDTH",
    "TITLE_MAX",
    "apply_title_polish",
    "diff_views",
    "discover_markmap_command",
    "format_source_link",
    "lifecycle_icon",
    "node_icon",
    "output_paths",
    "prune_runtime_views",
    "render_delta",
    "render_html",
    "render_json",
    "render_markmap",
    "render_text",
    "status_icon",
    "validate_offline_html",
    "validate_polish",
]
