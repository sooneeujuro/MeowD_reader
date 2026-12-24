"""Tests for the pure functions of md_view.py.

Run from the repository root:  pip install -r tests/requirements.txt && pytest
"""

import re

import md_view


def render(md_text):
    """Return (whole page, document body, table-of-contents sidebar)."""
    page = md_view.render_html(md_text, "t.md", "", "mdedit:")
    body = page.split('<main class="md-body">', 1)[1].split("</main>", 1)[0]
    toc = page.split('<aside class="toc-col">', 1)[1].split("</aside>", 1)[0]
    return page, body, toc


def heading_ids(body):
    return re.findall(r'<h[1-6] id="([^"]*)"', body)


# --- heading anchors ----------------------------------------------------------

def test_slug_keeps_letters_of_every_script():
    assert md_view._slug("둘째 제목") == "둘째-제목"
    assert md_view._slug("English Heading") == "english-heading"
    assert md_view._slug("셋째 (h3) 제목") == "셋째-h3-제목"
    assert md_view._slug("Žlutý kůň") == "žlutý-kůň"


def test_slug_follows_github_for_punctuation_and_emoji():
    # GitHub drops the punctuation but keeps every space as a hyphen.
    assert md_view._slug("✨ 특징") == "-특징"
    assert md_view._slug("A & B") == "a--b"
    assert md_view._slug("snake_case and kebab-case") == "snake_case-and-kebab-case"


def test_korean_headings_get_ids_that_document_links_can_reach():
    _, body, toc = render(
        "# 한글 제목 하나\n\n[이동](#둘째-제목)\n\n## 둘째 제목\n\n## English Heading\n"
    )
    assert heading_ids(body) == ["한글-제목-하나", "둘째-제목", "english-heading"]
    assert '<a href="#둘째-제목">이동</a>' in body
    assert re.findall(r'href="([^"]*)"', toc) == [
        "#한글-제목-하나", "#둘째-제목", "#english-heading"]


def test_repeated_and_empty_headings_stay_unique():
    _, body, _ = render("# 가\n\n# 가\n\n# A\n\n# A\n\n# 가-1\n\n# 🚀\n\n# 🎉\n")
    assert heading_ids(body) == [
        "가", "가-1", "a", "a-1", "가-1-1", "section", "section-1"]
