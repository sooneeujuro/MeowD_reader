"""The README says what the viewers need the network for and which files make
up the project. These checks tie those statements to the code and the files,
so that one does not change without the other."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_the_readme_names_what_the_universal_viewer_fetches():
    page = (ROOT / "universal" / "md-viewer.html").read_text(encoding="utf-8")
    host, release = re.search(r"const MATHJAX_URL='https://([^/']+)/npm/mathjax@([\d.]+)/", page).groups()
    assert f"`{host}`" in README and f"MathJax {release}" in README
    # the claim of the first version, from before the viewers typeset formulas
    assert "네트워크 0" not in README


def test_the_file_list_names_files_that_exist():
    listing = README.split("## 📁 구성")[1].split("```")[1]
    for name in ("md_view.py", "update.ps1", "editor.example.txt", "universal/md-viewer.html",
                 "vendor/tex-svg.js", "tests/"):
        assert name in listing, name
        assert (ROOT / name).exists(), name
