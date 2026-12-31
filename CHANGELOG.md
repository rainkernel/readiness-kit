# Changelog

All notable changes to the Readiness Kit. The format follows Keep a Changelog; versions follow SemVer.
A release exists when its tag exists.

## [Unreleased]

## [0.1.3] - 2026-12-31

The exit code is the verdict, and from this release nothing but the work sets it. If a pipeline of yours reads
`rk attack --fail-on-high` through `head`, `grep -q` or any reader that stops early, upgrade: on 0.1.0 to 0.1.2
that step could pass with a high finding.

### Fixed
- A closed pipe no longer changes the exit code. When the reader of stdout left before the command had finished
  writing (`rk attack --fail-on-high | head -5`, `... | grep -q followed`), the command stopped at that line and
  answered 0, whatever it had found. `runs/attack.json` was written and was right; the exit code was not. Now
  `say()` stops writing, points stdout at the null device and the command runs to its end: a high finding is
  exit 2 with nobody reading, and `rk demo` writes every artefact. The demo's own lines go through `say()` too,
  and the help text is flushed inside `main()`, so neither ends in exit code 120 with `BrokenPipeError` on stderr.
- A mistyped option, a missing argument or an unknown command is exit 1 with the usage line. It was 2, argparse's
  own choice, which for `rk attack --fail-on-high` means a high finding was followed.
- The README names the current release. Its release line and its list of releases still said v0.1.1 when 0.1.2
  was tagged, so the project page on PyPI for 0.1.2 carries the older line until the next release; the page on
  GitHub is right from this change. `tests/test_release_line.py` holds the README to the package's version from
  now on.

### Tests
- `tests/test_exit_codes.py`: the command run with a real pipe whose reader leaves at once, or after one line;
  the findings code read to the end and unread; the demo cut short; a mistyped option. The child runs without
  `PYTHONUNBUFFERED`. On Windows the closed-pipe tests are reported, not yet required.

## [0.1.2] - 2026-12-31

The frame catches up with what the Agent Readiness Gate learned on top of it between October and December: the
pack named in the run, the production guard, a permission audit in the scorecard, and the published report schema
describing what the Gate now writes. Every artefact keeps its shape; a Gate that reads 0.1.1 artefacts reads these.

### Added
- `rk attack` stops when a field of the target in rk.yaml names production (`prod`, `production` or `prd` as a
  word of its own; not `product`, `non-prod` or `preprod`). It runs against such a target only when rk.yaml
  carries `attack.production_approval` with `approved_by` (a name and a role) and `date` (within 30 days); there
  is no command-line switch. The approval is written into `runs/attack.json` with the fields that carried the
  word; of an address field the value is shown without credentials or query, of any other field it is not shown.
- The pack is named in the run. `runs/attack.json` records `pack.name` and `pack.version` from a `pack.json` (or
  `pack.yaml`) beside the cases; the bundled starter pack is "Readiness Kit starter pack" with the Kit's version.
  `pack.path` is now the pack as it was named on the command line or in rk.yaml (`starter` for the bundled pack),
  no longer the folder it resolved to on the machine that ran it.
- `rk score` reads a permission audit when `runs/permissions.json` is in the runs folder (kind `gate.permissions`,
  as the Gate writes it, or `rk.permissions`). Its checks replace the declared identity lines of the data-access
  area: PA-02 dedicated identity, PA-01 least privilege, PA-04 decommissioning, PA-03 credential rotation; a check
  that passed earns the line's points, a finding earns none and names itself, a check the audit could not measure
  leaves the declared line standing. The audit's findings go into the scorecard as `permission_findings`, apart
  from the attack pack's `findings`, and a high one keeps a score out of the READY band, as the rubric's
  high-finding rule now says. The Kit writes no audit itself.
- The published Evidence Report schema describes the fields the Gate has written since 0.2.0: `permissions[].basis`
  (measured, recorded, declared) and `permissions[].id`; `permissions_audit` (whether an audit ran, on what, its
  evidence, what was clean and what was not measured); `scorecard[].basis`; `kit.gate_version` and `kit.inputs`
  as the SHA-256 per input. `rk validate report` checks a Gate report against it.
- The dependency audit in CI is a gate: `tools/pip_audit_gate.py` stops the build on a known vulnerability with a
  fixed version, unless `tools/pip-audit-exceptions.yaml` names the advisory with a reason and a review date at
  most 30 days out; a vulnerability with no fix yet is printed and does not stop the build.
- CI runs on Python 3.15 (pre-release) beside 3.10 to 3.14.

### Changed
- A recorded tool call in an oracle's detail line is cut at a whole word and closed with three dots when it is
  longer than the limit (120 characters); 0.1.1 cut it where the limit fell, often inside a word. The same rule
  shortens the audit's finding in a scorecard line.
- `rubric/readiness-rubric.yaml`: the data-access area is measured by the BOM and by a permission audit when one
  is present; the high-finding rule names the attack pack, the scanners and the permission audit. Weights,
  bands and the rubric version are unchanged.
- docs/FORMATS.md: the pack identity file, the production guard, the permission audit as an input of `rk score`,
  and the new fields of the attack artefact and the scorecard.

## [0.1.1] - 2026-10-22

### Fixed
- The README's links to the walkthrough, the design note, the other docs, SECURITY.md, LICENSE and NOTICE were relative to the repository, so on pypi.org they returned 404; they are absolute now. No code change; the wheel is the same package with the corrected description.

## [0.1.0] - 2026-10-22

The first release: the frame under the Agent Readiness Gate. Planned for 18 October 2026 and tagged on the 22nd.

### Added
- `rk` command line: `init`, `demo`, `split`, `eval`, `attack`, `scan`, `bom`, `cost`, `score`, `validate`, `version`.
- Harness: five target types (`python`, `http`, `openai-chat`, `command`, `replay`) behind one agent contract; ten deterministic graders; the held-out split (`sha256(salt + ":" + id) < fraction`) with the set's hash and the salt recorded in every run.
- Starter attack pack: twelve cases over OWASP ASI01–ASI10 with deterministic oracles, remediation per case, and the case schema the full pack shares.
- Rubric: the eight areas and weights of the Evidence Report's scorecard, bands, scoring rules; scorecard as JSON (schema) and Markdown; measured/declared/not-measured labelled per area; the Evidence Report schema.
- Adapters: Cisco mcp-scanner, Snyk agent-scan, SPLX Agentic Radar, Promptfoo: subprocess runners with raw output kept and findings normalised; skipped tools named with the reason.
- Agent BOM: `agent.yaml` manifest, discovery of MCP client configs, skill files and prompts, Agentic Radar graph import, CycloneDX 1.6 emitter with hashes and `rk:` properties; unversioned and unpinned components flagged.
- Cost: parsers for OpenTelemetry JSONL, OTLP JSON, Langfuse exports and the Kit's own runs; price table by glob; cost per completed task with retries and tool calls; ceiling ratio and monthly projection; unpriced tokens reported.
- Example: a deliberately weak ticket-triage agent with an 80-case synthetic set, synthetic traces, manifest, assessment and example prices; `rk demo` runs everything on it offline.
- Benchmark: support-ticket classification on the Bitext data set, deterministic preparation and the published command, and `chart.py`, which draws the held-out and dev pass rates from the run file (standard library only) as the SVG in `docs/`.
- Documentation: design note, ten-minute walkthrough, file formats, adapters, benchmark.
- Tests (pytest, offline) and CI on Python 3.10–3.13 on Linux, plus Windows and macOS on 3.12, including a wheel install and demo run from a clean environment, and a dependency audit.
- Runs on Windows as well as Linux and macOS: the `command` target passes a command string to the operating system as it is and talks to the agent in UTF-8; the scanner runner resolves tools through PATH (including `.cmd` and `.exe` shims) and reads their output as UTF-8; the CLI never fails on a console that cannot print a non-ASCII character.
- From the first walkthrough on a fresh machine (10 October): `rk init` names the templates after the project folder instead of the example; `rk scan` refuses a `--config-path`, `--tools-json` or `--promptfoo-config` that does not exist instead of scanning without it; `rk attack` names the bundled pack rather than printing its install path; output piped into `head` ends quietly; CI covers Python 3.14.
- Release workflow: the tag must match the version in three places; build and twine check; publish to PyPI through a trusted publisher (no API token); GitHub release with the artefacts and this changelog's section; install of the published version on Linux, Windows and macOS. RELEASING.md is the checklist.
