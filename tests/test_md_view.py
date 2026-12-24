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


# --- task lists -----------------------------------------------------------------

def test_task_items_become_disabled_checkboxes():
    _, body, _ = render("- [ ] one\n- [x] two\n* [X] three\n- plain\n\n1. [ ] numbered\n")
    assert body.count('<li class="task"><input type="checkbox" disabled> ') == 2
    assert body.count('<li class="task"><input type="checkbox" disabled checked> ') == 2
    assert "<li>plain</li>" in body


def test_task_items_in_a_loose_list_become_checkboxes_too():
    # Blank lines between the items make Markdown wrap each item in <p>.
    _, body, _ = render("- [ ] one\n\n- [x] two\n\n- plain\n")
    assert '<li class="task">\n<p><input type="checkbox" disabled> one</p>' in body
    assert '<li class="task">\n<p><input type="checkbox" disabled checked> two</p>' in body
    assert "<li>\n<p>plain</p>" in body
    assert "[ ]" not in body and "[x]" not in body


def test_square_brackets_that_are_not_task_markers_are_left_alone():
    _, body, _ = render(
        "para [ ] text\n\n    - [ ] in code\n\n- item with [x] inside\n- [x]no space\n")
    assert "checkbox" not in body
    assert "<p>para [ ] text</p>" in body
    assert "- [ ] in code" in body
    assert "<li>item with [x] inside</li>" in body


# --- reading the file -----------------------------------------------------------

def test_utf8_bom_is_dropped_so_the_first_line_stays_a_heading():
    text = md_view._decode_markdown(b"\xef\xbb\xbf# BOM \xec\xa0\x9c\xeb\xaa\xa9\n")
    assert text == "# BOM 제목\n"
    _, body, _ = render(text)
    assert '<h1 id="bom-제목">BOM 제목</h1>' in body


def test_utf16_with_a_byte_order_mark_is_decoded():
    for encoding in ("utf-16-le", "utf-16-be"):
        data = "\ufeff# 제목\n\n본문\n".encode(encoding)
        assert md_view._decode_markdown(data) == "# 제목\n\n본문\n"


def test_cp949_text_is_decoded_when_it_is_not_utf8():
    data = "# 한글 제목\n\n본문입니다\n".encode("cp949")
    assert md_view._decode_markdown(data) == "# 한글 제목\n\n본문입니다\n"


def test_plain_utf8_and_line_endings():
    assert md_view._decode_markdown("# 제목\r\n\r\nText\rend".encode("utf-8")) == "# 제목\n\nText\nend"
    assert md_view._decode_markdown(b"") == ""


def test_other_legacy_text_falls_back_to_the_locale_then_to_replacement(monkeypatch):
    data = b"caf\xe9 au lait"  # neither UTF-8 nor CP949
    monkeypatch.setattr(md_view.locale, "getpreferredencoding", lambda *a: "cp1252")
    assert md_view._decode_markdown(data) == "café au lait"
    monkeypatch.setattr(md_view.locale, "getpreferredencoding", lambda *a: "utf-8")
    assert md_view._decode_markdown(data) == "caf\ufffd au lait"
    monkeypatch.setattr(md_view.locale, "getpreferredencoding", lambda *a: "no-such-codec")
    assert md_view._decode_markdown(data) == "caf\ufffd au lait"


def test_main_reads_bom_and_cp949_files(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(md_view.webbrowser, "open", opened.append)
    monkeypatch.setattr(md_view.tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    for name, data in (("bom.md", b"\xef\xbb\xbf# BOM \xec\xa0\x9c\xeb\xaa\xa9\n"),
                       ("cp949.md", "# 한글 제목\n".encode("cp949"))):
        src = tmp_path / name
        src.write_bytes(data)
        assert md_view.main([str(src)]) == 0
    pages = [(tmp_path / "tmp" / "md-viewer" / url.rsplit("/", 1)[1]).read_text(encoding="utf-8")
             for url in opened]
    assert '<h1 id="bom-제목">BOM 제목</h1>' in pages[0]
    assert '<h1 id="한글-제목">한글 제목</h1>' in pages[1]
