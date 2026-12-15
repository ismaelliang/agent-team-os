#!/usr/bin/env python3
"""Offline tests for PLAN-VIEW-001 S1 (view model builder + collector extensions)."""
from __future__ import annotations

import copy
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import collect_report_facts as crf  # noqa: E402
import lookup_id  # noqa: E402
import view_model as vm  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "view"
EXPECTED = FIX / "expected"
FIXED_TS = "2026-12-15T17:00:00+08:00"

PROJECT_SPECS = {
    "qt-snapshot-recorder": {
        "facts": "qt_status",
        "root": "qt_repo",
        "golden": "qt.view.json",
    },
    "agent-team-os": {
        "facts": "team_status",
        "root": "team_repo",
        "golden": "team.view.json",
    },
}


def load_projects_fixture() -> dict:
    return yaml.safe_load((FIX / "projects.yaml").read_text(encoding="utf-8"))


def project_config(name: str) -> dict:
    cfg = load_projects_fixture()
    proj = dict(cfg["projects"][name])
    proj["name"] = name
    proj.setdefault("team_repo", cfg.get("team_repo"))
    return proj


def load_facts(facts_name: str) -> dict:
    return json.loads((FIX / f"{facts_name}.facts.json").read_text(encoding="utf-8"))


def build_project(
    name: str,
    *,
    project_root: Path | None = None,
    facts: dict | None = None,
) -> dict:
    spec = PROJECT_SPECS[name]
    facts_data = facts if facts is not None else load_facts(spec["facts"])
    root = project_root if project_root is not None else FIX / spec["root"]
    return vm.build_view_model(
        project_config(name),
        facts_data,
        product_root=root,
        facts_path=f"tests/fixtures/view/{spec['facts']}.facts.json",
        facts_replay=True,
    )


def copy_qt_repo(tmp_path: Path) -> Path:
    dest = tmp_path / "qt_repo"
    shutil.copytree(FIX / "qt_repo", dest)
    return dest


def build_qt_from_root(root: Path, facts: dict | None = None) -> dict:
    return build_project("qt-snapshot-recorder", project_root=root, facts=facts)


def copy_team_repo(tmp_path: Path) -> Path:
    dest = tmp_path / "team_repo"
    shutil.copytree(FIX / "team_repo", dest)
    return dest


def build_team_from_root(root: Path, facts: dict | None = None) -> dict:
    return build_project("agent-team-os", project_root=root, facts=facts)


def set_card_status(root: Path, rel: str, status: str | None) -> None:
    p = root / rel
    text = p.read_text(encoding="utf-8")
    if status is None:
        text = re.sub(r"^Status:.*\n", "", text, count=1, flags=re.M)
    else:
        text = re.sub(r"^Status:.*$", f"Status: {status}", text, count=1, flags=re.M)
    p.write_text(text, encoding="utf-8")


def make_pr(
    number: int,
    *,
    repo: str,
    title: str,
    files: list[str] | None = None,
    merged: bool = False,
    checks: list[dict] | None = None,
    merge_commit_sha: str | None = None,
    body_excerpt: str = "",
) -> dict:
    pr = {
        "number": number,
        "title": title,
        "html_url": f"https://github.com/{repo}/pull/{number}",
        "state": "closed" if merged else "open",
        "merged": merged,
        "merged_at": "2026-12-15T10:00:00+08:00" if merged else None,
        "merged_by": "ismaelliang" if merged else None,
        "merge_commit_sha": merge_commit_sha,
        "base": "main" if merged else "develop",
        "head": f"feat/pr-{number}",
        "head_sha": "abc1234def5678",
        "labels": [],
        "additions": 1,
        "deletions": 0,
        "changed_files": len(files) if files is not None else None,
        "created_at": "2026-12-15T09:00:00+08:00",
        "updated_at": "2026-12-15T10:00:00+08:00",
        "files_truncated": False,
        "body_excerpt": body_excerpt,
        "reviews": [],
        "checks": list(checks or []),
    }
    if files is not None:
        pr["files"] = files
    return pr


def make_release(
    tag: str,
    *,
    repo: str,
    name: str | None = None,
    commit_sha: str | None = None,
    published_at: str = "2026-12-15T12:00:00+08:00",
) -> dict:
    return {
        "tag_name": tag,
        "name": name or tag,
        "created_at": published_at,
        "published_at": published_at,
        "html_url": f"https://github.com/{repo}/releases/tag/{tag}",
        "target_commitish": "main",
        "commit_sha": commit_sha,
        "commit_sha_source": "github" if commit_sha else None,
        "commit_sha_error": None if commit_sha else "unresolved",
    }


# ---------------------------------------------------------------------------
# product: T-001 / T-002 model semantics (A2/A3/A4/A5/A7)
# ---------------------------------------------------------------------------


def test_qt_t001_planning_lifecycle_and_plan_structure():
    view = build_project("qt-snapshot-recorder")
    nodes = view["nodes"]

    t1 = nodes["T-001"]
    assert t1["kind"] == "task"
    assert t1["lifecycle"] == "planning"
    assert t1["status"] == "doc:planning"
    assert t1["provenance"] == "doc"
    assert t1["conflicts"] == []
    assert t1["position"]["label"] == "主交付 → PLAN-001"
    # No business PR mapped to T-001.
    assert "T-001/g:prs" not in nodes
    assert not any(n["parent_id"] and n["parent_id"].startswith("T-001") and n["kind"] == "pr"
                   for n in nodes.values())
    assert [b["id"] for b in t1["blockers"]] == ["T-001/D1", "T-001/D2", "T-001/D3"]

    # Slices S1..S5 with dependencies from PLAN-001 table.
    slices = nodes["T-001/g:slices"]["children"]
    assert slices == [f"T-001/S{i}" for i in range(1, 6)]
    expected_deps = {
        "T-001/S1": [],
        "T-001/S2": ["T-001/S1"],
        "T-001/S3": ["T-001/S1", "T-001/S2"],
        "T-001/S4": ["T-001/S1", "T-001/S2", "T-001/S3"],
        "T-001/S5": ["T-001/S1", "T-001/S2", "T-001/S3", "T-001/S4"],
    }
    for sid, deps in expected_deps.items():
        sl = nodes[sid]
        assert sl["kind"] == "slice"
        assert sl["lifecycle"] == "unknown"
        assert sl["status"] == "pending"
        assert sl["provenance"] == "doc"
        assert sl["depends_on"] == deps
    assert nodes["T-001/S1"]["position"]["milestone_id"] == "T-001/M1"
    assert nodes["T-001/S3"]["position"]["milestone_id"] == "T-001/M2"
    assert nodes["T-001/S5"]["position"]["milestone_id"] == "T-001/M3"

    # Decisions D1..D3 pending; acceptance A1..A8 present.
    for i in range(1, 4):
        d = nodes[f"T-001/D{i}"]
        assert d["kind"] == "decision"
        assert d["status"] == "pending"
        assert d["sources"] and all(s["exists"] for s in d["sources"])
    assert nodes["T-001/g:decisions"]["children"][:3] == [f"T-001/D{i}" for i in range(1, 4)]
    acc = nodes["T-001/g:acceptance"]["children"]
    assert acc == [f"T-001/A{i}" for i in range(1, 9)]
    assert all(nodes[a]["status"] == "pending" for a in acc)
    milestones = [nid for nid in nodes if nid.startswith("T-001/M")]
    assert sorted(milestones) == ["T-001/M1", "T-001/M2", "T-001/M3"]

    # Risks R-001..R-008 and knowledge K-001..K-006 from INDEX/RISKS.
    risks = nodes["project:qt-snapshot-recorder/g:risks"]["children"]
    assert risks == [f"R-{i:03d}" for i in range(1, 9)]
    know = nodes["goal:qt-snapshot-recorder/g:knowledge"]["children"]
    assert know == [f"K-{i:03d}" for i in range(1, 7)]

    assert view["meta"]["link_issues"] == []
    assert vm.validate_view_model(view) == []


def test_qt_t002_done_conflict_modules_and_evidence():
    view = build_project("qt-snapshot-recorder")
    nodes = view["nodes"]
    t2 = nodes["T-002"]

    assert t2["lifecycle"] == "done"
    assert t2["status"] == "released:v0.1.0"
    assert t2["provenance"] == "fact"
    assert t2["missing"] == []
    assert t2["position"]["label"] == "演示模块"
    assert "主交付" not in t2["position"]["label"]

    assert len(t2["conflicts"]) == 1
    conflict = t2["conflicts"][0]
    assert conflict["field"] == "lifecycle"
    assert conflict["doc_value"] == "ready"
    assert conflict["platform_value"] == "done"
    assert conflict["resolution"] == "platform"
    assert "PR:ismaelliang/qt-snapshot-recorder#1" in conflict["evidence"]
    assert "REL:ismaelliang/qt-snapshot-recorder@v0.1.0" in conflict["evidence"]

    # Acceptance A1..A6 (original numbers). GATE only mentions A1/A2/A3/A4/A6.
    acc = nodes["T-002/g:acceptance"]["children"]
    assert acc == [f"T-002/A{i}" for i in range(1, 7)]
    for i in (1, 2, 3, 4, 6):
        assert nodes[f"T-002/A{i}"]["status"] == "pass"
        assert nodes[f"T-002/A{i}"]["provenance"] == "fact"
    assert nodes["T-002/A5"]["status"] == "pending"
    assert nodes["T-002/A5"]["provenance"] == "doc"

    # Modules from merged code PR files (docs/config excluded).
    mods = nodes["T-002/g:modules"]["children"]
    assert "T-002/module/src-qt_snapshot_recorder-models.py" in mods
    assert "T-002/module/src-qt_snapshot_recorder-grid.py" in mods
    for mid in mods:
        assert nodes[mid]["kind"] == "module"
        assert nodes[mid]["status"] == "merged"
        assert nodes[mid]["sources"][0]["exists"] is True
    assert nodes["T-002/module/src-qt_snapshot_recorder-models.py"]["sources"][0]["type"] == "url"
    assert nodes["T-002/module/tests-test_grid.py"]["sources"][0]["type"] == "test"

    # PRs #1/#2 and release v0.1.0 (doc-only PR #5 is recorded but not lifecycle-driving).
    pr_ids = nodes["T-002/g:prs"]["children"]
    assert "PR:ismaelliang/qt-snapshot-recorder#1" in pr_ids
    assert "PR:ismaelliang/qt-snapshot-recorder#2" in pr_ids
    assert nodes["PR:ismaelliang/qt-snapshot-recorder#1"]["status"] == "merged"
    assert nodes["PR:ismaelliang/qt-snapshot-recorder#1"]["sources"][0]["meta"]["classification"] == "code"
    assert nodes["PR:ismaelliang/qt-snapshot-recorder#5"]["sources"][0]["meta"]["classification"] == "doc_only"
    rel_id = "REL:ismaelliang/qt-snapshot-recorder@v0.1.0"
    assert rel_id in pr_ids
    rel = nodes[rel_id]
    assert rel["status"] == "released:v0.1.0"
    assert rel["sources"][0]["url"] == "https://github.com/ismaelliang/qt-snapshot-recorder/releases/tag/v0.1.0"
    assert rel["sources"][0]["meta"]["commit_sha"] == "d1e0f1b"
    commit_id = "COMMIT:ismaelliang/qt-snapshot-recorder@d1e0f1b"
    assert commit_id in nodes
    assert nodes[commit_id]["kind"] == "commit"
    assert nodes[commit_id]["sources"][0]["sha"] == "d1e0f1b"

    # GATE/REVIEW verdicts and evidence files.
    assert nodes["GATE-T-002"]["status"] == "pass"
    assert nodes["REVIEW-T-002"]["status"] == "blocked"
    assert nodes["REVIEW-T-002-r2"]["status"] == "pass-with-issues"
    assert nodes["T-002/g:reviews"]["children"] == ["REVIEW-T-002", "REVIEW-T-002-r2"]
    ev_dir = nodes["T-002/evidence"]
    assert ev_dir["kind"] == "evidence"
    ev_children = ev_dir["children"]
    assert "T-002/evidence/03-pytest" in ev_children
    assert all(nodes[e]["sources"][0]["exists"] is True for e in ev_children)

    # PR #8 (docs migrate, doc_only) is unmapped and lives under the platform bucket.
    assert "PR:ismaelliang/qt-snapshot-recorder#8" in nodes
    assert nodes["PR:ismaelliang/qt-snapshot-recorder#8"]["parent_id"] == "project:qt-snapshot-recorder/g:platform"
    assert nodes["PR:ismaelliang/qt-snapshot-recorder#8"]["sources"][0]["meta"]["classification"] == "doc_only"
    assert nodes["project:qt-snapshot-recorder/g:platform"]["status"] == "merged:4 open:0 release:v0.1.0"

    assert vm.validate_view_model(view) == []


def test_meta_plan_work_items_conflicts_and_slices():
    view = build_project("agent-team-os")
    nodes = view["nodes"]

    bridge = nodes["PLAN-BRIDGE-001"]
    review = nodes["PLAN-REVIEW-001"]
    for tid, pr_no in (("PLAN-BRIDGE-001", 7), ("PLAN-REVIEW-001", 8)):
        task = nodes[tid]
        assert task["kind"] == "task"
        assert task["lifecycle"] == "ready"
        assert task["status"] == "approved_design"
        assert task["provenance"] == "fact"
        assert task["missing"] == []
        assert len(task["conflicts"]) == 1
        c = task["conflicts"][0]
        assert c["field"] == "approval"
        assert c["doc_value"] == "proposed/TBD"
        assert c["platform_value"] == f"PR #{pr_no} merged"
        assert c["resolution"] == "platform"
        assert c["evidence"] == [f"PR:ismaelliang/agent-team-os#{pr_no}"]
        assert task["position"]["label"].startswith("PLAN 批准 → ")

    # Slices pending with dependencies parsed from each PLAN table.
    b_slices = nodes["PLAN-BRIDGE-001/g:slices"]["children"]
    assert b_slices == [f"PLAN-BRIDGE-001/S{i}" for i in range(1, 5)]
    assert nodes["PLAN-BRIDGE-001/S1"]["depends_on"] == []
    assert nodes["PLAN-BRIDGE-001/S2"]["depends_on"] == ["PLAN-BRIDGE-001/S1"]
    assert nodes["PLAN-BRIDGE-001/S3"]["depends_on"] == []
    assert nodes["PLAN-BRIDGE-001/S4"]["depends_on"] == ["PLAN-BRIDGE-001/S2", "PLAN-BRIDGE-001/S3"]
    r_slices = nodes["PLAN-REVIEW-001/g:slices"]["children"]
    assert r_slices == [f"PLAN-REVIEW-001/S{i}" for i in range(1, 6)]
    assert nodes["PLAN-REVIEW-001/S1"]["depends_on"] == []
    assert nodes["PLAN-REVIEW-001/S2"]["depends_on"] == ["PLAN-REVIEW-001/S1"]
    assert nodes["PLAN-REVIEW-001/S3"]["depends_on"] == []
    assert nodes["PLAN-REVIEW-001/S4"]["depends_on"] == ["PLAN-REVIEW-001/S2"]
    assert nodes["PLAN-REVIEW-001/S5"]["depends_on"] == [
        f"PLAN-REVIEW-001/S{i}" for i in range(1, 5)
    ]
    for sid in b_slices + r_slices:
        assert nodes[sid]["lifecycle"] == "unknown"
        assert nodes[sid]["status"] == "pending"
        assert nodes[sid]["provenance"] == "doc"

    # Decisions D1..D3 approved via platform approval; ADR docs linked as decisions.
    for did in ("BRIDGE-001/D1", "BRIDGE-001/D2", "BRIDGE-001/D3",
                "REVIEW-001/D1", "REVIEW-001/D2", "REVIEW-001/D3"):
        assert nodes[did]["kind"] == "decision"
        assert nodes[did]["status"] == "approved"
    assert nodes["ADR-BRIDGE-001"]["status"] == "proposed"
    assert nodes["ADR-REVIEW-001"]["status"] == "proposed"
    assert nodes["ADR-BRIDGE-001"]["sources"][0]["exists"] is True

    # Merged PRs #7/#8 mapped; PR #9 unmapped under platform.
    assert "PR:ismaelliang/agent-team-os#7" in nodes["PLAN-BRIDGE-001/g:prs"]["children"]
    assert "PR:ismaelliang/agent-team-os#8" in nodes["PLAN-REVIEW-001/g:prs"]["children"]
    assert nodes["PR:ismaelliang/agent-team-os#9"]["parent_id"] == "project:agent-team-os/g:platform"
    assert nodes["PR:ismaelliang/agent-team-os#7"]["status"] == "merged"
    assert nodes["project:agent-team-os/g:platform"]["status"] == "merged:9 open:0 release:none"

    assert view["meta"]["platform_status"] == "ok"
    assert view["meta"]["head"] == "main@ddb4980"
    assert view["meta"]["link_issues"] == []
    assert vm.validate_view_model(view) == []


# ---------------------------------------------------------------------------
# missing data + link validation (A3/A7)
# ---------------------------------------------------------------------------


def test_missing_gate_file_marks_missing_not_fabricated(tmp_path):
    root = copy_qt_repo(tmp_path)
    (root / "docs/reports/GATE-T-002.md").unlink()

    view = build_qt_from_root(root)
    nodes = view["nodes"]
    t2 = nodes["T-002"]
    assert t2["lifecycle"] == "done"  # platform merge/release remains fact
    assert "gate" in t2["missing"]
    assert "GATE-T-002" not in nodes
    assert "T-002/g:gates" not in nodes
    assert nodes["T-002/A1"]["status"] == "pending"  # no gate -> no pass claimed
    assert nodes["T-002/A1"]["provenance"] == "doc"
    assert view["meta"]["link_issues"] == []
    assert vm.validate_view_model(view) == []


def test_missing_evidence_file_marks_missing(tmp_path):
    root = copy_qt_repo(tmp_path)
    for f in (root / "docs/evidence/T-002").iterdir():
        f.unlink()
    view = build_qt_from_root(root)
    assert "evidence" in view["nodes"]["T-002"]["missing"]
    assert "T-002/evidence" not in view["nodes"]
    assert vm.validate_view_model(view) == []


def test_nonexistent_link_path_sets_exists_false_and_link_issues(tmp_path):
    root = copy_qt_repo(tmp_path)
    card = root / "docs/tasks/T-002-workflow-demo.md"
    text = card.read_text(encoding="utf-8")
    missing_rel = "docs/evidence/T-002/99-missing.txt"
    text = text.replace(
        "- SPEC：`docs/SPEC.md`",
        f"- SPEC：`docs/SPEC.md`\n- Missing evidence：`{missing_rel}`",
    )
    card.write_text(text, encoding="utf-8")

    view = build_qt_from_root(root)
    issues = view["meta"]["link_issues"]
    assert any(i["path"] == missing_rel and i["reason"] == "missing_path" for i in issues)
    t2 = view["nodes"]["T-002"]
    src = [s for s in t2["sources"] if s["path"] == missing_rel]
    assert len(src) == 1
    assert src[0]["exists"] is False
    assert src[0]["url"] == (
        f"https://github.com/ismaelliang/qt-snapshot-recorder/blob/develop/{missing_rel}"
    )
    assert f"link:{missing_rel}" in t2["missing"]
    assert vm.validate_view_model(view) == []


def test_missing_index_anchor_sets_exists_false_and_link_issues(tmp_path):
    root = copy_qt_repo(tmp_path)
    index = root / "docs/INDEX.md"
    text = index.read_text(encoding="utf-8")
    assert '<a id="t-001-d1"></a>' in text
    index.write_text(text.replace('<a id="t-001-d1"></a>\n', ""), encoding="utf-8")

    view = build_qt_from_root(root)
    issues = view["meta"]["link_issues"]
    assert any(
        i["path"] == "docs/INDEX.md" and i["anchor"] == "t-001-d1" and i["reason"] == "missing_anchor"
        for i in issues
    )
    d1 = view["nodes"]["T-001/D1"]
    idx_src = [s for s in d1["sources"] if s["path"] == "docs/INDEX.md"]
    assert idx_src and idx_src[0]["exists"] is False
    assert "anchor" in d1["missing"]
    assert vm.validate_view_model(view) == []


# ---------------------------------------------------------------------------
# determinism, schema validation, golden snapshots (A5)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["qt-snapshot-recorder", "agent-team-os"])
def test_deterministic_serialization_and_golden_snapshot(name):
    view = build_project(name)
    text1 = vm.serialize_view_model(view)
    view2 = build_project(name)
    text2 = vm.serialize_view_model(view2)
    assert text1 == text2
    assert vm.validate_view_model(view) == []

    meta = view["meta"]
    assert meta["as_of"] == FIXED_TS
    assert meta["generated_at"] == FIXED_TS
    assert meta["facts_replay"] is True
    assert meta["polish"] == {"enabled": False, "status": "disabled"}
    for node in view["nodes"].values():
        assert node["as_of"] == meta["as_of"]
        assert node["head"] == meta["head"]
        assert 0 < len(node["title"]) <= vm.TITLE_MAX
        assert "\n" not in node["title"]
    assert json.loads(text1)["schema_version"] == "view.v1"

    golden = EXPECTED / PROJECT_SPECS[name]["golden"]
    assert golden.exists(), f"missing golden snapshot: {golden}"
    assert text1 == golden.read_text(encoding="utf-8")


def test_schema_validation_reports_corruption():
    view = build_project("qt-snapshot-recorder")
    bad = copy.deepcopy(view)
    bad["schema_version"] = "nope"
    assert any("schema_version" in e for e in vm.validate_view_model(bad))

    bad2 = copy.deepcopy(view)
    bad2["nodes"]["T-001"]["children"] = []
    errors = vm.validate_view_model(bad2)
    assert errors  # broken parent/children consistency
    assert any("T-001" in e or "child" in e for e in errors)

    bad3 = copy.deepcopy(view)
    del bad3["nodes"]["T-001"]["sources"]
    assert any("missing fields" in e for e in vm.validate_view_model(bad3))

    # meta/schema checks: team_head type, generated_at, missing, source exists/URL shape.
    bad4 = copy.deepcopy(view)
    bad4["meta"]["team_head"] = 123
    assert any("team_head" in e for e in vm.validate_view_model(bad4))

    bad5 = copy.deepcopy(view)
    bad5["meta"]["missing"] = "team_head"
    assert any("meta.missing" in e for e in vm.validate_view_model(bad5))

    bad6 = copy.deepcopy(view)
    del bad6["nodes"]["T-001"]["sources"][0]["exists"]
    assert any("missing fields" in e for e in vm.validate_view_model(bad6))

    bad7 = copy.deepcopy(view)
    bad7["nodes"]["T-001"]["sources"][0]["exists"] = "yes"
    assert any("exists must be bool" in e for e in vm.validate_view_model(bad7))

    bad8 = copy.deepcopy(view)
    bad8["nodes"]["T-001"]["sources"][0]["url"] = "https://example.com/not-github"
    assert any("GitHub URL" in e or "repo mismatch" in e for e in vm.validate_view_model(bad8))

    bad9 = copy.deepcopy(view)
    del bad9["meta"]["generated_at"]
    assert any("generated_at" in e for e in vm.validate_view_model(bad9))


# ---------------------------------------------------------------------------
# projects.yaml + collector compatibility (A4 config / S1 §4.4)
# ---------------------------------------------------------------------------


def test_projects_yaml_config_compatibility():
    cfg = yaml.safe_load((ROOT / "projects.yaml").read_text(encoding="utf-8"))
    qt = cfg["projects"]["qt-snapshot-recorder"]
    assert qt["repo"] == "ismaelliang/qt-snapshot-recorder"
    assert qt["default_branch"] == "develop"
    assert qt["goal_files"] == ["docs/SPEC.md", "docs/process/T-002/G0-requirements.md"]
    assert qt["kind"] == "product"
    assert qt["view"]["max_fanout"] == 10
    meta = cfg["projects"]["agent-team-os"]
    assert meta["repo"] == "ismaelliang/agent-team-os"
    assert meta["kind"] == "meta"
    assert "docs/plans/PLAN-*.md" in meta["view"]["plan_globs"]

    # Fixture config points at offline fixture dirs.
    fcfg = load_projects_fixture()
    assert fcfg["projects"]["qt-snapshot-recorder"]["local_dir"] == "tests/fixtures/view/qt_repo"
    assert fcfg["projects"]["agent-team-os"]["local_dir"] == "tests/fixtures/view/team_repo"

    # lookup_id config loading + product_docs still work with extended projects.yaml.
    loaded = lookup_id.load_config()
    assert "qt-snapshot-recorder" in loaded["projects"]
    assert "agent-team-os" in loaded["projects"]
    docs = lookup_id.product_docs(fcfg["projects"]["qt-snapshot-recorder"])
    rels = {rel for _, rel, _, _ in docs}
    assert "docs/INDEX.md" in rels
    assert "docs/tasks/T-001-au-recorder.md" in rels


def test_collect_team_github_reuses_primary_for_meta_without_network():
    class NoNetworkSession:
        def get(self, *args, **kwargs):  # pragma: no cover - asserted not called
            raise AssertionError("network must not be called")

    tz = timezone(timedelta(hours=8))
    start = datetime(2026, 12, 14, tzinfo=tz)
    end = start + timedelta(days=2)
    primary = {"merged_prs": [{"number": 7}], "open_prs": []}
    out = crf.collect_team_github(
        NoNetworkSession(),
        "ismaelliang/agent-team-os",
        "ismaelliang/agent-team-os",
        start,
        end,
        primary=primary,
    )
    assert out == {"merged_prs": [{"number": 7}], "open_prs": []}
    assert crf.collect_team_github(NoNetworkSession(), "o/r", None, start, end, primary=primary) == {}


def test_collect_team_github_fetches_team_for_product(monkeypatch):
    calls = []

    def fake_repo_prs(session, repo, start, end):
        calls.append(repo)
        return {"merged_prs": [{"number": 8}], "open_prs": []}

    monkeypatch.setattr(crf, "collect_repo_prs", fake_repo_prs)
    tz = timezone(timedelta(hours=8))
    start = datetime(2026, 12, 14, tzinfo=tz)
    end = start + timedelta(days=2)
    out = crf.collect_team_github(
        object(),
        "ismaelliang/qt-snapshot-recorder",
        "ismaelliang/agent-team-os",
        start,
        end,
        primary={"merged_prs": [], "open_prs": []},
    )
    assert calls == ["ismaelliang/agent-team-os"]
    assert out == {"merged_prs": [{"number": 8}], "open_prs": []}


def test_collector_pr_and_release_extensions(monkeypatch):
    def fake_gh_get(session, path, params=None):
        assert "/pulls/7/files" in path
        assert params == {"per_page": 100}
        return [{"filename": "src/a.py"}, {"filename": "tests/test_a.py"}]

    monkeypatch.setattr(crf, "gh_get", fake_gh_get)
    files, truncated = crf.pr_files_for(object(), "o/r", 7, changed_files=2)
    assert files == ["src/a.py", "tests/test_a.py"]
    assert truncated is False
    files2, truncated2 = crf.pr_files_for(object(), "o/r", 7, changed_files=9)
    assert files2 == files
    assert truncated2 is True

    monkeypatch.setattr(crf, "pr_files_for", lambda *a, **k: (["src/a.py"], False))
    monkeypatch.setattr(crf, "reviews_for", lambda *a, **k: [])
    monkeypatch.setattr(crf, "checks_for", lambda *a, **k: [])
    raw = {
        "number": 7,
        "title": "T-002 demo",
        "body": "x" * 2500,
        "html_url": "https://github.com/o/r/pull/7",
        "state": "closed",
        "merged": True,
        "merged_at": "2026-12-15T10:00:00+08:00",
        "merged_by": {"login": "human"},
        "merge_commit_sha": "4a255ef",
        "base": {"ref": "main"},
        "head": {"ref": "feat/x", "sha": "abc1234"},
        "changed_files": 1,
    }
    summary = crf.pr_summary(None, "o/r", raw)
    assert summary["files"] == ["src/a.py"]
    assert summary["files_truncated"] is False
    assert len(summary["body_excerpt"]) == crf.PR_BODY_EXCERPT_CHARS
    assert summary["base"] == "main"
    assert summary["head"] == "feat/x"
    assert summary["merged_by"] == "human"

    monkeypatch.setattr(crf, "gh_get", lambda *a, **k: {"sha": "d1e0f1bbc6ac930c4f75d84c90e822a11f90a635"})
    sha, source, err = crf.resolve_release_commit(object(), "o/r", "v0.1.0")
    assert sha == "d1e0f1bbc6ac930c4f75d84c90e822a11f90a635"
    assert source == "github" and err is None

    def failing_get(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(crf, "gh_get", failing_get)
    sha2, source2, err2 = crf.resolve_release_commit(object(), "o/r", "v9.9.9")
    assert sha2 is None and source2 is None
    assert "boom" in err2


def test_fixture_facts_have_collector_fields_and_no_secrets():
    for facts_name in ("qt_status", "team_status"):
        raw = (FIX / f"{facts_name}.facts.json").read_text(encoding="utf-8")
        facts = json.loads(raw)
        assert facts["generated_at"] == FIXED_TS
        gh = facts["github"]
        assert isinstance(gh["merged_prs"], list)
        assert gh["open_prs"] == []
        for pr in gh["merged_prs"]:
            for key in ("number", "title", "files", "files_truncated", "body_excerpt",
                        "reviews", "checks", "merge_commit_sha", "merged_by"):
                assert key in pr
            assert isinstance(pr["files"], list)
        for rel in gh.get("releases") or []:
            for key in ("tag_name", "commit_sha", "target_commitish", "commit_sha_source"):
                assert key in rel
        for needle in ("ghp_", "github_pat_", "sk-", "LARK_APP_SECRET"):
            assert needle not in raw

    qt = load_facts("qt_status")
    assert [pr["number"] for pr in qt["github"]["merged_prs"]] == [1, 2, 5, 8]
    rel = qt["github"]["releases"][0]
    assert rel["tag_name"] == "v0.1.0"
    assert rel["commit_sha"] == "d1e0f1bbc6ac930c4f75d84c90e822a11f90a635"

    team = load_facts("team_status")
    numbers = [pr["number"] for pr in team["github"]["merged_prs"]]
    assert numbers == list(range(1, 10))
    assert team["tasks"] == []
    assert team["github"]["releases"] == []


# ---------------------------------------------------------------------------
# REVIEW-VIEW-001-S1 regression tests: M1/M2/M3, S1-S7, Q1-Q3
# ---------------------------------------------------------------------------


def test_fixtures_preserve_real_document_structures():
    """S7: fixtures keep real doc shapes (PLAN summary, GATE A5 note, PLAN-VIEW S4a/S4b)."""
    summary = FIX / "qt_repo/docs/plans/PLAN-001-summary.md"
    assert summary.is_file()
    assert "**完整计划**" in summary.read_text(encoding="utf-8")

    gate = (FIX / "qt_repo/docs/reports/GATE-T-002.md").read_text(encoding="utf-8")
    assert "通过 A1/A2/A3/A4/A6" in gate
    assert "A5 的“不 push”" in gate
    assert "| A1 | pass |" in gate

    plan_view = (FIX / "team_repo/docs/plans/PLAN-VIEW-001.md").read_text(encoding="utf-8")
    assert "Status: proposed" in plan_view
    assert "Approved-in: TBD" in plan_view
    assert "| S4a " in plan_view and "| S4b " in plan_view
    assert "VIEW-001/D1" in plan_view and "VIEW-001/D3" in plan_view


def test_qt_plan_summary_does_not_shadow_main_plan():
    """M1: PLAN-001-summary.md must not take over the T-001 main PLAN binding."""
    assert vm.is_summary_plan("docs/plans/PLAN-001-summary.md") is True
    assert vm.is_summary_plan("docs/plans/PLAN-001.md") is False
    assert vm.is_summary_plan("docs/plans/PLAN-VIEW-001.md") is False

    view = build_project("qt-snapshot-recorder")
    nodes = view["nodes"]
    t1 = nodes["T-001"]
    plan_sources = [s for s in t1["sources"] if s["path"].startswith("docs/plans/")]
    assert [s["path"] for s in plan_sources] == ["docs/plans/PLAN-001.md"]
    assert "PLAN-001-summary" not in vm.serialize_view_model(view)
    assert t1["position"]["label"] == "主交付 → PLAN-001"

    slices = nodes["T-001/g:slices"]["children"]
    assert slices == [f"T-001/S{i}" for i in range(1, 6)]
    assert nodes["T-001/S1"]["depends_on"] == []
    assert nodes["T-001/S2"]["depends_on"] == ["T-001/S1"]
    assert nodes["T-001/S3"]["depends_on"] == ["T-001/S1", "T-001/S2"]
    assert nodes["T-001/S4"]["depends_on"] == ["T-001/S1", "T-001/S2", "T-001/S3"]
    assert nodes["T-001/S5"]["depends_on"] == ["T-001/S1", "T-001/S2", "T-001/S3", "T-001/S4"]
    assert nodes["T-001/g:decisions"]["children"] == ["T-001/D1", "T-001/D2", "T-001/D3"]
    assert sorted(n for n in nodes if n.startswith("T-001/M")) == [
        "T-001/M1",
        "T-001/M2",
        "T-001/M3",
    ]
    assert vm.validate_view_model(view) == []


def test_gate_acceptance_parses_explicit_results_not_mentions(tmp_path):
    """M2: only explicit per-item results count; A5 limitation note stays pending."""
    gate_text = (FIX / "qt_repo/docs/reports/GATE-T-002.md").read_text(encoding="utf-8")
    assert vm.parse_gate_item_results(gate_text) == {
        1: "pass",
        2: "pass",
        3: "pass",
        4: "pass",
        6: "pass",
    }
    assert 5 not in vm.parse_gate_item_results(gate_text)
    assert vm.parse_gate_item_results("- **结论：`pass`**\n- A5 的“不 push”：未检查。\n") == {}

    view = build_project("qt-snapshot-recorder")
    nodes = view["nodes"]
    for i in (1, 2, 3, 4, 6):
        assert nodes[f"T-002/A{i}"]["status"] == "pass"
        assert nodes[f"T-002/A{i}"]["provenance"] == "fact"
    assert nodes["T-002/A5"]["status"] == "pending"
    assert nodes["T-002/A5"]["provenance"] == "doc"
    assert [s["type"] for s in nodes["T-002/A5"]["sources"]] == ["doc"]

    # GATE fail scenario: explicit pass/fail rows respected, prose mentions ignored.
    root = copy_qt_repo(tmp_path)
    (root / "docs/reports/GATE-T-002.md").write_text(
        "# GATE-T-002\n\n"
        "- **结论：`fail`**\n\n"
        "## 1. 结论摘要\n\n"
        "T-002 检查未全部通过：\n\n"
        "| 验收 | 结果 | 证据 |\n"
        "|---|---|---|\n"
        "| A1 | pass | `docs/evidence/T-002/03-pytest.txt` |\n"
        "| A2 | fail | `docs/evidence/T-002/02-pip-install.txt` |\n\n"
        "## 5. 范围与已知限制\n\n"
        "- A3 的说明：未执行；A5 的“不 push”：未检查。\n",
        encoding="utf-8",
    )
    fail_view = build_qt_from_root(root)
    fnodes = fail_view["nodes"]
    assert fnodes["GATE-T-002"]["status"] == "fail"
    assert fnodes["T-002/A1"]["status"] == "pass"
    assert fnodes["T-002/A1"]["provenance"] == "fact"
    assert fnodes["T-002/A2"]["status"] == "fail"
    assert fnodes["T-002/A2"]["provenance"] == "fact"
    for i in (3, 4, 5, 6):
        assert fnodes[f"T-002/A{i}"]["status"] == "pending"
        assert fnodes[f"T-002/A{i}"]["provenance"] == "doc"
    assert vm.validate_view_model(fail_view) == []


def test_multi_task_pr_is_ambiguous_not_crashing():
    """M3: PR matching multiple tasks is unmapped (platform bucket + missing marker)."""
    facts = load_facts("qt_status")
    facts["github"]["merged_prs"].append(
        make_pr(
            99,
            repo="ismaelliang/qt-snapshot-recorder",
            title="T-001 and T-002 shared change",
            files=["src/qt_snapshot_recorder/models.py"],
            merged=True,
            merge_commit_sha="deadbee1234567",
        )
    )
    view = build_project("qt-snapshot-recorder", facts=facts)
    nodes = view["nodes"]
    pr_id = "PR:ismaelliang/qt-snapshot-recorder#99"
    assert pr_id in nodes
    node = nodes[pr_id]
    assert node["parent_id"] == "project:qt-snapshot-recorder/g:platform"
    assert "ambiguous_task_mapping" in node["missing"]
    assert node["sources"][0]["meta"]["ambiguous_tasks"] == ["T-001", "T-002"]
    assert "T-001/g:prs" not in nodes
    assert pr_id not in nodes["T-002/g:prs"]["children"]
    assert nodes["T-001"]["lifecycle"] == "planning"
    assert nodes["T-002"]["lifecycle"] == "done"
    assert vm.validate_view_model(view) == []


def test_meta_multi_plan_pr_ambiguous_and_same_plan_plan_adr_maps():
    """M3: multi-plan PR unmapped; PLAN+ADR of the same plan still map to that plan."""
    view = build_project("agent-team-os")
    nodes = view["nodes"]
    # PR #7 changes PLAN-BRIDGE-001.md + ADR-BRIDGE-001 => single plan approval.
    p7 = nodes["PR:ismaelliang/agent-team-os#7"]
    assert p7["parent_id"] == "PLAN-BRIDGE-001/g:prs"
    assert "ambiguous_task_mapping" not in p7["missing"]
    assert "PR:ismaelliang/agent-team-os#7" in nodes["PLAN-BRIDGE-001/g:prs"]["children"]
    assert "PR:ismaelliang/agent-team-os#7" not in nodes.get("PLAN-REVIEW-001/g:prs", {}).get(
        "children", []
    )

    facts = load_facts("team_status")
    facts["github"]["merged_prs"].append(
        make_pr(
            50,
            repo="ismaelliang/agent-team-os",
            title="docs: update two plans",
            files=["docs/plans/PLAN-BRIDGE-001.md", "docs/plans/PLAN-REVIEW-001.md"],
            merged=True,
            merge_commit_sha="feedface123456",
        )
    )
    amb = build_project("agent-team-os", facts=facts)
    anodes = amb["nodes"]
    pr_id = "PR:ismaelliang/agent-team-os#50"
    node = anodes[pr_id]
    assert node["parent_id"] == "project:agent-team-os/g:platform"
    assert "ambiguous_task_mapping" in node["missing"]
    assert sorted(node["sources"][0]["meta"]["ambiguous_tasks"]) == [
        "PLAN-BRIDGE-001",
        "PLAN-REVIEW-001",
    ]
    for tid in ("PLAN-BRIDGE-001", "PLAN-REVIEW-001"):
        assert pr_id not in anodes[f"{tid}/g:prs"]["children"]
        assert anodes[tid]["lifecycle"] == "ready"
        assert len(anodes[tid]["conflicts"]) == 1  # only original PR #7/#8 approval
        assert anodes[tid]["conflicts"][0]["platform_value"] in ("PR #7 merged", "PR #8 merged")
    assert vm.validate_view_model(amb) == []


def test_duplicate_release_commit_and_ambiguous_release_dedup():
    """M3: same commit in two releases creates COMMIT once; multi-task release is ambiguous."""
    facts = load_facts("qt_status")
    sha = "d1e0f1bbc6ac930c4f75d84c90e822a11f90a635"
    facts["github"]["releases"].append(
        make_release(
            "v0.1.0-rc1",
            repo="ismaelliang/qt-snapshot-recorder",
            name="v0.1.0-rc1 T-002 preview",
            commit_sha=sha,
            published_at="2026-12-14T11:00:00+08:00",
        )
    )
    view = build_project("qt-snapshot-recorder", facts=facts)
    nodes = view["nodes"]
    rc_id = "REL:ismaelliang/qt-snapshot-recorder@v0.1.0-rc1"
    ga_id = "REL:ismaelliang/qt-snapshot-recorder@v0.1.0"
    assert rc_id in nodes["T-002/g:prs"]["children"]
    assert ga_id in nodes["T-002/g:prs"]["children"]
    commit_nodes = [n for n in nodes if n.startswith("COMMIT:ismaelliang/qt-snapshot-recorder@d1e0f1b")]
    assert commit_nodes == ["COMMIT:ismaelliang/qt-snapshot-recorder@d1e0f1b"]
    cparent = nodes[commit_nodes[0]]["parent_id"]
    assert cparent in (rc_id, ga_id)
    assert nodes["T-002"]["status"] == "released:v0.1.0"
    assert vm.validate_view_model(view) == []

    team_facts = load_facts("team_status")
    team_facts["github"]["releases"].append(
        make_release(
            "v9.0.0",
            repo="ismaelliang/agent-team-os",
            name="PLAN-BRIDGE-001 PLAN-REVIEW-001 combined",
            commit_sha=None,
        )
    )
    amb = build_project("agent-team-os", facts=team_facts)
    anodes = amb["nodes"]
    rel_id = "REL:ismaelliang/agent-team-os@v9.0.0"
    rel = anodes[rel_id]
    assert rel["parent_id"] == "project:agent-team-os/g:platform"
    assert "ambiguous_task_mapping" in rel["missing"]
    assert sorted(rel["sources"][0]["meta"]["ambiguous_tasks"]) == [
        "PLAN-BRIDGE-001",
        "PLAN-REVIEW-001",
    ]
    assert rel_id not in anodes["PLAN-BRIDGE-001/g:prs"]["children"]
    assert rel_id not in anodes["PLAN-REVIEW-001/g:prs"]["children"]
    assert vm.validate_view_model(amb) == []


def test_parse_slice_deps_missing_and_no_dependency_rules():
    """S1: explicit no-dep wording is clean; unparseable/uncertain cells get missing."""
    no_dep = [
        None,
        "",
        "无",
        "无（G1 批准后）",
        "N/A",
        "n/a",
        "-",
        "—",
        "并行",
        "可与 S1/S2 并行",
        "本计划批准；D1–D3 决定",
        "SPEC/ADR 批准；K-001/K-002",
    ]
    for raw in no_dep:
        assert vm.parse_slice_deps(raw, "T-001") == ([], []), raw

    missing_cases = ["视情况", "全角 Ｓ１", "S1O", "待定", "S1 待定", "?"]
    for raw in missing_cases:
        deps, missing = vm.parse_slice_deps(raw, "T-001")
        assert deps == [], raw
        assert missing == ["depends_on"], raw

    assert vm.parse_slice_deps("S1–S3", "T-001") == (
        ["T-001/S1", "T-001/S2", "T-001/S3"],
        [],
    )
    assert vm.parse_slice_deps("S2、S3（内容依赖；可先草稿）", "T-001") == (
        ["T-001/S2", "T-001/S3"],
        [],
    )
    assert vm.parse_slice_deps(
        "S1, S2；飞书子切片依赖 `PLAN-BRIDGE-001` S1+S2", "PLAN-VIEW-001"
    ) == (["PLAN-VIEW-001/S1", "PLAN-VIEW-001/S2"], [])
    assert vm.parse_slice_deps("S4a", "PLAN-VIEW-001") == (["PLAN-VIEW-001/S4a"], [])

    # parse_plan_slices keeps dep_raw and flags malformed dependency cells.
    table = (
        "| Slice | 内容 | Owner | 依赖 |\n"
        "|---|---|---|---|\n"
        "| S1 core | core | dev | 看情况 |\n"
        "| S4a test | test | dev | S1 |\n"
    )
    parsed = vm.parse_plan_slices(table, "T-009")
    by_key = {s["key"]: s for s in parsed}
    assert set(by_key) == {"1", "4a"}
    assert by_key["1"]["dep_raw"] == "看情况"
    assert by_key["1"]["depends_missing"] == ["depends_on"]
    assert by_key["1"]["depends_on"] == []
    assert by_key["4a"]["depends_on"] == ["T-009/S1"]


def test_plan_view_slices_a_b_suffix_and_planning_state():
    """S2/Q3: PLAN-VIEW-001 S4a/S4b parsed; proposed/TBD stays planning with blockers."""
    view = build_project("agent-team-os")
    nodes = view["nodes"]
    task = nodes["PLAN-VIEW-001"]
    assert task["kind"] == "task"
    assert task["lifecycle"] == "planning"
    assert task["status"] == "doc:planning"
    assert task["provenance"] == "doc"
    assert task["conflicts"] == []
    assert task["missing"] == []
    assert [b["id"] for b in task["blockers"]] == [
        "VIEW-001/D1",
        "VIEW-001/D2",
        "VIEW-001/D3",
    ]
    assert "PLAN-VIEW-001/g:prs" not in nodes
    slices = nodes["PLAN-VIEW-001/g:slices"]["children"]
    assert slices == [
        "PLAN-VIEW-001/S1",
        "PLAN-VIEW-001/S2",
        "PLAN-VIEW-001/S3",
        "PLAN-VIEW-001/S4a",
        "PLAN-VIEW-001/S4b",
    ]
    expected_deps = {
        "PLAN-VIEW-001/S1": [],
        "PLAN-VIEW-001/S2": ["PLAN-VIEW-001/S1"],
        "PLAN-VIEW-001/S3": ["PLAN-VIEW-001/S1", "PLAN-VIEW-001/S2"],
        "PLAN-VIEW-001/S4a": [
            "PLAN-VIEW-001/S1",
            "PLAN-VIEW-001/S2",
            "PLAN-VIEW-001/S3",
        ],
        "PLAN-VIEW-001/S4b": [
            "PLAN-VIEW-001/S1",
            "PLAN-VIEW-001/S2",
            "PLAN-VIEW-001/S3",
        ],
    }
    for sid, deps in expected_deps.items():
        sl = nodes[sid]
        assert sl["kind"] == "slice"
        assert sl["lifecycle"] == "unknown"
        assert sl["status"] == "pending"
        assert sl["provenance"] == "doc"
        assert sl["depends_on"] == deps
        assert sl["missing"] == []
    for did in ("VIEW-001/D1", "VIEW-001/D2", "VIEW-001/D3"):
        assert nodes[did]["status"] == "pending"
    assert vm.slice_key_sort("4a") < vm.slice_key_sort("4b")
    assert vm.validate_view_model(view) == []


def test_directory_sources_use_tree_urls_and_type_checks(tmp_path):
    """S3: directories use /tree/ URLs; local checks use is_dir/is_file."""
    view = build_project("qt-snapshot-recorder")
    nodes = view["nodes"]
    ev_src = nodes["T-002/evidence"]["sources"][0]
    assert ev_src["path"] == "docs/evidence/T-002"
    assert ev_src["url"] == (
        "https://github.com/ismaelliang/qt-snapshot-recorder/tree/develop/docs/evidence/T-002"
    )
    assert ev_src["exists"] is True
    assert ev_src["type"] == "evidence"
    t1_sources = {s["path"]: s for s in nodes["T-001"]["sources"]}
    assert t1_sources["docs/adr"]["url"] == (
        "https://github.com/ismaelliang/qt-snapshot-recorder/tree/develop/docs/adr"
    )
    assert t1_sources["docs/adr"]["exists"] is True
    assert "/blob/develop/docs/adr" not in t1_sources["docs/adr"]["url"]

    root = tmp_path / "repo"
    (root / "docs/dir").mkdir(parents=True)
    (root / "docs/dir/file.md").write_text("# f\n", encoding="utf-8")
    (root / "docs/file.md").write_text("# f\n", encoding="utf-8")
    checker = vm.LinkChecker(
        check_links=True,
        project_root=root,
        team_root=None,
        repo="o/r",
        default_branch="develop",
        team_repo=None,
        team_branch="main",
    )
    fsrc, fprob = checker.doc("docs/file.md")
    assert fsrc["exists"] is True
    assert fsrc["url"].endswith("/blob/develop/docs/file.md")
    assert fprob == []
    dsrc, dprob = checker.doc("docs/dir", is_dir=True)
    assert dsrc["exists"] is True
    assert dsrc["url"].endswith("/tree/develop/docs/dir")
    assert dprob == []
    slash_src, _ = checker.doc("docs/dir/")
    assert slash_src["path"] == "docs/dir"
    assert slash_src["url"].endswith("/tree/develop/docs/dir")
    assert slash_src["exists"] is True
    auto_src, _ = checker.doc("docs/dir")
    assert auto_src["url"].endswith("/tree/develop/docs/dir")
    assert auto_src["exists"] is True
    wrong_dir, wrong_dir_probs = checker.doc("docs/file.md", is_dir=True)
    assert wrong_dir["exists"] is False
    assert "link:docs/file.md" in wrong_dir_probs
    wrong_file, wrong_file_probs = checker.doc("docs/dir/", is_dir=False)
    assert wrong_file["exists"] is False
    assert "link:docs/dir" in wrong_file_probs


def test_unknown_pr_files_marks_missing_without_none_conflict(tmp_path):
    """S4: mapped PR with unknown/missing files flags pr_files; no platform_value=none."""
    facts = load_facts("qt_status")
    for pr in facts["github"]["merged_prs"]:
        if pr["number"] == 1:
            del pr["files"]
    view = build_project("qt-snapshot-recorder", facts=facts)
    nodes = view["nodes"]
    p1 = nodes["PR:ismaelliang/qt-snapshot-recorder#1"]
    assert "files" in p1["missing"]
    assert p1["sources"][0]["meta"]["classification"] == "unknown"
    t2 = nodes["T-002"]
    assert "pr_files" in t2["missing"]
    assert t2["lifecycle"] == "done"
    assert all(c["platform_value"] != "none" for c in t2["conflicts"])
    assert vm.validate_view_model(view) == []

    # doc Status=done + merged PR with unknown files: no misleading platform_value "none".
    root = copy_qt_repo(tmp_path)
    set_card_status(root, "docs/tasks/T-001-au-recorder.md", "done")
    facts2 = load_facts("qt_status")
    facts2["github"]["merged_prs"].append(
        make_pr(
            77,
            repo="ismaelliang/qt-snapshot-recorder",
            title="T-001 implementation",
            files=None,
            merged=True,
            merge_commit_sha="abcdef0123456",
        )
    )
    view2 = build_qt_from_root(root, facts=facts2)
    t1 = view2["nodes"]["T-001"]
    assert t1["lifecycle"] == "unknown"
    assert "pr_files" in t1["missing"]
    assert "platform_evidence" in t1["missing"]
    assert [c["platform_value"] for c in t1["conflicts"]] == ["merged:files_unknown"]
    assert t1["conflicts"][0]["evidence"] == ["PR:ismaelliang/qt-snapshot-recorder#77"]
    assert vm.validate_view_model(view2) == []

    # meta PR #7 without files: unmapped platform node missing files; task not approved.
    team_facts = load_facts("team_status")
    for pr in team_facts["github"]["merged_prs"]:
        if pr["number"] == 7:
            del pr["files"]
    meta_view = build_project("agent-team-os", facts=team_facts)
    mnodes = meta_view["nodes"]
    p7 = mnodes["PR:ismaelliang/agent-team-os#7"]
    assert "files" in p7["missing"]
    assert p7["parent_id"] == "project:agent-team-os/g:platform"
    assert mnodes["PLAN-BRIDGE-001"]["lifecycle"] == "planning"
    assert mnodes["PLAN-BRIDGE-001"]["conflicts"] == []
    assert vm.validate_view_model(meta_view) == []


def test_platform_unavailable_fails_closed():
    """Q1: missing/None github facts raise PlatformUnavailableError (no doc-only view)."""
    facts = load_facts("qt_status")
    del facts["github"]
    with pytest.raises(vm.PlatformUnavailableError):
        build_project("qt-snapshot-recorder", facts=facts)

    facts2 = load_facts("qt_status")
    facts2["github"] = None
    with pytest.raises(vm.PlatformUnavailableError):
        build_project("qt-snapshot-recorder", facts=facts2)

    facts3 = load_facts("team_status")
    del facts3["github"]
    with pytest.raises(vm.PlatformUnavailableError):
        build_project("agent-team-os", facts=facts3)


def test_team_head_optional_missing_marker_and_generated_at_override():
    """S5/N2: team_head optional+missing marker; generated_at override is explicit."""
    qt_facts = load_facts("qt_status")
    qt_facts.pop("team_head", None)
    qt_view = build_project("qt-snapshot-recorder", facts=qt_facts)
    assert qt_view["meta"]["team_head"] is None
    assert "team_head" in qt_view["meta"]["missing"]
    assert vm.validate_view_model(qt_view) == []

    team_facts = load_facts("team_status")
    team_facts.pop("team_head", None)
    team_view = build_project("agent-team-os", facts=team_facts)
    # Meta project's local repo is the team repo; head fallback is explicit.
    assert team_view["meta"]["team_head"] == "main@ddb4980"
    assert team_view["meta"]["missing"] == []
    assert vm.validate_view_model(team_view) == []

    gen = "2026-12-15T17:00:05+08:00"
    view = vm.build_view_model(
        project_config("qt-snapshot-recorder"),
        load_facts("qt_status"),
        product_root=FIX / "qt_repo",
        facts_path="tests/fixtures/view/qt_status.facts.json",
        facts_replay=True,
        generated_at=gen,
    )
    assert view["meta"]["generated_at"] == gen
    assert view["meta"]["as_of"] == FIXED_TS
    assert all(n["as_of"] == FIXED_TS for n in view["nodes"].values())
    assert vm.validate_view_model(view) == []


def test_product_doc_lifecycle_states_and_missing_platform_evidence(tmp_path):
    """S6: doc doing/review/gate missing platform_evidence; done conflict; blocked; unknown."""
    for status in ("doing", "review", "gate"):
        root = copy_qt_repo(tmp_path / status)
        set_card_status(root, "docs/tasks/T-001-au-recorder.md", status)
        view = build_qt_from_root(root)
        t1 = view["nodes"]["T-001"]
        assert t1["lifecycle"] == status
        assert t1["status"] == f"doc:{status}"
        assert t1["provenance"] == "doc"
        assert "platform_evidence" in t1["missing"]
        assert t1["conflicts"] == []
        assert vm.validate_view_model(view) == []

    root_done = copy_qt_repo(tmp_path / "done")
    set_card_status(root_done, "docs/tasks/T-001-au-recorder.md", "done")
    done_view = build_qt_from_root(root_done)
    t1_done = done_view["nodes"]["T-001"]
    assert t1_done["lifecycle"] == "unknown"
    assert t1_done["status"] == "unknown"
    assert t1_done["provenance"] == "derived"
    assert "platform_evidence" in t1_done["missing"]
    assert t1_done["conflicts"] == [
        {
            "field": "lifecycle",
            "doc_value": "done",
            "platform_value": "none",
            "resolution": "platform",
            "evidence": [],
        }
    ]
    assert vm.validate_view_model(done_view) == []

    root_blocked = copy_qt_repo(tmp_path / "blocked")
    set_card_status(root_blocked, "docs/tasks/T-001-au-recorder.md", "blocked")
    blocked_view = build_qt_from_root(root_blocked)
    t1_blocked = blocked_view["nodes"]["T-001"]
    assert t1_blocked["lifecycle"] == "blocked"
    assert t1_blocked["status"] == "doc:blocked"
    assert t1_blocked["provenance"] == "doc"
    assert vm.validate_view_model(blocked_view) == []

    root_unknown = copy_qt_repo(tmp_path / "unknown")
    set_card_status(root_unknown, "docs/tasks/T-001-au-recorder.md", None)
    unknown_view = build_qt_from_root(root_unknown)
    t1_unknown = unknown_view["nodes"]["T-001"]
    assert t1_unknown["lifecycle"] == "unknown"
    assert t1_unknown["status"] == "unknown"
    assert t1_unknown["provenance"] == "derived"
    assert "doc_status" in t1_unknown["missing"]
    assert vm.validate_view_model(unknown_view) == []


def test_product_open_pr_rules_and_review_gate_branches(tmp_path):
    """S6: rule 2 merged code PR no release; rules 3a/3b/3c; slice PR checks mapping."""
    repo = "ismaelliang/qt-snapshot-recorder"
    existing = "src/qt_snapshot_recorder/models.py"

    # rule 2: merged code PR without release.
    facts = load_facts("qt_status")
    facts["github"]["merged_prs"].append(
        make_pr(
            101,
            repo=repo,
            title="T-001 core implementation",
            files=[existing],
            merged=True,
            merge_commit_sha="1111111abcdef",
        )
    )
    merged_view = build_project("qt-snapshot-recorder", facts=facts)
    t1 = merged_view["nodes"]["T-001"]
    assert t1["lifecycle"] == "done"
    assert t1["status"] == "merged"
    assert t1["provenance"] == "fact"
    assert "gate" in t1["missing"] and "evidence" in t1["missing"]
    assert t1["conflicts"][0]["doc_value"] == "planning"
    assert t1["conflicts"][0]["platform_value"] == "done"
    assert "T-002/module/src-qt_snapshot_recorder-models.py" in merged_view["nodes"]
    assert vm.validate_view_model(merged_view) == []

    # rule 3c: plain open code PR -> review/pr_open (slice also mapped by S1 ref).
    facts = load_facts("qt_status")
    facts["github"]["open_prs"].append(
        make_pr(102, repo=repo, title="T-001/S1: record core", files=[existing])
    )
    open_view = build_project("qt-snapshot-recorder", facts=facts)
    t1 = open_view["nodes"]["T-001"]
    assert t1["lifecycle"] == "review"
    assert t1["status"] == "pr_open"
    assert t1["provenance"] == "fact"
    assert t1["conflicts"][0]["platform_value"] == "review"
    sl = open_view["nodes"]["T-001/S1"]
    assert sl["lifecycle"] == "review"
    assert sl["status"] == "pr_open"
    assert sl["provenance"] == "fact"
    assert any(
        s["type"] == "github_pr" and s["url"].endswith("/pull/102") for s in sl["sources"]
    )
    assert vm.validate_view_model(open_view) == []

    # rule 3b: failing checks -> doing/fixing_must_fix + blocker (task + slice).
    facts = load_facts("qt_status")
    facts["github"]["open_prs"].append(
        make_pr(
            103,
            repo=repo,
            title="T-001/S1: record core",
            files=[existing],
            checks=[{"name": "ci", "status": "completed", "conclusion": "failure"}],
        )
    )
    fail_view = build_project("qt-snapshot-recorder", facts=facts)
    t1 = fail_view["nodes"]["T-001"]
    assert t1["lifecycle"] == "doing"
    assert t1["status"] == "fixing_must_fix"
    assert any(b["id"] == f"PR:{repo}#103" for b in t1["blockers"])
    assert fail_view["nodes"]["T-001/S1"]["lifecycle"] == "doing"
    assert fail_view["nodes"]["T-001/S1"]["status"] == "fixing_must_fix"
    assert vm.validate_view_model(fail_view) == []

    # rule 3b: REVIEW blocked -> doing/fixing_must_fix.
    root_blocked = copy_qt_repo(tmp_path / "review_blocked")
    (root_blocked / "docs/reviews/REVIEW-T-001.md").write_text(
        "# REVIEW-T-001\n\n## 结论\n\n`blocked`\n", encoding="utf-8"
    )
    facts = load_facts("qt_status")
    facts["github"]["open_prs"].append(
        make_pr(104, repo=repo, title="T-001 core", files=[existing])
    )
    blocked_view = build_qt_from_root(root_blocked, facts=facts)
    t1 = blocked_view["nodes"]["T-001"]
    assert t1["lifecycle"] == "doing"
    assert t1["status"] == "fixing_must_fix"
    assert blocked_view["nodes"]["REVIEW-T-001"]["status"] == "blocked"
    assert vm.validate_view_model(blocked_view) == []

    # rule 3a: GATE pass + REVIEW pass-with-issues + checks OK -> gate/gate_pass_awaiting_merge.
    root_gate = copy_qt_repo(tmp_path / "gate_pass")
    (root_gate / "docs/reports/GATE-T-001.md").write_text(
        "# GATE-T-001\n\n- **结论：`pass`**\n\n| 验收 | 结果 |\n|---|---|\n| A1 | pass |\n",
        encoding="utf-8",
    )
    (root_gate / "docs/reviews/REVIEW-T-001.md").write_text(
        "# REVIEW-T-001\n\n## 结论\n\n`pass-with-issues`\n", encoding="utf-8"
    )
    facts = load_facts("qt_status")
    facts["github"]["open_prs"].append(
        make_pr(
            105,
            repo=repo,
            title="T-001 core",
            files=[existing],
            checks=[{"name": "ci", "status": "completed", "conclusion": "success"}],
        )
    )
    gate_view = build_qt_from_root(root_gate, facts=facts)
    t1 = gate_view["nodes"]["T-001"]
    assert t1["lifecycle"] == "gate"
    assert t1["status"] == "gate_pass_awaiting_merge"
    assert t1["provenance"] == "fact"
    assert gate_view["nodes"]["T-001/A1"]["status"] == "pass"
    assert gate_view["nodes"]["T-001/A1"]["provenance"] == "fact"
    assert vm.validate_view_model(gate_view) == []

    # checks failing overrides gate pass -> doing.
    facts["github"]["open_prs"][-1]["checks"] = [
        {"name": "ci", "status": "completed", "conclusion": "failure"}
    ]
    doing_view = build_qt_from_root(root_gate, facts=facts)
    t1 = doing_view["nodes"]["T-001"]
    assert t1["lifecycle"] == "doing"
    assert t1["status"] == "fixing_must_fix"


def test_product_release_tag_name_mapping():
    """S6: release mapped by tag/name reference (without commit sha)."""
    facts = load_facts("qt_status")
    facts["github"]["releases"].append(
        make_release(
            "v0.2.0",
            repo="ismaelliang/qt-snapshot-recorder",
            name="T-002 workflow demo v0.2.0",
            commit_sha=None,
            published_at="2026-12-15T12:00:00+08:00",
        )
    )
    view = build_project("qt-snapshot-recorder", facts=facts)
    nodes = view["nodes"]
    rel_id = "REL:ismaelliang/qt-snapshot-recorder@v0.2.0"
    assert rel_id in nodes["T-002/g:prs"]["children"]
    assert "commit_sha" in nodes[rel_id]["missing"]
    assert nodes["T-002"]["lifecycle"] == "done"
    assert nodes["T-002"]["status"] == "released:v0.2.0"
    assert "REL:ismaelliang/qt-snapshot-recorder@v0.2.0" in nodes["T-002"]["conflicts"][0][
        "evidence"
    ]
    assert vm.validate_view_model(view) == []


def test_meta_lifecycle_rules(tmp_path):
    """S6: open design PR, doc approved w/o merge, impl PR open/merged, ADR-only PR."""
    # open design PR on PLAN-VIEW-001 (not platform-approved) -> review/design_review.
    facts = load_facts("team_status")
    facts["github"]["open_prs"].append(
        make_pr(
            201,
            repo="ismaelliang/agent-team-os",
            title="docs: revise project view plan",
            files=["docs/plans/PLAN-VIEW-001.md"],
        )
    )
    design_view = build_project("agent-team-os", facts=facts)
    pv = design_view["nodes"]["PLAN-VIEW-001"]
    assert pv["lifecycle"] == "review"
    assert pv["status"] == "design_review"
    assert pv["provenance"] == "fact"
    assert "PR:ismaelliang/agent-team-os#201" in design_view["nodes"]["PLAN-VIEW-001/g:prs"][
        "children"
    ]
    assert vm.validate_view_model(design_view) == []

    # doc claims approved but no merged PR -> planning + missing platform_evidence + conflict.
    root = copy_team_repo(tmp_path / "approved_no_merge")
    p = root / "docs/plans/PLAN-VIEW-001.md"
    text = p.read_text(encoding="utf-8")
    text = re.sub(r"^Status:.*$", "Status: approved", text, count=1, flags=re.M)
    text = re.sub(r"^Approved-in:.*$", "Approved-in: 2026-12-15", text, count=1, flags=re.M)
    p.write_text(text, encoding="utf-8")
    approved_view = build_team_from_root(root)
    pv = approved_view["nodes"]["PLAN-VIEW-001"]
    assert pv["lifecycle"] == "planning"
    assert pv["status"] == "doc:approved"
    assert pv["provenance"] == "derived"
    assert "platform_evidence" in pv["missing"]
    assert pv["conflicts"] == [
        {
            "field": "approval",
            "doc_value": "approved/2026-12-15",
            "platform_value": "no merged PR",
            "resolution": "platform",
            "evidence": [],
        }
    ]
    assert vm.validate_view_model(approved_view) == []

    # implementation PR open -> review/pr_open (+ slice S2 mapped); checks fail -> doing.
    facts = load_facts("team_status")
    facts["github"]["open_prs"].append(
        make_pr(
            202,
            repo="ismaelliang/agent-team-os",
            title="PLAN-BRIDGE-001/S2 deterministic tools",
            files=["scripts/orchestrator_tools.py"],
        )
    )
    impl_open_view = build_project("agent-team-os", facts=facts)
    br = impl_open_view["nodes"]["PLAN-BRIDGE-001"]
    assert br["lifecycle"] == "review"
    assert br["status"] == "pr_open"
    assert br["provenance"] == "fact"
    assert impl_open_view["nodes"]["PLAN-BRIDGE-001/S2"]["lifecycle"] == "review"
    assert impl_open_view["nodes"]["PLAN-BRIDGE-001/S2"]["status"] == "pr_open"
    assert vm.validate_view_model(impl_open_view) == []

    facts["github"]["open_prs"][-1]["checks"] = [
        {"name": "ci", "status": "completed", "conclusion": "failure"}
    ]
    impl_fail_view = build_project("agent-team-os", facts=facts)
    br = impl_fail_view["nodes"]["PLAN-BRIDGE-001"]
    assert br["lifecycle"] == "doing"
    assert br["status"] == "fixing_must_fix"
    assert impl_fail_view["nodes"]["PLAN-BRIDGE-001/S2"]["lifecycle"] == "doing"
    assert vm.validate_view_model(impl_fail_view) == []

    # implementation PR merged -> done/merged/fact + missing gate/evidence.
    facts = load_facts("team_status")
    facts["github"]["merged_prs"].append(
        make_pr(
            203,
            repo="ismaelliang/agent-team-os",
            title="BRIDGE-001 S2 deterministic tools",
            files=["scripts/orchestrator_tools.py"],
            merged=True,
            merge_commit_sha="2222222abcdef",
        )
    )
    impl_merged_view = build_project("agent-team-os", facts=facts)
    br = impl_merged_view["nodes"]["PLAN-BRIDGE-001"]
    assert br["lifecycle"] == "done"
    assert br["status"] == "merged"
    assert br["provenance"] == "fact"
    assert "gate" in br["missing"] and "evidence" in br["missing"]
    assert "PR:ismaelliang/agent-team-os#203" in impl_merged_view["nodes"][
        "PLAN-BRIDGE-001/g:prs"
    ]["children"]
    assert vm.validate_view_model(impl_merged_view) == []

    # ADR-only PR merges the plan approval (same-plan ADR file match).
    facts = load_facts("team_status")
    facts["github"]["merged_prs"] = [
        make_pr(
            204,
            repo="ismaelliang/agent-team-os",
            title="docs: accept reviewer ADR",
            files=["docs/adr/ADR-REVIEW-001-llm-reviewer-pipeline.md"],
            merged=True,
            merge_commit_sha="3333333abcdef",
        )
    ]
    adr_view = build_project("agent-team-os", facts=facts)
    rev = adr_view["nodes"]["PLAN-REVIEW-001"]
    assert rev["lifecycle"] == "ready"
    assert rev["status"] == "approved_design"
    assert rev["provenance"] == "fact"
    assert rev["conflicts"][0]["platform_value"] == "PR #204 merged"
    assert adr_view["nodes"]["PLAN-BRIDGE-001"]["lifecycle"] == "planning"
    assert "PR:ismaelliang/agent-team-os#204" in adr_view["nodes"]["PLAN-REVIEW-001/g:prs"][
        "children"
    ]
    assert vm.validate_view_model(adr_view) == []


def test_meta_pr_files_truncated_still_maps_approval():
    """S6: PR #7 with files_truncated=True (plan file present) still approves the plan."""
    facts = load_facts("team_status")
    for pr in facts["github"]["merged_prs"]:
        if pr["number"] == 7:
            pr["files"] = ["docs/plans/PLAN-BRIDGE-001.md"]
            pr["files_truncated"] = True
    view = build_project("agent-team-os", facts=facts)
    br = view["nodes"]["PLAN-BRIDGE-001"]
    assert br["lifecycle"] == "ready"
    assert br["status"] == "approved_design"
    assert view["nodes"]["PR:ismaelliang/agent-team-os#7"]["sources"][0]["meta"][
        "files_truncated"
    ] is True
    assert vm.validate_view_model(view) == []


def test_all_sources_urls_and_local_existence():
    """S6/A7: every source URL matches repo/branch/blob-tree and local paths exist."""
    configs = {
        "qt-snapshot-recorder": (build_project("qt-snapshot-recorder"), FIX / "qt_repo", "develop"),
        "agent-team-os": (build_project("agent-team-os"), FIX / "team_repo", "main"),
    }
    for name, (view, root, branch) in configs.items():
        repo = view["project"]["repo"]
        assert view["meta"]["link_issues"] == []
        for nid, node in view["nodes"].items():
            for src in node["sources"]:
                assert src["type"] in vm.SOURCE_TYPES, (nid, src)
                assert src["url"].startswith(f"https://github.com/{repo}/")
                assert src["exists"] is True, (nid, src)
                if src["path"]:
                    full = root / src["path"]
                    assert full.exists(), (nid, src["path"])
                    is_dir = full.is_dir()
                    expected = vm.github_source_url(
                        repo, branch, src["path"], src["anchor"], is_dir=is_dir
                    )
                    assert src["url"] == expected, (nid, src)
                    kind = "tree" if is_dir else "blob"
                    assert f"/{kind}/{branch}/" in src["url"]
                    if is_dir:
                        assert src["path"] not in ("", ".")
                    else:
                        assert full.is_file()
                    if src["anchor"]:
                        assert vm.anchor_exists(full.read_text(encoding="utf-8"), src["anchor"])
                else:
                    assert src["type"] in ("github_pr", "github_release", "git_commit")
                    assert src["url"].startswith(f"https://github.com/{repo}/")


def test_meta_proposed_without_pr_has_no_conflict_and_pending_decisions():
    """S2/S6: proposed/TBD plan without platform PR stays planning (no fabricated approval)."""
    view = build_project("agent-team-os")
    pv = view["nodes"]["PLAN-VIEW-001"]
    assert pv["lifecycle"] == "planning"
    assert pv["provenance"] == "doc"
    assert pv["conflicts"] == []
    assert all(
        view["nodes"][f"VIEW-001/D{i}"]["status"] == "pending" for i in range(1, 4)
    )


def test_risk_nodes_follow_risks_table_order(tmp_path):
    """N3: risk nodes follow RISKS.md table order, not numeric sort."""
    root = copy_qt_repo(tmp_path)
    risks = root / "docs/RISKS.md"
    lines = risks.read_text(encoding="utf-8").splitlines()
    row_r1 = next(i for i, ln in enumerate(lines) if ln.startswith("| R-001 |"))
    row_r2 = next(i for i, ln in enumerate(lines) if ln.startswith("| R-002 |"))
    lines[row_r1], lines[row_r2] = lines[row_r2], lines[row_r1]
    risks.write_text("\n".join(lines) + "\n", encoding="utf-8")
    view = build_qt_from_root(root)
    order = view["nodes"]["project:qt-snapshot-recorder/g:risks"]["children"]
    assert order[:2] == ["R-002", "R-001"]
    assert vm.validate_view_model(view) == []


def test_collector_team_head_and_view_model_contract(monkeypatch, tmp_path):
    """S5: collector emits team_head; fixture shapes match collector; output feeds builder."""
    def fake_git(args):
        if "branch" in args:
            return "main"
        if "rev-parse" in args:
            return "ddb4980abcdef1234567890"
        return ""

    monkeypatch.setattr(crf, "git_out", fake_git)
    assert crf.collect_team_head(FIX / "team_repo") == "main@ddb4980"
    monkeypatch.setattr(crf, "git_out", lambda args: "")
    assert crf.collect_team_head(FIX / "team_repo") is None

    team = load_facts("team_status")
    tz = timezone(timedelta(hours=8))
    start = datetime(2026, 12, 14, tzinfo=tz)
    end = start + timedelta(days=2)

    class NoNetwork:
        def get(self, *args, **kwargs):  # pragma: no cover
            raise AssertionError("network must not be called")

    reused = crf.collect_team_github(
        NoNetwork(),
        "ismaelliang/agent-team-os",
        "ismaelliang/agent-team-os",
        start,
        end,
        primary=team["github"],
    )
    assert reused == team["team_github"]
    assert isinstance(team["team_github"]["merged_prs"][0], dict)
    assert "files" in team["team_github"]["merged_prs"][0]

    # Run collector main() offline with mocked platform/local collectors and feed to view_model.
    monkeypatch.setattr(crf, "load_env", lambda: None)
    monkeypatch.setattr(crf, "gh_token", lambda: "token")
    monkeypatch.setattr(
        crf,
        "collect_product_github",
        lambda *a, **k: {"merged_prs": [], "open_prs": [], "releases": [], "commits": []},
    )
    monkeypatch.setattr(
        crf,
        "collect_local",
        lambda *a, **k: {
            "path": ".",
            "branch": "main",
            "head": "ddb4980abcdef",
            "status_short": [],
            "worktrees": [],
            "commits": [],
        },
    )
    monkeypatch.setattr(crf, "collect_team_head", lambda team_dir: "main@ddb4980")
    monkeypatch.setattr(crf, "collect_tasks", lambda *a, **k: [])
    monkeypatch.setattr(
        crf, "collect_reports", lambda *a, **k: {"gates": [], "reviews": [], "plans": []}
    )
    out = tmp_path / "facts.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "collect_report_facts.py",
            "--project",
            "agent-team-os",
            "--period",
            "status",
            "--no-context",
            "--no-feishu",
            "--projects-file",
            str(FIX / "projects.yaml"),
            "--out",
            str(out),
        ],
    )
    assert crf.main() == 0
    facts = json.loads(out.read_text(encoding="utf-8"))
    assert facts["team_head"] == "main@ddb4980"
    assert facts["team_github"] == {"merged_prs": [], "open_prs": []}
    # Fixture facts and collector output share the same top-level shape.
    assert set(facts.keys()) == set(load_facts("team_status").keys())
    assert set(facts.keys()) == set(load_facts("qt_status").keys())

    view = vm.build_view_model(
        project_config("agent-team-os"),
        facts,
        product_root=FIX / "team_repo",
        facts_path=str(out),
        facts_replay=True,
    )
    assert view["meta"]["platform_status"] == "ok"
    assert view["meta"]["head"] == "main@ddb4980"
    assert view["meta"]["team_head"] == "main@ddb4980"
    assert view["nodes"]["PLAN-BRIDGE-001"]["lifecycle"] == "planning"
    assert vm.validate_view_model(view) == []
