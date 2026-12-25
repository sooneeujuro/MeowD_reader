"""Reading notes and caches that other tools leave next to the viewer hold text
of the documents that were read. None of it may end up in this repository."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def ignored(name):
    try:
        # without the personal ignore file of whoever runs this
        run = subprocess.run(["git", "-c", "core.excludesFile=", "check-ignore", "-q",
                              "--no-index", name], cwd=ROOT, capture_output=True)
    except FileNotFoundError:
        pytest.skip("git not found")
    if run.returncode not in (0, 1):
        pytest.skip("not a git checkout")
    return run.returncode == 0


@pytest.mark.parametrize("name", [
    "vocab.json", "vocab.json.x1y2z3.tmp", "ko_cache/note.ko.json", "service_key.txt",
    ".pytest_cache/README.md",
    "universal/vocab.json", "universal/ko_cache/note.ko.json"])
def test_local_data_is_ignored(name):
    assert ignored(name)


def test_the_files_of_the_project_are_not():
    for name in ("md_view.py", "editor.example.txt", "vendor/tex-svg.js", "tests/requirements.txt"):
        assert not ignored(name), name


def test_the_chosen_editor_is_not_shipped():
    """An update.ps1 from before editor.example.txt replaces the user's editor.txt
    with the one of the repository, if there is one."""
    assert ignored("editor.txt")
    assert not subprocess.run(["git", "ls-files", "editor.txt"], cwd=ROOT, capture_output=True).stdout
