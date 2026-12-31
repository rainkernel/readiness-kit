"""The README names the release the package is.

The release line near the top and the first entry of the list of releases are read on GitHub and, as the
package's long description, on PyPI. 0.1.2 was tagged with both still naming 0.1.1; these two tests fail a
release whose README was not brought along.
"""

from pathlib import Path

from readiness_kit import __version__

README = Path(__file__).resolve().parents[1] / "README.md"


def test_release_line_names_this_version():
    text = README.read_text(encoding="utf-8")
    assert f"**Release: v{__version__} · " in text


def test_list_of_releases_starts_with_this_version():
    text = README.read_text(encoding="utf-8")
    releases = text.split("## Releases", 1)[1]
    first = next(line for line in releases.splitlines() if line.startswith("- **v"))
    assert first.startswith(f"- **v{__version__} · ")
