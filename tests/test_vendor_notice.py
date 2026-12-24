"""The MathJax file in vendor/ is another project's work: it has to come with
its licence, and the notice next to it has to describe the file that is there."""

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_bundled_mathjax_comes_with_its_licence():
    licence = (ROOT / "vendor" / "LICENSE-MathJax.txt").read_text(encoding="utf-8")
    assert "Apache License" in licence and "Version 2.0, January 2004" in licence
    assert "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION" in licence
    assert "END OF TERMS AND CONDITIONS" in licence


def test_the_notice_describes_the_file_that_is_bundled():
    notice = (ROOT / "vendor" / "README.md").read_text(encoding="utf-8")
    bundle = (ROOT / "vendor" / "tex-svg.js").read_bytes()
    assert "Apache License 2.0" in notice and "LICENSE-MathJax.txt" in notice
    assert hashlib.sha256(bundle).hexdigest() in notice
    release = re.search(r"mathjax@(\d+\.\d+\.\d+)", notice).group(1)
    assert f'VERSION="{release}"'.encode() in bundle


def test_the_readme_credits_mathjax():
    credits = (ROOT / "README.md").read_text(encoding="utf-8").split("## 라이선스 / 크레딧")[1]
    assert "MathJax" in credits and "Apache-2.0" in credits
