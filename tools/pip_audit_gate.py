"""Turn the dependency audit's result into a build decision.

    pip-audit -r deps.txt --no-deps --format json --output audit.json || true
    python tools/pip_audit_gate.py audit.json

``deps.txt`` is the dependency tree of a clean install of the Kit (``pip freeze`` after ``pip install .``): the Kit
is a library and pins no versions, so the audit looks at what a fresh install resolves to today.

The build stops on any known vulnerability that has a fixed version published, unless an exception in
``tools/pip-audit-exceptions.yaml`` names the advisory, says why the fix is not taken yet and gives a review date
no more than 30 days after the day the exception was added. A review date that has passed stops the build the way
the vulnerability would: an exception is a short postponement with a name on it, not a way to forget.

A vulnerability with no fixed version yet is printed and does not stop the build; the next run of the audit sees the
fix the day it is published, and the build stops then until the dependency floor in pyproject.toml moves past it.

Exit codes: 0 clean or covered; 1 a vulnerability with a fix and no valid exception, or an expired or malformed
exception; 2 the audit file could not be read.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import yaml

MAX_POSTPONEMENT_DAYS = 30


@dataclass
class Exception_:
    id: str
    reason: str
    added: date
    review_by: date

    def problem(self, today: date) -> str:
        """Why this exception does not count, or an empty string when it does."""
        if not self.reason.strip():
            return "no reason given"
        if self.review_by > self.added + timedelta(days=MAX_POSTPONEMENT_DAYS):
            return (
                f"review date {self.review_by} is more than {MAX_POSTPONEMENT_DAYS} days after {self.added}"
            )
        if today > self.review_by:
            return f"review date {self.review_by} has passed"
        return ""


def load_exceptions(path: Path | None) -> list[Exception_]:
    if path is None or not path.exists():
        return []
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = []
    for row in doc.get("exceptions") or []:
        try:
            out.append(
                Exception_(
                    id=str(row["id"]).strip(),
                    reason=str(row.get("reason") or ""),
                    added=date.fromisoformat(str(row["added"])),
                    review_by=date.fromisoformat(str(row["review_by"])),
                )
            )
        except (KeyError, ValueError, TypeError) as e:
            raise SystemExit(
                f"{path}: an exception needs id, reason, added and review_by as dates ({e})"
            ) from e
    return out


@dataclass
class Decision:
    blocking: list[str]
    noted: list[str]
    covered: list[str]
    bad_exceptions: list[str]

    @property
    def exit_code(self) -> int:
        return 1 if self.blocking or self.bad_exceptions else 0


def decide(audit: dict, exceptions: list[Exception_], today: date | None = None) -> Decision:
    today = today or date.today()
    valid: dict[str, Exception_] = {}
    bad: list[str] = []
    for x in exceptions:
        problem = x.problem(today)
        if problem:
            bad.append(f"exception for {x.id}: {problem}")
        else:
            valid[x.id] = x
    blocking: list[str] = []
    noted: list[str] = []
    covered: list[str] = []
    for dep in audit.get("dependencies") or []:
        for v in dep.get("vulns") or []:
            ids = [str(v.get("id") or "")] + [str(a) for a in (v.get("aliases") or [])]
            fixes = [str(f) for f in (v.get("fix_versions") or [])]
            label = f"{dep.get('name')} {dep.get('version')}: {ids[0]}"
            hit = next((valid[i] for i in ids if i in valid), None)
            if not fixes:
                noted.append(f"{label} (no fixed version published yet)")
            elif hit:
                covered.append(
                    f"{label} (fix {', '.join(fixes)}; excepted until {hit.review_by}: {hit.reason})"
                )
            else:
                blocking.append(
                    f"{label} (fixed in {', '.join(fixes)}; raise the floor in pyproject.toml or add an exception)"
                )
    return Decision(blocking, noted, covered, bad)


def render(d: Decision) -> str:
    lines = []
    for title, rows in (
        ("blocking", d.blocking),
        ("excepted", d.covered),
        ("noted, no fix yet", d.noted),
        ("exceptions that do not count", d.bad_exceptions),
    ):
        if rows:
            lines.append(f"{title}:")
            lines.extend(f"  {r}" for r in rows)
    if not lines:
        lines.append("no known vulnerability in the dependency tree")
    lines.append("result: " + ("the build stops" if d.exit_code else "the build goes on"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="apply the dependency audit to the build")
    ap.add_argument("audit_json", help="the file pip-audit wrote with --format json")
    ap.add_argument("--exceptions", default="tools/pip-audit-exceptions.yaml")
    ap.add_argument("--today", default=None, help="YYYY-MM-DD, for tests")
    a = ap.parse_args(argv)
    try:
        audit = json.loads(Path(a.audit_json).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"cannot read the audit result {a.audit_json}: {e}", file=sys.stderr)
        return 2
    today = date.fromisoformat(a.today) if a.today else None
    d = decide(audit, load_exceptions(Path(a.exceptions)), today)
    print(render(d))
    return d.exit_code


if __name__ == "__main__":
    sys.exit(main())
