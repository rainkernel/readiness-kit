"""The exit code is the verdict: nothing but the work sets it.

`rk attack --fail-on-high` is what a pipeline reads. Up to 0.1.2 the command stopped when the reader of its
output left (`| head`, `| grep -q`) and answered 0, so a run with a high finding could pass. These tests run the
command with a real pipe on stdout and close the reader's end, as those tools do.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from readiness_kit.cli import main

RK = [sys.executable, "-c", "import sys; from readiness_kit.cli import main; sys.exit(main())"]

# The branch for Windows in cli.say() follows the documented behaviour of its pipes and has not been run on a
# Windows machine of ours: there the result of these tests is reported in the run's summary, not required.
reported_on_windows = pytest.mark.xfail(
    sys.platform == "win32",
    reason="closed-pipe handling on Windows: reported, not yet required",
    strict=False,
)


def run_with_no_reader(args: list[str], cwd: Path, read_first_line: bool = False) -> tuple[int, str, str]:
    """PYTHONUNBUFFERED is taken out of the child's environment: with it set, Python has nothing left to flush
    at exit and one form of the fault (exit code 120) does not show."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUNBUFFERED"}
    p = subprocess.Popen([*RK, *args], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        first = p.stdout.readline().decode("utf-8", "replace") if read_first_line else ""
        p.stdout.close()
        code = p.wait(timeout=120)
        err = p.stderr.read().decode("utf-8", "replace")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        p.stderr.close()
    return code, first, err


def quiet(err: str) -> bool:
    return not any(w in err for w in ("BrokenPipe", "Exception ignored", "Traceback", "Errno"))


def test_a_high_finding_is_exit_2_when_the_output_is_read_to_the_end(example: Path) -> None:
    r = subprocess.run(
        [*RK, "attack", "--fail-on-high"], cwd=example, capture_output=True, text=True, timeout=120
    )
    assert r.returncode == 2, r.stdout + r.stderr
    assert "high" in r.stdout


@reported_on_windows
def test_a_high_finding_is_exit_2_when_nobody_reads(example: Path) -> None:
    code, _, err = run_with_no_reader(["attack", "--fail-on-high"], example)
    assert code == 2 and quiet(err), (code, err)  # 0.1.2 answered 0 here
    assert (example / "runs" / "attack.json").exists()


@reported_on_windows
def test_a_high_finding_is_exit_2_when_the_reader_leaves_after_one_line(example: Path) -> None:
    code, first, err = run_with_no_reader(["attack", "--fail-on-high"], example, read_first_line=True)
    assert first.startswith("attack ")
    assert code == 2 and quiet(err), (code, err)


@reported_on_windows
def test_the_demo_finishes_when_its_reader_leaves_after_one_line(tmp_path: Path) -> None:
    code, first, err = run_with_no_reader(["demo", "--out", "d", "-q"], tmp_path, read_first_line=True)
    assert first.startswith("demo ")
    assert code == 0 and quiet(err), (code, err)
    assert (tmp_path / "d" / "runs" / "scorecard.json").exists()


@reported_on_windows
def test_help_cut_short_by_its_reader_is_quiet(tmp_path: Path) -> None:
    code, _, err = run_with_no_reader(["--help"], tmp_path)
    assert code == 0 and quiet(err), (code, err)


def test_a_mistyped_option_is_exit_1_and_never_the_findings_code(capsys) -> None:
    for args in (["attack", "--fail-on-hgih"], ["no-such-command"], []):
        with pytest.raises(SystemExit) as stopped:
            main(args)
        assert stopped.value.code == 1, args
        assert "error:" in capsys.readouterr().err
