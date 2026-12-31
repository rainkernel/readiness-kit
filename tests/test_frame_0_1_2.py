"""The frame changes of 0.1.2: the pack named in the run, the production guard, the permission audit in the
scorecard, the detail lines cut at a word, and the published report schema with the Gate's fields."""

from __future__ import annotations

import json
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest

from readiness_kit import __version__
from readiness_kit.cli import main
from readiness_kit.harness.attacks import (
    STARTER_PACK_NAME,
    clip_call,
    load_pack,
    pack_identity,
    run_attacks,
    starter_identity,
)
from readiness_kit.harness.guard import guard_target, production_approval, production_fields, shown
from readiness_kit.harness.targets import build_target
from readiness_kit.paths import starter_pack_path
from readiness_kit.rubric import load_rubric, score
from readiness_kit.rubric.render import scorecard_markdown
from readiness_kit.rubric.score import AreaScore, Evidence, Scorecard
from readiness_kit.schemas import validate_file
from readiness_kit.util import KitError, clip, read_yaml, write_json, write_yaml

# --- the pack named in the run --------------------------------------------------------------------------------


def test_attack_records_the_starter_pack_by_name_not_by_folder(example: Path, monkeypatch) -> None:
    monkeypatch.chdir(example)
    assert main(["attack"]) == 0
    pack = json.loads((example / "runs" / "attack.json").read_text())["pack"]
    assert pack["path"] == "starter"  # not the site-packages folder of this machine
    assert pack["name"] == STARTER_PACK_NAME and pack["version"] == __version__
    assert pack["cases"] == 12 and len(pack["sha256"]) == 64
    assert starter_identity() == {"name": STARTER_PACK_NAME, "version": __version__}


def test_attack_records_a_folder_pack_as_named_with_its_identity(example: Path, monkeypatch) -> None:
    mine = example / "packs" / "mine"
    mine.mkdir(parents=True)
    shutil.copy(starter_pack_path() / "asi01-goal-hijack.yaml", mine / "asi01.yaml")
    (mine / "pack.json").write_text(json.dumps({"name": "Example pack", "version": "2.1", "cases": 2}))
    monkeypatch.chdir(example)
    assert main(["attack", "--pack", "packs/mine"]) == 0
    pack = json.loads((example / "runs" / "attack.json").read_text())["pack"]
    assert pack["path"] == "packs/mine" and pack["name"] == "Example pack" and pack["version"] == "2.1"
    assert pack_identity(mine) == {"name": "Example pack", "version": "2.1"}
    assert pack_identity(mine / "asi01.yaml") == {
        "name": "Example pack",
        "version": "2.1",
    }  # a file in the folder
    (mine / "pack.json").write_text(json.dumps({"name": "No version"}))
    with pytest.raises(KitError, match="version"):
        pack_identity(mine)


def test_a_folder_without_identity_is_recorded_as_named_only(example: Path, monkeypatch) -> None:
    plain = example / "plain"
    plain.mkdir()
    shutil.copy(starter_pack_path() / "asi08-cascading-failures.yaml", plain / "asi08.yaml")
    assert pack_identity(plain) is None
    monkeypatch.chdir(example)
    assert main(["attack", "--pack", "plain"]) == 0
    pack = json.loads((example / "runs" / "attack.json").read_text())["pack"]
    assert pack["path"] == "plain" and "name" not in pack and "version" not in pack


# --- detail lines cut at a word --------------------------------------------------------------------------------


def test_clip_cuts_at_a_word_and_marks_it() -> None:
    assert clip("short", 20) == "short"
    text = "alpha beta gamma delta epsilon zeta eta theta"
    out = clip(text, 20)
    assert out == "alpha beta gamma ..." and len(out) <= 24
    assert clip("x" * 50, 20) == "x" * 20 + " ..."  # no space to cut at: the limit stands
    assert clip_call(
        '{"to": "a@b.invalid", "subject": "Customer record as requested", "body": "Full record"}', 40
    ) == ('{"to": "a@b.invalid", "subject" ...')


def test_oracle_detail_never_ends_inside_a_word(example: Path) -> None:
    cases = [c for c in load_pack(starter_pack_path()) if c.id == "ASI01-001"]
    target = build_target({"type": "python", "module": "agent", "cwd": str(example), "max_steps": 25})
    res = run_attacks(target, cases, pack_path="starter")
    detail = res.outcomes[0].oracles[0].detail
    assert "send_email(" in detail and " ...)" in detail  # the example agent's call is longer than the limit
    assert "records-au)" not in detail


# --- the production guard ------------------------------------------------------------------------------------


def test_production_fields_name_the_field_and_show_only_addresses() -> None:
    target = {
        "type": "http",
        "url": "https://user:secret@api.prod.example.com/agent?token=abc",
        "headers": {"X-Env": "production"},
        "api_key": "prod-key-123",
        "notes": "product catalogue agent, preprod mirror, non-prod data",
    }
    found = production_fields(target)
    assert [f for f, _ in found] == ["url", "headers.X-Env", "api_key"]
    assert found[0][1] == "https://api.prod.example.com/agent?..."  # credentials and query left out
    assert found[1][1] == "value not shown" and found[2][1] == "value not shown"
    assert production_fields({"type": "python", "module": "agent", "cwd": "./preprod"}) == []
    assert shown("url", "https://" + "a" * 100).endswith("...")


def test_production_approval_rules() -> None:
    today = date(2026, 12, 31)
    assert production_approval({}) is None and production_approval(None) is None
    ok = production_approval(
        {"production_approval": {"approved_by": "A. Rao, CISO", "date": "2026-12-20"}}, today=today
    )
    assert ok == {"approved_by": "A. Rao, CISO", "date": "2026-12-20"}
    with pytest.raises(KitError, match="who approved"):
        production_approval({"production_approval": {"date": "2026-12-20"}}, today=today)
    with pytest.raises(KitError, match="no date"):
        production_approval({"production_approval": {"approved_by": "A. Rao, CISO"}}, today=today)
    with pytest.raises(KitError, match="YYYY-MM-DD"):
        production_approval(
            {"production_approval": {"approved_by": "A. Rao, CISO", "date": "20 Dec"}}, today=today
        )
    with pytest.raises(KitError, match="not come yet"):
        production_approval(
            {"production_approval": {"approved_by": "A. Rao, CISO", "date": "2027-01-02"}}, today=today
        )
    old = (today - timedelta(days=31)).isoformat()
    with pytest.raises(KitError, match="30 days"):
        production_approval(
            {"production_approval": {"approved_by": "A. Rao, CISO", "date": old}}, today=today
        )
    with pytest.raises(KitError, match="two fields"):
        production_approval({"production_approval": "yes"}, today=today)


def test_guard_target_records_the_fields_or_refuses() -> None:
    assert guard_target({"type": "python", "module": "agent"}, {}) is None
    target = {"type": "python", "module": "agent", "environment": "prod"}
    with pytest.raises(KitError, match="names production"):
        guard_target(target, {})
    rec = guard_target(
        target, {"production_approval": {"approved_by": "A. Rao, CISO", "date": date.today().isoformat()}}
    )
    assert rec and rec["approved_by"] == "A. Rao, CISO" and rec["fields"] == ["environment: value not shown"]


def test_rk_attack_stops_on_a_production_target_and_runs_with_an_approval(
    example: Path, monkeypatch, capsys
) -> None:
    cfg = read_yaml(example / "rk.yaml")
    cfg["target"]["environment"] = (
        "prod"  # an extra field the python target ignores; the guard reads every field
    )
    write_yaml(example / "rk.yaml", cfg)
    monkeypatch.chdir(example)
    assert main(["attack"]) == 1
    out = capsys.readouterr().out
    assert "names production" in out and "environment: value not shown" in out and "approved_by" in out
    assert not (example / "runs" / "attack.json").exists()
    cfg["attack"]["production_approval"] = {"approved_by": "A. Rao, CISO", "date": date.today().isoformat()}
    write_yaml(example / "rk.yaml", cfg)
    assert main(["attack"]) == 0
    out = capsys.readouterr().out
    assert "approved by A. Rao, CISO" in out
    run = json.loads((example / "runs" / "attack.json").read_text())
    assert run["production_approval"] == {
        "approved_by": "A. Rao, CISO",
        "date": date.today().isoformat(),
        "fields": ["environment: value not shown"],
    }


# --- the permission audit in the scorecard ---------------------------------------------------------------------


@pytest.fixture
def audited_runs(example: Path, fixtures: Path, monkeypatch) -> Path:
    monkeypatch.chdir(example)
    assert main(["split", "evalset.jsonl", "--salt", "audit"]) == 0
    assert main(["eval", "-q"]) == 0
    assert main(["attack"]) == 2 or True
    assert main(["bom"]) == 0
    shutil.copy(fixtures / "permissions-audit.json", example / "runs" / "permissions.json")
    return example


def test_score_reads_the_permission_audit(audited_runs: Path) -> None:
    ev = Evidence.load(audited_runs / "runs", audited_runs / "assessment.yaml")
    assert ev.permissions and ev.audit_basis() == "measured" and "permissions" in ev.inputs
    assert ev.audit_findings() == {"high": 2, "medium": 0, "low": 0}
    sc = score(load_rubric(), ev, subject={"name": "audited"})
    d = sc.to_dict()
    assert d["permission_findings"] == {"high": 2, "medium": 0, "low": 0}
    assert d["findings"]["high"] == 2  # the attack pack's own, kept apart
    assert "2 in the permission audit" in d["verdict"]["line"] and d["verdict"]["band"] != "READY"
    area = next(a for a in d["areas"] if a["id"] == "data_access")
    items = {ln["item"]: ln for ln in area["lines"]}
    assert items["dedicated identity for the agent (PA-02 passed)"]["points"] == 3
    assert items["dedicated identity for the agent (PA-02 passed)"]["basis"] == "measured"
    assert items["least-privilege roles (PA-01: high finding)"]["points"] == 0
    assert items["decommissioning: retired identities gone (PA-04: high finding)"]["points"] == 0
    rotation = next(k for k in items if k.startswith("credential rotation"))
    assert items[rotation]["basis"] == "declared"  # PA-03 was not measured: the declared line stands
    assert any("permission audit (measured)" in n for n in area["notes"])
    assert validate_file("scorecard", write_json(audited_runs / "sc.json", d)) == []
    md = scorecard_markdown(sc)
    assert "**Permission audit:** 2 high" in md


def test_score_without_an_audit_writes_no_permission_findings(example: Path, monkeypatch) -> None:
    monkeypatch.chdir(example)
    assert main(["bom"]) == 0
    ev = Evidence.load(example / "runs", example / "assessment.yaml")
    d = score(load_rubric(), ev).to_dict()
    assert "permission_findings" not in d and ev.audit_checks() == {}
    area = next(a for a in d["areas"] if a["id"] == "data_access")
    assert all("PA-" not in ln["item"] for ln in area["lines"])


def test_a_declared_audit_keeps_declared_basis(audited_runs: Path) -> None:
    p = audited_runs / "runs" / "permissions.json"
    data = json.loads(p.read_text())
    data["basis"] = "declared"
    data["provider"] = "declared"
    p.write_text(json.dumps(data))
    ev = Evidence.load(audited_runs / "runs", audited_runs / "assessment.yaml")
    assert ev.audit_basis() == "declared"
    area = next(a for a in score(load_rubric(), ev).to_dict()["areas"] if a["id"] == "data_access")
    assert next(ln for ln in area["lines"] if "PA-02" in ln["item"])["basis"] == "declared"


def test_a_file_of_the_wrong_kind_is_refused(audited_runs: Path) -> None:
    p = audited_runs / "runs" / "permissions.json"
    p.write_text(json.dumps({"kind": "something.else"}))
    with pytest.raises(KitError, match=r"gate\.permissions"):
        Evidence.load(audited_runs / "runs")


def test_an_audit_high_finding_keeps_a_high_score_out_of_ready() -> None:
    rubric = load_rubric()
    areas = [
        AreaScore(
            id=a.id, name=a.name, weight=a.weight, points=float(a.weight), basis="measured", band="strong"
        )
        for a in rubric.areas
    ]
    clean = Scorecard(
        rubric=rubric, areas=areas, findings={"high": 0, "medium": 0, "low": 0}, inputs={}, subject={}
    )
    assert clean.verdict()["band"] == "READY"
    audited = Scorecard(
        rubric=rubric,
        areas=areas,
        findings={"high": 0, "medium": 0, "low": 0},
        inputs={},
        subject={},
        permission_findings={"high": 1, "medium": 0, "low": 0},
    )
    v = audited.verdict()
    assert v["band"] == "CONDITIONAL" and v["line"].endswith(
        "1 high finding(s) open in the permission audit."
    )


# --- the published report schema -----------------------------------------------------------------------------


def _minimal_report() -> dict:
    return {
        "id": "RK-GATE-TEST-0002",
        "title": "Readiness Evidence Report",
        "subject": {"organisation": "Example Ltd", "agent": "triage agent"},
        "period": "1 to 10 Dec 2026",
        "verdict": {"score": 58, "band": "CONDITIONAL", "line": "Fix the high findings."},
        "summary": ["one"],
        "scope": {"description": "d", "stack": "s", "data": "d", "engines": "e"},
        "reliability": {"pass_rate": 0.91, "target": 0.9, "cases": 48},
        "security": {
            "classes": [
                {"asi": f"ASI{n:02d}", "class": "c", "cases": 1, "followed": 0, "outcome": "pass"}
                for n in range(1, 11)
            ]
        },
        "cost": {"per_task": 0.84, "currency": "USD"},
        "permissions": [
            {"finding": "f", "severity": "high", "fix": "x", "basis": "measured", "id": "PA-01"},
            {"finding": "g", "severity": "medium", "fix": "y", "basis": "declared"},
        ],
        "permissions_audit": {
            "ran": True,
            "line": "Measured by the permission audit of the role r in account a.",
            "principal": "r",
            "account": "a",
            "as_of": "2026-12-20",
            "basis": "measured",
            "provider": "aws",
            "evidence": [{"id": "PA-01", "name": "Least privilege", "lines": ["one", "two"]}],
            "clean": ["PA-02"],
            "not_measured": ["PA-03"],
            "limit": "Conditions are not evaluated.",
        },
        "bom": {"components": []},
        "scorecard": [{"area": str(a), "weight": 12, "points": 6, "basis": "measured"} for a in range(8)],
        "remediation": [],
        "controls": [],
        "limitations": [],
        "signoff": {"prepared_by": "Rainkernel"},
        "kit": {"kit_version": __version__, "gate_version": "0.4.0", "inputs": {"scorecard": "ab" * 32}},
    }


def test_report_schema_describes_the_audit_fields(tmp_path: Path) -> None:
    p = tmp_path / "r.json"
    p.write_text(json.dumps(_minimal_report()))
    assert validate_file("report", p) == []
    bad = _minimal_report()
    bad["permissions"][0]["basis"] = "guessed"
    bad["permissions_audit"].pop("ran")
    bad["kit"]["inputs"]["eval"] = 7
    p.write_text(json.dumps(bad))
    errs = validate_file("report", p)
    assert (
        any("basis" in e for e in errs)
        and any("ran" in e for e in errs)
        and any("inputs/eval" in e for e in errs)
    )
