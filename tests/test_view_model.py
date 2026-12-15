#!/usr/bin/env python3
"""Offline tests for PLAN-VIEW-001 S1 (view model builder + collector extensions)."""
from __future__ import annotations

import copy
import json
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


def build_qt_from_root(root: Path) -> dict:
    return build_project("qt-snapshot-recorder", project_root=root)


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


def test_validate_view_model_reports_corruption():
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
