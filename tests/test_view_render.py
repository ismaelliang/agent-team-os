#!/usr/bin/env python3
"""Offline tests for PLAN-VIEW-001 S2 (renderers, HTML plumbing, output helpers).

No network, no real markmap-cli and no LLM calls: markmap is exercised through
injected runners or temporary stub executables.
"""
from __future__ import annotations

import copy
import json
import os
import re
import socket
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import view_model as vm  # noqa: E402
import view_render as vr  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "view"
EXPECTED = FIX / "expected"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def load_view(name: str) -> dict:
    return json.loads((EXPECTED / f"{name}.view.json").read_text(encoding="utf-8"))


def golden_text(name: str) -> str:
    return (EXPECTED / name).read_text(encoding="utf-8")


def make_view(nodes: dict, root_id: str, *, name: str = "demo", head: str = "main@abc1234") -> dict:
    return {
        "schema_version": 1,
        "meta": {"as_of": "2026-12-15T17:00:00+08:00", "head": head},
        "project": {"name": name, "head": head},
        "root_id": root_id,
        "nodes": nodes,
    }


def node(nid: str, kind: str = "task", *, title: str = "标题", children=None, **extra) -> tuple[str, dict]:
    data = {"id": nid, "kind": kind, "title": title, "children": list(children or [])}
    data.update(extra)
    return nid, data


def parse_markmap(text: str) -> list[tuple[int, str]]:
    """Return [(level, content)]; root is level 0, top-level bullets level 1."""
    rows: list[tuple[int, str]] = []
    previous = 0
    for raw in text.splitlines():
        if raw.startswith("# "):
            assert not rows, "markmap must have a single root line"
            rows.append((0, raw[2:]))
            previous = 0
            continue
        m = re.match(r"^( *)- (.*)$", raw)
        assert m, f"unexpected markmap line: {raw!r}"
        indent = m.group(1)
        assert len(indent) % 2 == 0, f"indent must use 2 spaces: {raw!r}"
        level = len(indent) // 2 + 1
        assert level <= previous + 1, f"level jump in markmap: {raw!r}"
        rows.append((level, m.group(2)))
        previous = level
    return rows


def fanout_counts(rows: list[tuple[int, str]]) -> list[int]:
    """Direct children row count (overflow rows included) for every node row."""
    counts: list[int] = []
    stack: list[tuple[int, int]] = []
    for level, _content in rows:
        if level == 0:
            idx = len(counts)
            counts.append(0)
            stack = [(0, idx)]
            continue
        while stack and stack[-1][0] >= level:
            stack.pop()
        assert stack, "row without parent"
        parent_level, parent_idx = stack[-1]
        assert parent_level == level - 1, (parent_level, level)
        counts[parent_idx] += 1
        idx = len(counts)
        counts.append(0)
        stack.append((level, idx))
    return counts


def row_with(rows: list[tuple[int, str]], needle: str, *, level: int | None = None) -> tuple[int, str]:
    matches = [(lvl, c) for lvl, c in rows if needle in c and (level is None or lvl == level)]
    assert matches, f"no markmap row containing {needle!r}"
    return matches[0]


def stub_result(returncode: int = 0, stdout: str = "", stderr: str = "") -> SimpleNamespace:
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def html_runner(html: str):
    def runner(cmd: list[str]):
        out = Path(cmd[cmd.index("-o") + 1])
        out.write_text(html, encoding="utf-8")
        return stub_result(0)

    return runner


OFFLINE_HTML = (
    "<!doctype html><html><head><title>stub view</title></head>"
    '<body><script>window.__ok = true;</script><noscript>offline</noscript></body></html>'
)


def write_stub_script(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


# ---------------------------------------------------------------------------
# A1: icons, markmap contract (fanout/depth/node/links/title)
# ---------------------------------------------------------------------------


def test_icons_mapping_and_helpers():
    # 显式期望表来自 PLAN §1.3（不取模块常量自证）。
    expected_lifecycle_icons = {
        "planning": "⏳",
        "ready": "🧭",
        "doing": "🔨",
        "review": "👀",
        "gate": "🚦",
        "done": "✅",
        "blocked": "⛔",
        "unknown": "❓",
    }
    assert vr.LIFECYCLE_ICONS == expected_lifecycle_icons
    for lc, icon in expected_lifecycle_icons.items():
        assert vr.lifecycle_icon(lc) == icon
    assert vr.lifecycle_icon(None) == "❓"
    assert vr.lifecycle_icon("nonsense") == "❓"
    assert vr.status_icon("pass") == "✅"
    assert vr.status_icon("blocked") == "🛑"
    assert vr.status_icon("released:v0.1.0") == "✅"
    assert vr.status_icon("pass-with-issues") == "⚠️"
    assert vr.status_icon("no-such-status") == ""
    assert vr.node_icon({"lifecycle": "planning"}) == "⏳"
    assert vr.node_icon({"status": "pass"}) == "✅"
    assert vr.node_icon({"kind": "risk"}) == "🛡️"
    assert vr.node_icon("not-a-dict") == "❓"
    assert vr.TITLE_MAX == 40
    assert vr.validate_offline_html(OFFLINE_HTML) == []


def test_markmap_default_depth_and_content():
    qt = load_view("qt")
    md = vr.render_markmap(qt)
    rows = parse_markmap(md)
    assert rows[0][0] == 0
    assert "project:qt-snapshot-recorder" in rows[0][1]
    assert md.endswith("\n")
    # default depth=2: root -> group -> T-001/T-002 visible, children hidden.
    t1_level, t1 = row_with(rows, " T-001 · au 500ms")
    t2_level, t2 = row_with(rows, " T-002 · 走通")
    assert t1_level == 2 and t2_level == 2
    assert "⏳" in t1 and "planning" in t1 and "[任务卡](" in t1
    assert "✅" in t2 and "done" in t2 and "⚠️" in t2 and "以平台为准" in t2
    assert "T-002/D1" not in md
    assert all(level <= 2 for level, _ in rows)

    all_rows = parse_markmap(vr.render_markmap(qt, depth="all"))
    assert "T-002/D1" in vr.render_markmap(qt, depth="all")
    assert "T-002/evidence/03-pytest" in vr.render_markmap(qt, depth="all")
    assert max(level for level, _ in all_rows) > 2

    depth0 = parse_markmap(vr.render_markmap(qt, depth=0))
    assert len(depth0) == 1 and depth0[0][0] == 0


def test_markmap_fanout_overflow_each_level():
    root_id = "R"
    nodes: dict[str, dict] = {}
    children = []
    for i in range(12):
        cid = f"C{i:02d}"
        grandchildren = [f"{cid}/G{j:02d}" for j in range(12)]
        children.append(cid)
        nodes[cid] = {
            "id": cid,
            "kind": "task",
            "title": f"child {i}",
            "children": grandchildren,
            "lifecycle": "planning",
        }
        for gid in grandchildren:
            nodes[gid] = {"id": gid, "kind": "slice", "title": f"grand {gid}", "children": []}
    nodes["R"] = {
        "id": "R",
        "kind": "project",
        "title": "root",
        "children": children,
        "sources": [],
    }
    view = make_view(nodes, root_id)

    for fanout in (10, 3):
        md = vr.render_markmap(view, depth="all", fanout=fanout)
        rows = parse_markmap(md)
        counts = fanout_counts(rows)
        assert max(counts) <= fanout
        # 每层最多 fanout 行：fanout-1 个子项 + 1 个溢出节点。
        overflows = [c for _, c in rows if c.startswith("… +")]
        assert overflows, "expected overflow rows"
        for line in overflows:
            assert re.search(r"… \+\d+ 项（--node \S+ --fanout 12 展开）", line)

    md10 = vr.render_markmap(view, depth="all", fanout=10)
    # root keeps 9 children + 1 overflow = 10 visible rows.
    assert "… +3 项" in md10
    assert "C09" not in md10
    assert "C08" in md10
    # each shown child also gets 9 grandchildren + 1 overflow row.
    assert md10.count("… +3 项") == 1 + 9
    # explicit wide fanout removes overflow and shows everything.
    md_all = vr.render_markmap(view, depth="all", fanout=12)
    assert "… +" not in md_all
    assert "C11" in md_all and "C00/G11" in md_all
    assert max(fanout_counts(parse_markmap(md_all))) <= 12


def test_markmap_default_views_respect_fanout():
    for name in ("qt", "team"):
        view = load_view(name)
        for depth in (2, "all"):
            rows = parse_markmap(vr.render_markmap(view, depth=depth))
            assert max(fanout_counts(rows)) <= 10
            assert all(len(c) > 0 for _, c in rows)


def test_markmap_node_subtree_and_unknown_node():
    qt = load_view("qt")
    md = vr.render_markmap(qt, depth="all", node_id="T-002")
    rows = parse_markmap(md)
    assert rows[0][0] == 0 and "T-002" in rows[0][1]
    assert "T-001" not in md
    assert not any("goal:qt-snapshot-recorder" in c for _, c in rows)
    assert "T-002/D1" in md
    assert "T-002/evidence/03-pytest" in md
    assert "docs/evidence/T-002/03-pytest.txt" in md
    assert "pull/1" in md and "releases/tag/v0.1.0" in md
    # default depth relative to the subtree root: T-002 level 0, groups 1, leaves 2.
    shallow = parse_markmap(vr.render_markmap(qt, node_id="T-002"))
    assert shallow[0][0] == 0
    assert max(lvl for lvl, _ in shallow) <= 2
    assert any("T-002/D1" in c for lvl, c in shallow if lvl == 2)

    for bad in ("NOPE", "", 123, "T-999"):
        with pytest.raises(ValueError):
            vr.render_markmap(qt, node_id=bad)


def test_markmap_hierarchy_evidence_within_three_expansions():
    qt = load_view("qt")
    rows = parse_markmap(vr.render_markmap(qt, depth="all"))
    _t1_lvl, _t1 = row_with(rows, " T-001 · au 500ms")
    t2_lvl, _t2 = row_with(rows, " T-002 · 走通")
    ev_group_lvl, _ = row_with(rows, "T-002/g:evidence")
    ev_dir_lvl, _ = row_with(rows, "📄 T-002/evidence ·")
    ev_file_lvl, _ = row_with(rows, "T-002/evidence/03-pytest")
    assert t2_lvl == 2 and ev_group_lvl == t2_lvl + 1
    assert ev_dir_lvl == ev_group_lvl + 1 and ev_file_lvl == ev_dir_lvl + 1
    # From the task node to the concrete evidence file: exactly 3 expansions.
    assert ev_file_lvl - t2_lvl <= 3
    # Same bound applies to task -> PR.
    pr_group_lvl, _ = row_with(rows, "T-002/g:prs")
    pr_lvl, _ = row_with(rows, "PR:ismaelliang/qt-snapshot-recorder#1")
    assert pr_lvl - t2_lvl <= 3 and pr_group_lvl > t2_lvl


def test_markmap_lines_have_icon_id_links_and_titles():
    qt = load_view("qt")
    nodes = qt["nodes"]
    rows = parse_markmap(vr.render_markmap(qt, depth="all"))
    seen: set[str] = set()
    for _level, content in rows:
        if content.startswith("… +"):
            continue
        assert ord(content[0]) > 127, f"missing icon: {content!r}"
        assert " · " in content, f"missing phrase/state separators: {content!r}"
        # 行首固定为 "<图标> <节点ID>"；避免把依赖/待定列表里的 ID 误判为行节点。
        icon_and_id = content.split(" · ", 1)[0].split(" ", 1)
        assert len(icon_and_id) == 2 and icon_and_id[1] in nodes, (
            f"no node id in row: {content!r}"
        )
        nid = icon_and_id[1]
        seen.add(nid)
        node = nodes[nid]
        if node.get("sources"):
            assert "](http" in content, f"node {nid} has sources but no link"
            for src in node["sources"]:
                if isinstance(src, dict) and src.get("exists") is True:
                    assert src["url"] in content, f"missing source url for {nid}"
        else:
            assert node.get("kind") == "group"
            assert "](http" not in content
    assert "T-002" in seen and "T-001" in seen and "T-002/D1" in seen
    assert "T-002/evidence/03-pytest" in seen
    assert all(len(n["title"]) <= vr.TITLE_MAX for n in nodes.values())

    # Long synthetic title is truncated to <= 40 chars plus ellipsis.
    long_title = "L" * 60
    view = make_view({"n": {"id": "n", "kind": "task", "title": long_title, "children": []}}, "n")
    line = vr.render_markmap(view).splitlines()[0]
    title_segment = line.split(" · ")[1]
    assert len(title_segment) <= vr.TITLE_MAX and title_segment.endswith("…")
    assert "L" * 41 not in line


def test_text_lines_root_and_header_contract():
    for name in ("qt", "team"):
        view = load_view(name)
        text = vr.render_text(view)
        lines = text.splitlines()
        assert 1 <= len(lines) <= 10
        assert view["meta"]["as_of"] in lines[0]
        assert view["meta"]["head"] in lines[0]
        assert view["project"]["name"] in lines[0]
        assert all(len(line) <= 100 for line in lines), [len(x) for x in lines]
        assert any("--node" in line for line in lines)
        assert any("--format html" in line for line in lines)
        # One-line phrases: no markdown tables, no multi-line paragraphs.
        assert not any(line.startswith("|") for line in lines)

    qt = load_view("qt")
    lines = vr.render_text(qt).splitlines()
    assert len(lines) == 10
    task_lines = [line for line in lines if line.startswith(("⏳ T-001", "✅ T-002"))]
    assert len(task_lines) == 2
    assert "T-001" in task_lines[0] and "planning" in task_lines[0]
    assert "T-002" in task_lines[1] and "done" in task_lines[1]
    assert any("⚠️" in line and "以平台为准" in line for line in lines)
    assert any("定位：" in line for line in lines)
    assert any("待决定：" in line for line in lines)
    assert any("平台概览：" in line for line in lines)
    assert any("风险：" in line for line in lines)


def test_text_node_drilldown_bounded():
    qt = load_view("qt")
    t2 = vr.render_text(qt, node_id="T-002").splitlines()
    assert len(t2) <= 10
    assert qt["meta"]["as_of"] in t2[0]
    assert any("✅ T-002" in line and "done" in line for line in t2)
    assert any("验收：" in line for line in t2)
    assert any("证据：" in line and "03-pytest.txt" in line for line in t2)
    assert any("PR #1" in line and "PR #2" in line for line in t2)
    assert any("--node T-002/" in line for line in t2)

    t1 = vr.render_text(qt, node_id="T-001").splitlines()
    assert len(t1) <= 10
    joined = "\n".join(t1)
    for sid in ("T-001/S1", "T-001/S2", "T-001/S3", "T-001/S4", "T-001/S5"):
        assert sid in joined
    for did in ("T-001/D1", "T-001/D2", "T-001/D3"):
        assert did in joined

    team = load_view("team")
    pb = vr.render_text(team, node_id="PLAN-BRIDGE-001").splitlines()
    assert len(pb) <= 10
    for sid in ("PLAN-BRIDGE-001/S1", "PLAN-BRIDGE-001/S4"):
        assert any(sid in line for line in pb)


def test_render_text_paths_replaces_viewhint_within_line_cap():
    qt = load_view("qt")
    html_path = "runs/views/qt-snapshot-recorder-20261215-170000.html"
    json_path = "runs/views/qt-snapshot-recorder-20261215-170000.view.json"
    text = vr.render_text(qt, paths={"html": html_path, "json": json_path})
    lines = text.splitlines()
    assert len(lines) <= 10
    hint = [line for line in lines if html_path in line]
    assert len(hint) == 1
    assert json_path in hint[0]
    assert "html=" in hint[0] and "json=" in hint[0]
    assert not any("--format html" in line for line in lines)

    only_html = vr.render_text(qt, paths={"html": html_path}).splitlines()
    assert len(only_html) <= 10
    assert any(html_path in line and "json=" not in line for line in only_html)

    # 完整路径即使超过 100 字符也不截断；总行数仍受 max_lines 约束。
    long_html = "runs/views/" + "x" * 110 + ".html"
    long_lines = vr.render_text(qt, paths={"html": long_html}).splitlines()
    assert len(long_lines) <= 10
    assert long_html in "\n".join(long_lines)

    # Empty/blank paths fall back to the command hint.
    fallback = vr.render_text(qt, paths={}).splitlines()
    assert any("--format html" in line for line in fallback)
    blank = vr.render_text(qt, paths={"html": "  "}).splitlines()
    assert any("--format html" in line for line in blank)
    with pytest.raises(ValueError):
        vr.render_text(qt, paths=["not", "a", "dict"])  # type: ignore[arg-type]


def test_icons_in_rendered_output():
    qt = load_view("qt")
    md = vr.render_markmap(qt, depth="all")
    assert "⏳ T-001" in md
    assert "✅ T-002" in md
    assert "🛑 REVIEW-T-002" in md
    assert "✅ GATE-T-002" in md
    assert "⚠️ lifecycle: ready→done" in md
    text = vr.render_text(qt)
    assert "⏳ T-001" in text and "✅ T-002" in text
    assert "🛑 REVIEW-T-002" in text

    synthetic = make_view(
        {
            "p": {"id": "p", "kind": "project", "title": "P", "children": ["t"], "sources": []},
            "t": {
                "id": "t",
                "kind": "task",
                "title": "Task",
                "children": [],
                "lifecycle": "blocked",
                "missing": ["gate"],
                "sources": [],
            },
        },
        "p",
    )
    out = vr.render_markmap(synthetic)
    assert "⛔ t · Task · blocked" in out
    assert "❓ missing: gate" in out


# ---------------------------------------------------------------------------
# A5: deterministic rendering + golden snapshots + canonical JSON
# ---------------------------------------------------------------------------


def test_render_deterministic_and_matches_golden_snapshots():
    cases = [
        ("qt", "qt.markmap.md", "qt.text"),
        ("team", "team.markmap.md", "team.text"),
    ]
    for name, markmap_golden, text_golden in cases:
        view = load_view(name)
        md_a = vr.render_markmap(view)
        md_b = vr.render_markmap(copy.deepcopy(view))
        assert md_a.encode("utf-8") == md_b.encode("utf-8")
        assert md_a == golden_text(markmap_golden)

        txt_a = vr.render_text(view)
        txt_b = vr.render_text(copy.deepcopy(view))
        assert txt_a.encode("utf-8") == txt_b.encode("utf-8")
        assert txt_a == golden_text(text_golden)


def test_render_delta_golden_snapshot_and_determinism():
    qt = load_view("qt")
    prev = copy.deepcopy(qt)
    prev["nodes"]["T-002"]["lifecycle"] = "planning"
    prev["nodes"]["T-002"]["status"] = "doc:planning"
    prev["nodes"]["T-002"]["conflicts"] = []
    first = vr.render_delta(prev, qt)
    second = vr.render_delta(copy.deepcopy(prev), copy.deepcopy(qt))
    assert first == second == golden_text("qt.delta.txt")
    assert len(first.splitlines()) <= 10
    assert "🔄 T-002" in first and "⚠️ 新冲突 T-002" in first


def test_schema_and_json_roundtrip_deterministic():
    qt = load_view("qt")
    out1 = vr.render_json(qt)
    out2 = vr.render_json(copy.deepcopy(qt))
    assert out1 == out2
    assert out1 == vm.serialize_view_model(qt)
    assert json.loads(out1) == qt
    assert out1.endswith("\n")
    # sorted keys, canonical indentation
    assert out1 == json.dumps(qt, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with pytest.raises(ValueError):
        vr.render_json(["not", "a", "dict"])


# ---------------------------------------------------------------------------
# A6: runtime outputs / offline HTML / discovery / pruning
# ---------------------------------------------------------------------------


def test_render_html_stub_success_meta_and_offline(tmp_path):
    qt = load_view("qt")
    captured: list[list[str]] = []

    def runner(cmd: list[str]):
        captured.append(list(cmd))
        out = Path(cmd[cmd.index("-o") + 1])
        out.write_text(OFFLINE_HTML, encoding="utf-8")
        return stub_result(0)

    result = vr.render_html(
        qt,
        tmp_path,
        project="qt-snapshot-recorder",
        stamp="20261215-170000",
        markmap_bin="/stub/markmap",
        runner=runner,
    )
    md_path = Path(result["md"])
    html_path = Path(result["html"])
    assert md_path.name == "qt-snapshot-recorder-20261215-170000.md"
    assert html_path.name == "qt-snapshot-recorder-20261215-170000.html"
    assert md_path.exists() and html_path.exists()
    assert md_path.read_text(encoding="utf-8") == vr.render_markmap(qt)
    html = html_path.read_text(encoding="utf-8")
    assert vr.validate_offline_html(html) == []
    assert "derived view" in html
    assert qt["meta"]["as_of"] in html
    assert qt["meta"]["head"] in html
    assert '<meta name="view-as_of"' in html and '<meta name="view-head"' in html
    assert result["as_of"] == qt["meta"]["as_of"]
    assert result["head"] == qt["meta"]["head"]
    assert result["project"] == "qt-snapshot-recorder"
    assert result["stamp"] == "20261215-170000"

    assert len(captured) == 1
    cmd = captured[0]
    assert cmd[0] == "/stub/markmap"
    assert cmd[1] == str(md_path)
    assert cmd[cmd.index("-o") + 1].endswith(".html.tmp")
    assert "--no-open" in cmd and "--offline" in cmd
    assert "-y" not in cmd
    # N5: 返回的 command 指向最终 html 路径，而非已删除的临时文件。
    assert result["command"][result["command"].index("-o") + 1] == str(html_path)
    # Temporary output is moved, not left behind.
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        ["qt-snapshot-recorder-20261215-170000.md", "qt-snapshot-recorder-20261215-170000.html"]
    )


def test_render_html_with_stub_executable(tmp_path):
    qt = load_view("qt")
    stub = write_stub_script(
        tmp_path,
        "markmap-stub",
        f"#!{sys.executable}\n"
        "import pathlib, sys\n"
        "args = sys.argv[1:]\n"
        "out = args[args.index('-o') + 1]\n"
        "pathlib.Path(out).write_text("
        "'<html><head><title>stub</title></head><body>ok</body></html>', encoding='utf-8')\n",
    )
    out_dir = tmp_path / "out"
    result = vr.render_html(
        qt,
        out_dir,
        project="qt-snapshot-recorder",
        stamp="20261215-170001",
        markmap_bin=str(stub),
    )
    assert Path(result["md"]).exists()
    html = Path(result["html"]).read_text(encoding="utf-8")
    assert "derived view" in html and "as_of=" in html and "head=" in html
    assert vr.validate_offline_html(html) == []

    failing = write_stub_script(
        tmp_path,
        "markmap-fail",
        f"#!{sys.executable}\nimport sys\nsys.stderr.write('boom-stub')\nsys.exit(3)\n",
    )
    before = {p.name for p in out_dir.iterdir()}
    with pytest.raises(vr.RenderError) as exc:
        vr.render_html(
            qt,
            out_dir,
            project="qt-snapshot-recorder",
            stamp="20261215-170002",
            markmap_bin=str(failing),
        )
    assert "exit code 3" in str(exc.value) and "boom-stub" in str(exc.value)
    assert "markmap-cli" in str(exc.value)
    after = {p.name for p in out_dir.iterdir()}
    assert after - before == {"qt-snapshot-recorder-20261215-170002.md"}
    assert not any(name.endswith(".tmp") for name in after)


@pytest.mark.parametrize("case", ["missing", "nonzero", "external", "no-output", "not-html", "timeout"])
def test_render_html_failures_keep_md_and_no_bad_html(tmp_path, case):
    qt = load_view("qt")
    out_dir = tmp_path / "out"
    stamp = "20261215-170003"
    md_name = f"qt-snapshot-recorder-{stamp}.md"
    html_name = f"qt-snapshot-recorder-{stamp}.html"

    kwargs: dict = {"markmap_bin": "/nonexistent/markmap", "runner": None}
    if case == "nonzero":
        kwargs["runner"] = lambda cmd: stub_result(2, "", "bad args")
    elif case == "external":
        kwargs["runner"] = html_runner(
            '<html><head><link rel="stylesheet" href="https://cdn.example.com/a.css">'
            '</head><body></body></html>'
        )
    elif case == "no-output":
        kwargs["runner"] = lambda cmd: stub_result(0)
    elif case == "not-html":
        kwargs["runner"] = html_runner("not really html")
    elif case == "timeout":
        def raiser(cmd):
            raise subprocess.TimeoutExpired(cmd, 1)

        kwargs["runner"] = raiser

    expected_fragment = {
        "missing": "not found",
        "nonzero": "exit code 2",
        "external": "non-offline",
        "no-output": "no HTML output",
        "not-html": "invalid HTML",
        "timeout": "markmap invocation failed",
    }[case]
    with pytest.raises(vr.RenderError) as exc:
        vr.render_html(
            qt, out_dir, project="qt-snapshot-recorder", stamp=stamp, **kwargs
        )
    assert expected_fragment in str(exc.value)
    assert md_name in {p.name for p in out_dir.iterdir()}
    assert not (out_dir / html_name).exists()
    assert not any(p.name.endswith(".tmp") for p in out_dir.iterdir())


def test_render_html_failure_removes_stale_html(tmp_path):
    qt = load_view("qt")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    stamp = "20261215-170008"
    stale_html = out_dir / f"qt-snapshot-recorder-{stamp}.html"
    stale_html.write_text("<html>stale</html>", encoding="utf-8")
    with pytest.raises(vr.RenderError):
        vr.render_html(
            qt,
            out_dir,
            project="qt-snapshot-recorder",
            stamp=stamp,
            markmap_bin="stub",
            runner=lambda cmd: stub_result(4, "", "render failed"),
        )
    assert not stale_html.exists()
    assert (out_dir / f"qt-snapshot-recorder-{stamp}.md").exists()
    assert not any(p.name.endswith(".tmp") for p in out_dir.iterdir())


def test_render_html_external_script_is_rejected(tmp_path):
    qt = load_view("qt")
    out_dir = tmp_path / "out"
    runner = html_runner(
        '<html><head><script src="https://cdn.example.com/a.js"></script></head></html>'
    )
    with pytest.raises(vr.RenderError) as exc:
        vr.render_html(
            qt,
            out_dir,
            project="qt-snapshot-recorder",
            stamp="20261215-170004",
            markmap_bin="stub",
            runner=runner,
        )
    assert "non-offline" in str(exc.value) and "script src" in str(exc.value)
    assert not (out_dir / "qt-snapshot-recorder-20261215-170004.html").exists()
    assert (out_dir / "qt-snapshot-recorder-20261215-170004.md").exists()


def test_validate_offline_html_direct():
    assert vr.validate_offline_html(OFFLINE_HTML) == []
    assert vr.validate_offline_html(
        '<link href="https://x.test/a.css" rel="stylesheet">'
    ) == ["external link href: https://x.test/a.css"]
    issues = vr.validate_offline_html(
        '<script src="http://x.test/a.js"></script><link rel="x" href="//y.test/b.css">'
    )
    assert issues == [
        "external script src: http://x.test/a.js",
        "external link href: //y.test/b.css",
    ]
    assert vr.validate_offline_html("") == ["empty HTML"]
    # Inline script/style is fine.
    assert vr.validate_offline_html("<html><script>var a=1;</script></html>") == []
    # N3: 属性名前缀边界避免误匹配 data-src / data-href。
    assert (
        vr.validate_offline_html(
            '<html><script data-src="https://x.test/a.js"></script>'
            '<link data-href="https://x.test/a.css" rel="x"></html>'
        )
        == []
    )


def test_markmap_discovery_order(monkeypatch):
    assert vr.discover_markmap_command("/explicit/mm") == ["/explicit/mm"]
    assert vr.discover_markmap_command(
        None, env={"MARKMAP_BIN": "/env/mm"}, which=lambda name: "/which/mm"
    ) == ["/env/mm"]
    assert vr.discover_markmap_command(
        None, env={}, which=lambda name: "/which/mm"
    ) == ["/which/mm"]
    fallback = vr.discover_markmap_command(None, env={}, which=lambda name: None)
    assert fallback == ["npx", "--no-install", "markmap"]
    assert "-y" not in fallback

    monkeypatch.setenv("MARKMAP_BIN", "/env/from-os")
    assert vr.discover_markmap_command(None, which=lambda name: "/which/mm") == [
        "/env/from-os"
    ]
    assert vr.discover_markmap_command("/explicit/mm") == ["/explicit/mm"]
    monkeypatch.delenv("MARKMAP_BIN")
    with pytest.raises(vr.RenderError):
        vr.discover_markmap_command("   ")
    with pytest.raises(vr.RenderError):
        vr.discover_markmap_command(123)  # type: ignore[arg-type]


def test_render_html_uses_discovery(monkeypatch, tmp_path):
    qt = load_view("qt")
    monkeypatch.setenv("MARKMAP_BIN", "/env/mm")
    captured: list[list[str]] = []

    def runner(cmd: list[str]):
        captured.append(list(cmd))
        Path(cmd[cmd.index("-o") + 1]).write_text(OFFLINE_HTML, encoding="utf-8")
        return stub_result(0)

    vr.render_html(qt, tmp_path, project="qt-snapshot-recorder", stamp="20261215-170005", runner=runner)
    assert captured[0][0] == "/env/mm"

    vr.render_html(
        qt,
        tmp_path,
        project="qt-snapshot-recorder",
        stamp="20261215-170006",
        markmap_bin="/explicit/mm",
        runner=runner,
    )
    assert captured[1][0] == "/explicit/mm"


def test_output_paths_and_timestamp(monkeypatch, tmp_path):
    paths = vr.output_paths(tmp_path, "qt-snapshot-recorder", "20261215-170000")
    assert paths == {
        "view_json": tmp_path / "qt-snapshot-recorder-20261215-170000.view.json",
        "md": tmp_path / "qt-snapshot-recorder-20261215-170000.md",
        "html": tmp_path / "qt-snapshot-recorder-20261215-170000.html",
        "facts_json": tmp_path / "qt-snapshot-recorder-20261215-170000.facts.json",
    }
    assert not tmp_path.exists() or list(tmp_path.iterdir()) == []
    for bad_project in ("", "../evil", "a/b", "..", ".hidden", None):
        with pytest.raises(ValueError):
            vr.output_paths(tmp_path, bad_project, "20261215-170000")
    for bad_stamp in ("", "2026-12-15", "20261215", "../x", "20261215-17000a", None):
        with pytest.raises(ValueError):
            vr.output_paths(tmp_path, "qt-snapshot-recorder", bad_stamp)

    qt = load_view("qt")
    monkeypatch.setattr(vr, "_now_stamp", lambda: "20261215-170007")
    out_dir = tmp_path / "out"
    result = vr.render_html(
        qt,
        out_dir,
        project="qt-snapshot-recorder",
        markmap_bin="stub",
        runner=html_runner(OFFLINE_HTML),
    )
    assert result["stamp"] == "20261215-170007"
    assert re.fullmatch(r"\d{8}-\d{6}", result["stamp"])
    assert Path(result["md"]).name == "qt-snapshot-recorder-20261215-170007.md"
    assert Path(result["html"]).exists()


def test_prune_runtime_views(tmp_path, monkeypatch):
    out = tmp_path / "views"
    out.mkdir()
    stamps = ["20261215-170001", "20261215-170002", "20261215-170003", "20261215-170004"]
    for stamp in stamps:
        for suffix in (".view.json", ".md", ".html", ".facts.json"):
            (out / f"qt-snapshot-recorder-{stamp}{suffix}").write_text("x", encoding="utf-8")
    # Unrelated files must never be touched.
    keep_files = [
        "other-20261215-170001.md",
        "qt-snapshot-recorder-notes.md",
        "qt-snapshot-recorder-20261215-170001.md.bak",
        "readme.txt",
    ]
    for name in keep_files:
        (out / name).write_text("keep", encoding="utf-8")
    (out / "subdir").mkdir()
    (out / "qt-snapshot-recorder-20261215-000000.md").mkdir()

    result = vr.prune_runtime_views(out, "qt-snapshot-recorder", keep=2)
    assert result["errors"] == []
    assert result["kept_stamps"] == stamps[-2:]
    assert result["removed_stamps"] == stamps[:2]
    assert len(result["removed"]) == 8
    for stamp in stamps[:2]:
        for suffix in (".view.json", ".md", ".html", ".facts.json"):
            assert not (out / f"qt-snapshot-recorder-{stamp}{suffix}").exists()
    for stamp in stamps[-2:]:
        for suffix in (".view.json", ".md", ".html", ".facts.json"):
            assert (out / f"qt-snapshot-recorder-{stamp}{suffix}").exists()
    for name in keep_files:
        assert (out / name).exists()
    assert (out / "subdir").is_dir()
    assert (out / "qt-snapshot-recorder-20261215-000000.md").is_dir()

    # keep=0 keeps everything.
    result0 = vr.prune_runtime_views(out, "qt-snapshot-recorder", keep=0)
    assert result0["removed"] == [] and result0["kept_stamps"] == stamps[-2:]

    # none other project prefix touched; nonexistent dir is a no-op.
    assert vr.prune_runtime_views(tmp_path / "missing", "qt-snapshot-recorder") ["removed"] == []
    with pytest.raises(ValueError):
        vr.prune_runtime_views(out, "qt-snapshot-recorder", keep=-1)
    with pytest.raises(ValueError):
        vr.prune_runtime_views(out, "../bad", keep=1)


def test_prune_runtime_views_records_deletion_errors(tmp_path, monkeypatch):
    out = tmp_path / "views"
    out.mkdir()
    for stamp in ("20261215-170001", "20261215-170002"):
        (out / f"proj-{stamp}.md").write_text("x", encoding="utf-8")
        (out / f"proj-{stamp}.view.json").write_text("x", encoding="utf-8")

    real_unlink = vr._unlink_path

    def flaky(path: Path):
        if "20261215-170001" in path.name:
            raise OSError("disk is read-only")
        real_unlink(path)

    monkeypatch.setattr(vr, "_unlink_path", flaky)
    result = vr.prune_runtime_views(out, "proj", keep=1)
    assert result["errors"] and "disk is read-only" in result["errors"][0]["error"]
    assert result["removed_stamps"] == []
    assert result["kept_stamps"] == ["20261215-170002"]
    assert (out / "proj-20261215-170001.md").exists()
    assert (out / "proj-20261215-170002.md").exists()


# ---------------------------------------------------------------------------
# A7: links rendering and no network activity
# ---------------------------------------------------------------------------


def test_links_rendered_for_dirs_files_pr_release_and_facts():
    qt = load_view("qt")
    assert qt["meta"]["link_issues"] == []
    for name in ("qt", "team"):
        view = load_view(name)
        for nid, node_data in view["nodes"].items():
            for src in node_data.get("sources") or []:
                if not isinstance(src, dict):
                    continue
                assert "exists" in src, nid
                if src.get("exists") is True and src.get("url"):
                    url = src["url"]
                    assert url.startswith("https://github.com/"), (nid, url)
                    assert re.search(
                        r"/(?:blob|tree)/[^/]+/|/(?:pull|releases/tag|commit)/", url
                    ), (nid, url)

    md = vr.render_markmap(qt, depth="all")
    # directory link (/tree/), file link (/blob/ with anchor), PR, release and commit URLs
    assert "(https://github.com/ismaelliang/qt-snapshot-recorder/tree/develop/docs/adr)" in md
    assert "docs/INDEX.md#t-002-d1)" in md
    assert "https://github.com/ismaelliang/qt-snapshot-recorder/pull/1)" in md
    assert "https://github.com/ismaelliang/qt-snapshot-recorder/releases/tag/v0.1.0)" in md
    assert "https://github.com/ismaelliang/qt-snapshot-recorder/commit/d1e0f1bbc6ac930c4f75d84c90e822a11f90a635)" in md
    assert "docs/evidence/T-002/03-pytest.txt" in md

    team = load_view("team")
    team_md = vr.render_markmap(team, depth="all")
    assert "https://github.com/ismaelliang/agent-team-os/pull/7)" in team_md
    assert "https://github.com/ismaelliang/agent-team-os/blob/main/docs/plans/PLAN-BRIDGE-001.md" in team_md


def test_links_missing_sources_show_question_mark_and_no_fake_links():
    assert (
        vr.format_source_link(
            {
                "label": "docs/missing.md",
                "path": "docs/missing.md",
                "url": "https://github.com/o/r/blob/main/docs/missing.md",
                "exists": False,
            }
        )
        == "❓ [docs/missing.md](https://github.com/o/r/blob/main/docs/missing.md)"
    )
    assert (
        vr.format_source_link({"label": "docs/local.md", "path": "docs/local.md", "exists": True})
        == "❓ docs/local.md"
    )
    assert vr.format_source_link({"label": "x", "url": "javascript:alert(1)"}) == "❓ x"
    assert vr.format_source_link({"label": "x", "url": "not a url"}) == "❓ x"
    assert vr.format_source_link("bad") == "❓ invalid-source"

    view = make_view(
        {
            "p": {"id": "p", "kind": "project", "title": "P", "children": ["t"], "sources": []},
            "t": {
                "id": "t",
                "kind": "task",
                "title": "Task",
                "children": [],
                "lifecycle": "planning",
                "missing": ["gate"],
                "sources": [
                    {
                        "type": "doc",
                        "path": "docs/missing.md",
                        "url": "https://github.com/o/r/blob/main/docs/missing.md",
                        "exists": False,
                        "label": "docs/missing.md",
                    }
                ],
            },
        },
        "p",
    )
    md = vr.render_markmap(view)
    assert "❓ [docs/missing.md](https://github.com/o/r/blob/main/docs/missing.md)" in md
    assert "❓ missing: gate" in md
    text = vr.render_text(view)
    assert len(text.splitlines()) <= 10


def test_links_no_network_and_no_subprocess_for_pure_renderers(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/subprocess must not be used by pure renderers")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)

    qt = load_view("qt")
    team = load_view("team")
    prev = copy.deepcopy(qt)
    prev["nodes"]["T-001"]["lifecycle"] = "ready"
    for view in (qt, team):
        vr.render_markmap(view, depth="all")
        vr.render_markmap(view, node_id=view["root_id"])
        vr.render_text(view)
        vr.render_text(view, node_id=list(view["nodes"])[-1])
        vr.render_text(view, since=prev)
        vr.render_delta(prev, view)
        vr.render_json(view)
        vr.validate_polish(view, [{"id": k, "title": v["title"]} for k, v in view["nodes"].items()])


# ---------------------------------------------------------------------------
# A11: secrets, polish validator, default-off LLM/env behaviour
# ---------------------------------------------------------------------------


SECRET_CANARIES = [
    "ghp_" + "A" * 36,
    "github_pat_" + "B" * 22,
    "sk-" + "C" * 20,
    "LARK_APP_SECRET=secret-canary-value",
    "secret-canary-value",
]


def test_no_secret_leak_in_outputs(monkeypatch, tmp_path):
    for idx, value in enumerate(SECRET_CANARIES[:-1]):
        key = value.split("=", 1)[0] if "=" in value else f"CANARY_{idx}"
        monkeypatch.setenv(key, value.split("=", 1)[-1] if "=" in value else value)
    monkeypatch.setenv("GITHUB_TOKEN", SECRET_CANARIES[0])
    monkeypatch.setenv("LARK_APP_SECRET", "secret-canary-value")

    qt = load_view("qt")
    md = vr.render_markmap(qt, depth="all")
    text = vr.render_text(qt)
    delta = vr.render_delta(copy.deepcopy(qt), qt)
    payload = vr.render_json(qt)
    result = vr.render_html(
        qt,
        tmp_path,
        project="qt-snapshot-recorder",
        stamp="20261215-170000",
        markmap_bin="stub",
        runner=html_runner(OFFLINE_HTML),
    )
    html = Path(result["html"]).read_text(encoding="utf-8")
    blob = "\n".join([md, text, delta, payload, html])
    for pattern in ("ghp_", "github_pat_", "sk-", "LARK_APP_SECRET"):
        assert pattern not in blob
    for canary in SECRET_CANARIES:
        assert canary.split("=", 1)[-1] not in blob
    assert vr.validate_offline_html(html) == []
    assert not re.search(r"<script[^>]+src=\"https?://", html, re.I)
    assert not re.search(r"<link[^>]+href=\"https?://", html, re.I)


def test_render_html_failure_stderr_redacts_secrets(monkeypatch, tmp_path):
    for idx, value in enumerate(SECRET_CANARIES[:-1]):
        key = value.split("=", 1)[0] if "=" in value else f"CANARY_{idx}"
        monkeypatch.setenv(key, value.split("=", 1)[-1] if "=" in value else value)
    monkeypatch.setenv("GITHUB_TOKEN", SECRET_CANARIES[0])
    monkeypatch.setenv("LARK_APP_SECRET", "secret-canary-value")

    qt = load_view("qt")
    leaked_stderr = (
        "auth failed: "
        + " ".join(SECRET_CANARIES)
        + " LARK_APP_SECRET=secret-canary-value"
    )
    with pytest.raises(vr.RenderError) as exc:
        vr.render_html(
            qt,
            tmp_path,
            project="qt-snapshot-recorder",
            stamp="20261215-170000",
            markmap_bin="stub",
            runner=lambda cmd: stub_result(2, "", leaked_stderr),
        )
    message = str(exc.value)
    assert "exit code 2" in message
    assert "[REDACTED]" in message
    for pattern in ("ghp_", "github_pat_", "sk-", "LARK_APP_SECRET"):
        assert pattern not in message
    for canary in SECRET_CANARIES:
        assert canary.split("=", 1)[-1] not in message
    assert not (tmp_path / "qt-snapshot-recorder-20261215-170000.html").exists()
    assert (tmp_path / "qt-snapshot-recorder-20261215-170000.md").exists()


def test_module_has_no_network_or_llm_imports_and_env_reads_only_in_discovery():
    source = (ROOT / "scripts" / "view_render.py").read_text(encoding="utf-8")
    assert not re.search(
        r"^\s*(?:import|from)\s+(?:requests|urllib|http|openai|anthropic|socket)\b",
        source,
        re.M,
    )
    before_discovery = source.split("def discover_markmap_command", 1)[0]
    assert "os.environ" not in before_discovery
    after_discovery = source.split("def discover_markmap_command", 1)[1]
    assert "os.environ" in after_discovery


def test_polish_valid_apply_and_default_off(monkeypatch):
    qt = load_view("qt")
    nodes = qt["nodes"]
    original_titles = {nid: data["title"] for nid, data in nodes.items()}
    proposals = [{"id": nid, "title": data["title"]} for nid, data in nodes.items()]
    assert vr.validate_polish(qt, proposals) == []

    target = "T-001"
    assert nodes[target]["sources"]
    old_title = nodes[target]["title"]
    proposals = copy.deepcopy(proposals)
    for item in proposals:
        if item["id"] == target:
            item["title"] = "au 500ms 快照录制器（录制核心）"
    assert vr.validate_polish(qt, proposals) == []

    polished = vr.apply_title_polish(qt, proposals)
    assert polished is not qt
    # Original view untouched (no partial / in-place application).
    assert {nid: data["title"] for nid, data in qt["nodes"].items()} == original_titles
    new_node = polished["nodes"][target]
    assert new_node["title"] == "au 500ms 快照录制器（录制核心）"
    assert new_node["provenance"] == "llm"
    assert new_node["original_title"] == old_title
    assert new_node["source_refs"] == [
        src["url"] for src in nodes[target]["sources"]
    ] + [src["path"] for src in nodes[target]["sources"] if src.get("path")]
    # Non-title fields unchanged.
    for key in ("lifecycle", "status", "conflicts", "sources", "children"):
        assert new_node.get(key) == nodes[target].get(key)
    # Other nodes still validated/unchanged unless proposed.
    assert polished["nodes"]["T-002"]["title"] == nodes["T-002"]["title"]

    # Default rendering is deterministic and never invokes an LLM or reads env.
    monkeypatch.setenv("MARKMAP_BIN", "/should/not/be/used")
    monkeypatch.setattr(socket, "socket", lambda *a, **k: (_ for _ in ()).throw(AssertionError("net")))
    assert "au 500ms 快照录制器（录制核心）" not in vr.render_markmap(qt)
    assert vr.render_text(qt) == vr.render_text(qt)


def test_polish_validator_rejects_invalid_proposals():
    qt = load_view("qt")
    nodes = qt["nodes"]
    valid = [{"id": nid, "title": data["title"]} for nid, data in nodes.items()]

    snapshot = copy.deepcopy(qt)
    with pytest.raises(vr.PolishError):
        vr.apply_title_polish(qt, valid[:-1])
    assert qt == snapshot  # invalid set rejected without partial mutation
    # (sanity) whole-set valid baseline has no errors
    assert vr.validate_polish(qt, valid) == []
    # apply baseline succeeds; invalid below never mutates input.
    polished_base = vr.apply_title_polish(qt, copy.deepcopy(valid))
    assert polished_base["nodes"]["T-001"]["provenance"] == "llm"

    def first_errors(proposals, view=qt):
        return vr.validate_polish(view, proposals)

    assert first_errors("not a list")
    assert vr.validate_polish(None, valid)
    assert vr.validate_polish({"nodes": {}}, valid)
    assert first_errors(valid[:-1]) and any("missing proposal id" in e for e in first_errors(valid[:-1]))
    extra = valid + [{"id": "Z-999", "title": "extra"}]
    assert any("extra proposal id" in e for e in first_errors(extra))
    dup = valid + [dict(valid[0])]
    assert any("duplicate proposal id" in e for e in first_errors(dup))
    assert any(e.startswith("proposal[0]") or "must be an object" in e for e in first_errors([valid[0], "x"]))

    def mutate(title=None, **changes):
        props = copy.deepcopy(valid)
        item = dict(props[0])
        if title is not None:
            item["title"] = title
        item.update(changes)
        props[0] = item
        return props

    assert any("empty title" in e or "non-empty" in e for e in first_errors(mutate("   ")))
    assert any("single-line" in e for e in first_errors(mutate("第一行\n第二行")))
    assert any("leading/trailing" in e for e in first_errors(mutate(" 标题 ")))
    assert any("Markdown links" in e for e in first_errors(mutate("[x](https://evil.test)")))
    assert any("URLs" in e for e in first_errors(mutate("见 http://evil.test")))
    assert any("HTML" in e for e in first_errors(mutate("<b>bad</b>")))
    assert any("only id/title allowed" in e for e in first_errors(mutate(lifecycle="done")))
    missing_key_props = [{"id": valid[0]["id"]}] + valid[1:]
    assert any("missing keys" in e for e in first_errors(missing_key_props))
    # Rule 3: fabricated facts/tokens must already exist in that node's corpus.
    num_errs = first_errors(mutate("版本 999 说明"))
    assert any("number not in view: 999" in e for e in num_errs)
    id_errs = first_errors(mutate("修复 T-999 的问题"))
    assert any("ID/code not in view: T-999" in e for e in id_errs)
    sha_errs = first_errors(mutate("提交 deadbeefcafe"))
    assert any("SHA not in view: deadbeefcafe" in e for e in sha_errs)
    pr_errs = first_errors(mutate("见 #999"))
    assert any("PR number not in view: #999" in e for e in pr_errs)
    status_errs = first_errors(mutate("状态 rejected"))
    assert any("status word not in view: rejected" in e for e in status_errs)

    # A11: title length > 40 rejected; 40-char boundary accepted (S3).
    too_long = first_errors(mutate("测" * 41))
    assert any("exceeds 40 chars (41)" in e for e in too_long)
    assert first_errors(mutate("测" * 40)) == []

    # 普通英文词不应被误判为 SHA/代号（acceded/T-shirt）。
    assert first_errors(mutate("acceded T-shirt")) == []

    bad_props = mutate("版本 999 说明")
    snapshot = copy.deepcopy(qt)
    with pytest.raises(vr.PolishError) as exc:
        vr.apply_title_polish(qt, bad_props)
    assert "999" in str(exc.value)
    assert qt == snapshot  # fail loud, no partial application


def test_polish_uses_per_node_corpus_and_exact_token_sets():
    qt = load_view("qt")
    assert "v0.1.0" not in qt["nodes"]["T-001"]["title"]

    def props_with(target: str, title: str) -> list[dict]:
        props = [
            {"id": nid, "title": data["title"]}
            for nid, data in qt["nodes"].items()
        ]
        for item in props:
            if item["id"] == target:
                item["title"] = title
        return props

    # M1: tokens only present on T-002 / PR nodes must be rejected for T-001.
    cross_node = props_with("T-001", "发布 v0.1.0 done merged")
    errors = vr.validate_polish(qt, cross_node)
    assert any("T-001: title introduces number not in view: 0" in e for e in errors)
    assert any("status word not in view: done" in e for e in errors)
    assert any("status word not in view: merged" in e for e in errors)
    assert any("ID/code not in view: v0" in e for e in errors)
    snapshot = copy.deepcopy(qt)
    with pytest.raises(vr.PolishError):
        vr.apply_title_polish(qt, cross_node)
    assert qt == snapshot

    # Same tokens are allowed when they appear in that node's source_excerpts.
    excerpts = {"T-001": ["S2 已合并 v0.1.0 done merged 2026-12-15"]}
    excerpt_props = props_with("T-001", "已发布 v0.1.0 done merged")
    assert vr.validate_polish(qt, excerpt_props, excerpts=excerpts) == []
    polished = vr.apply_title_polish(qt, excerpt_props, excerpts=excerpts)
    assert polished["nodes"]["T-001"]["title"] == "已发布 v0.1.0 done merged"

    # Excerpts are per-node: T-001's excerpt must not authorize T-002's title.
    leak_props = props_with("T-002", "已发布 v0.1.0 done merged")
    leak_errors = vr.validate_polish(qt, leak_props, excerpts=excerpts)
    assert any(e.startswith("T-002:") for e in leak_errors)

    # Node's own `source_excerpts` field works without the optional parameter.
    synthetic = make_view(
        {
            "p": {"id": "p", "kind": "project", "title": "P", "children": ["a", "b"]},
            "a": {
                "id": "a",
                "kind": "task",
                "title": "任务 a",
                "children": [],
                "source_excerpts": ["版本 42 代号 ADR-009"],
            },
            "b": {"id": "b", "kind": "task", "title": "任务 b", "children": []},
        },
        "p",
    )
    syn_props = [
        {"id": nid, "title": data["title"]}
        for nid, data in synthetic["nodes"].items()
    ]
    for item in syn_props:
        if item["id"] == "a":
            item["title"] = "版本 42 ADR-009"
    assert vr.validate_polish(synthetic, syn_props) == []
    for item in syn_props:
        if item["id"] == "b":
            item["title"] = "版本 42 ADR-009"
    syn_errors = vr.validate_polish(synthetic, syn_props)
    assert any(e.startswith("b:") for e in syn_errors)


# ---------------------------------------------------------------------------
# delta + text --since + empty/abnormal input handling
# ---------------------------------------------------------------------------


def test_delta_changes_no_change_and_line_cap():
    qt = load_view("qt")
    assert vr.render_delta(qt, qt) == "状态变化：无状态变化\n"
    assert len(vr.render_delta(qt, qt).splitlines()) == 1

    prev = copy.deepcopy(qt)
    prev["nodes"]["T-001"]["lifecycle"] = "doing"
    prev["nodes"]["T-001"]["status"] = "doc:doing"
    prev["nodes"]["T-002"]["lifecycle"] = "planning"
    prev["nodes"]["T-002"]["status"] = "doc:planning"
    prev["nodes"]["T-002"]["conflicts"] = []
    lines = vr.render_delta(prev, qt).splitlines()
    assert len(lines) <= 10
    assert any(line.startswith("🔄 T-001") and "doing→planning" in line for line in lines)
    assert any(line.startswith("🔄 T-002") and "planning→done" in line for line in lines)
    assert any(line.startswith("⚠️ 新冲突 T-002") for line in lines)

    # Added / removed node lines.
    cur = copy.deepcopy(qt)
    cur["nodes"]["T-099"] = {
        "id": "T-099",
        "kind": "task",
        "title": "新任务",
        "lifecycle": "planning",
        "status": "doc:planning",
        "children": [],
    }
    del cur["nodes"]["R-008"]
    cur["nodes"]["project:qt-snapshot-recorder/g:risks"]["children"] = [
        c for c in cur["nodes"]["project:qt-snapshot-recorder/g:risks"]["children"] if c != "R-008"
    ]
    delta = vr.render_delta(qt, cur)
    assert "➕ T-099" in delta
    assert "➖ R-008" in delta

    # More than max_lines changes are capped with a summary line.
    many_prev = copy.deepcopy(qt)
    many_cur = copy.deepcopy(qt)
    changed = [nid for nid, n in many_cur["nodes"].items() if n.get("kind") == "task"][0]
    many_prev["nodes"][changed]["lifecycle"] = "doing"
    # create 15 synthetic changed slices
    for i in range(15):
        sid = f"T-001/S{90 + i}"
        many_cur["nodes"][sid] = {"id": sid, "kind": "slice", "title": f"slice {i}", "lifecycle": "ready", "status": "doc:ready", "children": []}
        many_prev["nodes"][sid] = {"id": sid, "kind": "slice", "title": f"slice {i}", "lifecycle": "planning", "status": "doc:planning", "children": []}
    capped = vr.render_delta(many_prev, many_cur)
    assert len(capped.splitlines()) <= 10
    assert "项变化" in capped.splitlines()[-1]
    capped2 = vr.render_delta(many_prev, many_cur, max_lines=3)
    assert len(capped2.splitlines()) <= 3
    capped1 = vr.render_delta(many_prev, many_cur, max_lines=1)
    assert len(capped1.splitlines()) == 1
    with pytest.raises(ValueError):
        vr.render_delta(qt, qt, max_lines=0)


def test_text_since_delta_within_ten_lines(tmp_path):
    qt = load_view("qt")
    prev = copy.deepcopy(qt)
    prev["nodes"]["T-001"]["lifecycle"] = "ready"
    prev["nodes"]["T-002"]["conflicts"] = []

    text = vr.render_text(qt, since=prev)
    lines = text.splitlines()
    assert len(lines) <= 10
    assert qt["meta"]["as_of"] in lines[0]
    assert any(line.startswith("🔄 T-001") for line in lines[1:])
    assert any(line.startswith("状态变化") or line.startswith("🔄") for line in lines[1:])

    no_change = vr.render_text(qt, since=qt).splitlines()
    assert len(no_change) <= 10
    assert no_change[1] == "状态变化：无状态变化"

    prev_path = tmp_path / "prev.view.json"
    prev_path.write_text(json.dumps(prev, ensure_ascii=False), encoding="utf-8")
    from_path = vr.render_text(qt, since=prev_path)
    assert from_path == text
    assert vr.render_text(qt, since=str(prev_path)) == text

    with pytest.raises(ValueError):
        vr.render_text(qt, since=tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        vr.render_text(qt, since=bad)
    bad2 = tmp_path / "list.json"
    bad2.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        vr.render_text(qt, since=bad2)
    with pytest.raises(TypeError):
        vr.render_text(qt, since=123)

    small = vr.render_text(qt, max_lines=1)
    assert len(small.splitlines()) == 1 and qt["meta"]["as_of"] in small
    with pytest.raises(ValueError):
        vr.render_text(qt, max_lines=0)


def test_empty_and_abnormal_inputs():
    qt = load_view("qt")
    for bad_view in (None, [], "x", {}, {"meta": {}, "project": {}, "nodes": {}, "root_id": "r"}):
        with pytest.raises(ValueError):
            vr.render_markmap(bad_view)
        with pytest.raises(ValueError):
            vr.render_text(bad_view)
    for bad_depth in (-1, True, 1.5, "deep", None):
        with pytest.raises(ValueError):
            vr.render_markmap(qt, depth=bad_depth)
    for bad_fanout in (0, -1, True, "10", None):
        with pytest.raises(ValueError):
            vr.render_markmap(qt, fanout=bad_fanout)
    for bad_node in ("missing-node", "", 5):
        with pytest.raises(ValueError):
            vr.render_markmap(qt, node_id=bad_node)
        with pytest.raises(ValueError):
            vr.render_text(qt, node_id=bad_node)

    bad_view = make_view(
        {
            "r": {"id": "r", "kind": "project", "title": "R", "children": ["ghost"]},
        },
        "r",
    )
    with pytest.raises(ValueError):
        vr.render_markmap(bad_view)
    bad_node_view = make_view({"r": "not-an-object"}, "r")
    with pytest.raises(ValueError):
        vr.render_markmap(bad_node_view)
    cycle_view = make_view(
        {
            "r": {"id": "r", "kind": "project", "title": "R", "children": ["c"]},
            "c": {"id": "c", "kind": "task", "title": "C", "children": ["r"]},
        },
        "r",
    )
    with pytest.raises(ValueError):
        vr.render_markmap(cycle_view, depth="all")
    with pytest.raises(ValueError):
        vr.render_markmap(cycle_view)

    # Minimal view with missing optional metadata still renders deterministically.
    minimal = make_view(
        {
            "r": {"id": "r", "kind": "project", "title": "Only", "children": []},
        },
        "r",
    )
    minimal["meta"] = {}
    minimal["project"] = {"name": "demo"}
    md = vr.render_markmap(minimal)
    assert md.startswith("# ") and "Only" in md
    text = vr.render_text(minimal).splitlines()
    assert len(text) <= 10 and "?" in text[0]

    # render_html validates out_dir and project/stamp.
    tmp_file = Path(__file__)
    with pytest.raises(ValueError):
        vr.render_html(minimal, tmp_file, project="demo", stamp="20261215-170000")
    with pytest.raises(ValueError):
        vr.render_html(minimal, tmp_file.parent, project="../bad", stamp="20261215-170000")
    with pytest.raises(ValueError):
        vr.render_html(minimal, tmp_file.parent, project="demo", stamp="bad-stamp")
