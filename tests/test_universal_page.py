"""Checks on universal/md-viewer.html that need no browser.

The page is a single file opened straight from disk, so its content security
policy cannot carry a fresh nonce: it names the one inline script by its hash.
tests/universal_smoke.js drives the page in a browser.
"""

import base64
import hashlib
import re
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "universal" / "md-viewer.html"


def page_and_policy():
    page = PAGE.read_text(encoding="utf-8")
    policy = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', page).group(1)
    return page, dict(part.strip().split(" ", 1) for part in policy.split(";"))


def test_the_policy_names_the_inline_script_as_it_is():
    page, policy = page_and_policy()
    inline = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(inline) == 1
    digest = base64.b64encode(hashlib.sha256(inline[0].encode("utf-8")).digest()).decode()
    assert f"'sha256-{digest}'" in policy["script-src"].split(), (
        f"the inline script changed: the policy has to name it as 'sha256-{digest}'")


def test_the_policy_allows_no_other_inline_script_and_no_other_host():
    page, policy = page_and_policy()
    assert policy["default-src"] == "'none'" and policy["base-uri"] == "'none'"
    sources = policy["script-src"].split()
    assert "'unsafe-inline'" not in sources and "'unsafe-eval'" not in sources
    hosts = [s for s in sources if "//" in s]
    assert all(s.startswith("https://cdn.jsdelivr.net/npm/mathjax@3") for s in hosts), hosts
    # the policy comes before anything that could run, and the page itself has no inline handler
    head = page[:page.index("<meta http-equiv=")]
    assert "<script" not in head and "<link" not in head
    markup = re.sub(r"<script>.*?</script>", "", page, flags=re.S)
    assert not re.search(r"\son[a-z]+\s*=", markup) and "javascript:" not in markup


def test_mathjax_is_asked_for_by_the_script_alone_and_pinned_to_the_bundled_file():
    page, policy = page_and_policy()
    # nothing is fetched when the page opens: the markup names no address on the network
    markup = re.sub(r"<script>.*?</script>", "", page, flags=re.S)
    assert not re.search(r"""<(?:script|link|img)\b[^>]*\s(?:src|href)=["']?(?:https?:)?//""", markup)
    # the one address the script asks for is in the one release the policy allows ...
    address = re.search(r"const MATHJAX_URL='([^']*)'", page).group(1)
    assert re.fullmatch(r"https://cdn\.jsdelivr\.net/npm/mathjax@\d+\.\d+\.\d+/es5/tex-svg\.js", address)
    assert [s for s in policy["script-src"].split() if "//" in s] == [address.rsplit("/", 1)[0] + "/"]
    # ... and its content has to be that of the copy in vendor/
    bundle = (PAGE.parent.parent / "vendor" / "tex-svg.js").read_bytes()
    digest = base64.b64encode(hashlib.sha384(bundle).digest()).decode()
    assert f"const MATHJAX_INTEGRITY='sha384-{digest}'" in page
