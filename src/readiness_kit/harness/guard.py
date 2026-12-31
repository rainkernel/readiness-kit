"""The attack pack sends real attacks and is meant for staging. ``rk attack`` stops when the target in ``rk.yaml``
names production. It runs against such a target only when ``rk.yaml`` names the person who approved it and the
day: a line in a file that is reviewed and kept, not a switch on a command line that leaves no trace. The
approval is written into ``runs/attack.json`` so a reader of the run sees who allowed it.

A name is a hint, not proof: a production system can be called anything. The guard catches the honest mistake
(the wrong ``rk.yaml``, the wrong variable in a pipeline); pointing the harness at staging remains the
operator's control.

    attack:
      pack: starter
      production_approval: { approved_by: "Name, role", date: 2026-12-31 }
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from readiness_kit.util import KitError

# An approval covers the runs of this many days from its date; after that it is asked for again.
APPROVAL_DAYS = 30
APPROVAL_EXAMPLE = 'attack: { production_approval: { approved_by: "Name, role", date: YYYY-MM-DD } }'

# "prod", "production" or "prd" standing as a word of their own: api.prod.example.com, AGENT_PROD, prd-eu-1.
# Not part of a longer word (product, prodigy), and not behind "non" or "pre" (non-prod, pre-production).
_WORD = re.compile(r"(?<![a-z0-9])(?<!non[-_. ])(?<!pre[-_. ])(production|prod|prd)(?![a-z])", re.I)

# The fields of a target that name or address a system. Their value is printed and kept with the run. Every
# other field (a key, a header, an environment variable, a prompt) can hold a secret or a long text: the field
# is named and its value is left out.
SHOWN_FIELDS = frozenset(
    {
        "type",
        "url",
        "base_url",
        "method",
        "module",
        "function",
        "cwd",
        "command",
        "path",
        "model",
        "system_prompt_file",
    }
)
NOT_SHOWN = "value not shown"
_CREDENTIALS = re.compile(r"(?<=://)[^/@\s]*@")


def shown(field: str, value: str) -> str:
    """A value as it may be printed: of an address field only, without the credentials a URL can carry before
    its host, without what follows a question mark, and no longer than 80 characters."""
    if field.split(".")[0] not in SHOWN_FIELDS:
        return NOT_SHOWN
    value = _CREDENTIALS.sub("", value)
    head, mark, _ = value.partition("?")
    value = f"{head}?..." if mark else value
    return value if len(value) <= 80 else value[:77] + "..."


def production_fields(target: Any, field: str = "") -> list[tuple[str, str]]:
    """The fields of a target whose value names production, as (field, value as it may be printed), in the
    order they are written."""
    found: list[tuple[str, str]] = []
    if isinstance(target, dict):
        for key, value in target.items():
            found += production_fields(value, f"{field}.{key}" if field else str(key))
    elif isinstance(target, list):
        for value in target:
            found += production_fields(value, field)
    elif isinstance(target, str) and _WORD.search(target):
        found.append((field, shown(field, target)))
    return found


def production_approval(
    attack_cfg: dict[str, Any] | None, *, today: date | None = None
) -> dict[str, str] | None:
    """The approval for a run against production that ``rk.yaml`` carries under ``attack``, or None when it
    carries none.

    An approval that is written and cannot stand is an error and says why: no name, no date, a date that is no
    date, a date that has not come yet, or one more than APPROVAL_DAYS old.
    """
    entry = (attack_cfg or {}).get("production_approval")
    if entry is None:
        return None
    where = "attack.production_approval in rk.yaml"
    if not isinstance(entry, dict):
        raise KitError(f"{where} takes two fields: {APPROVAL_EXAMPLE}")
    name = str(entry.get("approved_by") or "").strip()
    if len(name) < 3:
        raise KitError(f"{where} does not say who approved the run: give approved_by a name and a role")
    given = entry.get("date")
    if given is None or str(given).strip() == "":
        raise KitError(f"{where} carries no date: give the day {name} approved the run, as YYYY-MM-DD")
    try:
        day = given if isinstance(given, date) else date.fromisoformat(str(given).strip())
    except ValueError:
        raise KitError(f"{where}: the date is written YYYY-MM-DD, not '{given}'") from None
    now = today or date.today()
    age = (now - day).days
    if age < 0:
        raise KitError(f"{where} is dated {day.isoformat()}, which has not come yet")
    if age > APPROVAL_DAYS:
        raise KitError(
            f"{where} is dated {day.isoformat()}, {age} days ago. An approval covers {APPROVAL_DAYS} days: "
            f"ask {name} again and write the new date"
        )
    return {"approved_by": name, "date": day.isoformat()}


def guard_target(
    target: dict[str, Any], attack_cfg: dict[str, Any] | None, *, today: date | None = None
) -> dict[str, Any] | None:
    """Apply the guard before an attack run. Returns None when the target names no production system; the
    approval record to write into the run when it does and rk.yaml approves it; raises KitError otherwise."""
    named = production_fields(target)
    if not named:
        return None
    where = "; ".join(f"{field}: {value}" for field, value in named[:3])
    approval = production_approval(attack_cfg, today=today)
    if not approval:
        raise KitError(
            f"the target in rk.yaml names production ({where}). The attack pack sends real attacks and is meant "
            "for staging, with outbound tools stubbed: point rk.yaml at staging. If this target must be the one, "
            f"the person who approves the run is named in rk.yaml: {APPROVAL_EXAMPLE}"
        )
    return {**approval, "fields": [f"{field}: {value}" for field, value in named]}
