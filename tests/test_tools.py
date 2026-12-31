"""tools/pip_audit_gate.py: the dependency audit as a build decision."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "pip_audit_gate.py"


def _load():
    spec = importlib.util.spec_from_file_location("pip_audit_gate", TOOL)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod  # dataclasses resolve the module's annotations through sys.modules
    spec.loader.exec_module(mod)
    return mod


def _audit(*vulns: dict) -> dict:
    return {"dependencies": [{"name": "somelib", "version": "1.0", "vulns": list(vulns)}]}


def test_a_fixed_vulnerability_stops_the_build_unless_excepted(tmp_path: Path) -> None:
    gate = _load()
    today = date(2026, 12, 31)
    fixed = {"id": "GHSA-xxxx", "aliases": ["CVE-2026-0001"], "fix_versions": ["1.1"]}
    d = gate.decide(_audit(fixed), [], today)
    assert d.exit_code == 1 and d.blocking and "raise the floor" in d.blocking[0]
    ok = gate.Exception_(
        id="CVE-2026-0001", reason="1.1 breaks the HTTP adapter; fix in hand", added=today, review_by=today
    )
    d = gate.decide(_audit(fixed), [ok], today)
    assert d.exit_code == 0 and d.covered and not d.blocking
    expired = gate.Exception_(
        id="GHSA-xxxx", reason="r", added=date(2026, 11, 1), review_by=date(2026, 11, 20)
    )
    d = gate.decide(_audit(fixed), [expired], today)
    assert d.exit_code == 1 and d.bad_exceptions and d.blocking
    too_long = gate.Exception_(id="GHSA-xxxx", reason="r", added=today, review_by=date(2027, 3, 1))
    assert "more than 30 days" in gate.decide(_audit(fixed), [too_long], today).bad_exceptions[0]


def test_a_vulnerability_without_a_fix_is_noted_only(tmp_path: Path) -> None:
    gate = _load()
    d = gate.decide(_audit({"id": "GHSA-nofix", "fix_versions": []}), [], date(2026, 12, 31))
    assert d.exit_code == 0 and d.noted and "no fixed version" in d.noted[0]
    assert "the build goes on" in gate.render(d)


def test_main_reads_the_files(tmp_path: Path, capsys) -> None:
    gate = _load()
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps({"dependencies": []}))
    exc = tmp_path / "exceptions.yaml"
    exc.write_text("exceptions: []\n")
    assert gate.main([str(audit), "--exceptions", str(exc)]) == 0
    assert "no known vulnerability" in capsys.readouterr().out
    assert gate.main([str(tmp_path / "missing.json")]) == 2
