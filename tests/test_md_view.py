"""Tests for the pure functions of md_view.py.

Run from the repository root:  pip install -r tests/requirements.txt && pytest
"""

import html
import os
import random
import re
import time
from pathlib import Path
from urllib.parse import unquote

import pytest

import md_view

FIXTURES = Path(__file__).resolve().parent / "fixtures"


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


# --- math ---------------------------------------------------------------------------

def text_of(body):
    return html.unescape(re.sub(r"<[^>]+>", "", body))


def test_math_is_typeset_in_text_but_left_alone_in_code():
    _, body, _ = render(
        "Inline $a_b$ and display\n\n$$\\frac{a_1}{b_2}$$\n\n"
        "`$c_d$` and ``$e_f$ ` tick``\n\n"
        "```\n$g_h$\n```\n\n"
        "````\n```\n$i_j$\n```\n````\n\n"
        "~~~\n$k_l$\n~~~\n\n"
        "para\n\n    indented $m_n$ code\n\n"
        "<pre>$o_p$</pre>\n\n<kbd>$q_r$</kbd>\n")
    text = text_of(body)
    assert r"Inline \(a_b\) and display" in text and r"\[\frac{a_1}{b_2}\]" in text
    for code in ("$c_d$", "$e_f$ ` tick", "$g_h$", "$i_j$", "$k_l$", "indented $m_n$ code",
                 "$o_p$", "$q_r$"):
        assert code in text, code
    assert text.count("\\(") == 1 and text.count("\\[") == 1


def test_math_in_addresses_and_attributes_is_left_as_typed():
    _, body, _ = render(
        '[x](http://example.invalid/?a=$b_c$) ![plot of $d_e$](f.png "g $h_i$")\n\n'
        '<span title="$j_k$">l</span>\n')
    assert 'href="http://example.invalid/?a=$b_c$"' in body
    assert 'alt="plot of $d_e$"' in body and 'title="g $h_i$"' in body
    assert '<span title="$j_k$">l</span>' in body
    assert "\\(" not in body


def test_dollar_amounts_and_escaped_dollars_are_not_math():
    _, body, _ = render(
        "file_name costs $3 and other_file costs $4 today\n\n"
        "price \\$5 and x_1 then \\$6\n\n"
        "from $5 to $x_1$ at most\n\n"
        "a space on one side $a_b $ or $ c_d$, a digit behind $e_f$5 or $ g_h $5\n")
    assert "<p>file_name costs $3 and other_file costs $4 today</p>" in body
    assert "price $5 and x_1 then $6" in text_of(body).splitlines()
    assert r"<p>from $5 to \(x_1\) at most</p>" in body  # the amount does not use up the formula's dollar
    assert "<p>a space on one side $a_b $ or $ c_d$, a digit behind $e_f$5 or $ g_h $5</p>" in body


def test_inline_math_may_have_a_space_inside_both_dollars():
    # "$ \sigma^2 $" is how document converters write a formula
    _, body, _ = render(
        "효과 $ \\alpha_{i} * \\beta_{j} * F_{ST} $ 는 $ \\sigma^2 $ 이고 $x_1$ 이다.\n\n"
        "A converter writes $ \\mathrm { D } _ { S T } $, tabs count too: $\t\\mu_1\t$.\n\n"
        "`$ c_d $` and <span title=\"$ e_f $\">g</span>\n")
    assert r"<p>효과 \(\alpha_{i} * \beta_{j} * F_{ST}\) 는 \(\sigma^2\) 이고 \(x_1\) 이다.</p>" in body
    assert r"<p>A converter writes \(\mathrm { D } _ { S T }\), tabs count too: \(\mu_1\).</p>" in body
    assert "<code>$ c_d $</code>" in body and 'title="$ e_f $"' in body  # as typed where it is not math
    _, stash = md_view._protect_math("$ \\sigma^2 $")
    assert stash.math == [("$ \\sigma^2 $", r"\(\sigma^2\)")]
    # such a pair that does not look like math is still a pair: its closing
    # dollar does not open a formula with the next one
    _, body, _ = render("The $ p $-value ($ q _ { 1 } $) and $ n $ samples of size_class $ K $.\n")
    assert r"<p>The $ p $-value (\(q _ { 1 }\)) and $ n $ samples of size_class $ K $.</p>" in body


def test_escaped_dollars_cannot_pair_up_as_a_delimiter():
    # MathJax reads "$$ .. $$" in one run of text as a display formula, so every
    # escaped dollar has to sit in an element of its own
    _, body, toc = render("## Use \\$\\$ like this\n\nWrite \\$\\$ before and \\$\\$ after, as in $a_b$.\n")
    assert "$$" not in body and "$$" not in toc
    assert r"Write $$ before and $$ after, as in \(a_b\)." in text_of(body).splitlines()
    assert heading_ids(body) == ["use--like-this"] and "Use $$ like this" in text_of(toc)
    assert_harmless(body)


def test_an_escaped_dollar_stays_escaped_in_code():
    _, body, _ = render("`echo \\$HOME`\n\n    cost=\\$5\n\n<pre>\\$x_1 and \\$y_2</pre>\n")
    text = text_of(body)
    assert "echo \\$HOME" in text and "cost=\\$5" in text and "\\$x_1 and \\$y_2" in text


def test_text_that_looks_like_a_placeholder_is_not_replaced():
    page, body, _ = render("$x_1$ and the literal MJSTASHM0END and MJSTASHC0END stay\n")
    assert r"<p>\(x_1\) and the literal MJSTASHM0END and MJSTASHC0END stay</p>" in body


def test_a_heading_with_math_gets_a_readable_anchor():
    _, body, toc = render("## 둘째 제목 수식 $x_i^2$\n\n## Energy $E_0$\n")
    assert heading_ids(body) == ["둘째-제목-수식-x_i2", "energy-e_0"]
    assert r'<a href="#energy-e_0">Energy \(E_0\)</a>' in toc


def test_inequalities_inside_one_formula_are_kept():
    _, body, _ = render("$a_1 < b_2 > c_3$, $x_1 <sub>i</sub>$ and $1.38 \\times [10](#block-5-0)^{-6}$\n")
    assert r"\(a_1 &lt; b_2 &gt; c_3\)" in body
    assert r"\(x_1 i\)" in body                  # a tag inside math is still stripped
    assert r"\(1.38 \times 10^{-6}\)" in body    # and a cross-reference link reduced to its text


def test_inequalities_without_spaces_are_not_taken_for_tags():
    clean = md_view._clean_math_links
    for tex in ("x_1<y_1, z_2>0", "a_1<b, c>d_2", r"r_i<R,\ T>T_0", "a_1<b>c_2", "x<y z>w_1",
                r"\begin{cases}a_1 & x<x_0\\ b_1 & x>x_0\end{cases}", "a_1<b\n\\\\ c>d"):
        assert clean(tex) == tex
    for tex, cleaned in ((r"p_1 <a href='x'>link</a> q", "p_1 link q"),
                         ('x<SUB class="n">i</SUB>', "xi"), ("<b>x_1</b>", "x_1"),
                         ("<a href=#e1>x_1</a>", "x_1"), ('<a id="e1">x_1', "x_1"),
                         ("x_1<br>+y<br/>", "x_1+y"), ("x_1</span>", "x_1")):
        assert clean(tex) == cleaned
    _, body, _ = render("$x_1<y_1, z_2>0$\n\n$$a_1<b, c>d$$\n")
    assert r"\(x_1&lt;y_1, z_2&gt;0\)" in body and r"\[a_1&lt;b, c&gt;d\]" in body


def test_protect_math_loses_and_invents_nothing():
    text = "a $x_1$ b `$c_d$` e \\$5\n\n$$y^2$$\n"
    masked, stash = md_view._protect_math(text)
    assert "$x_1$" not in masked and "`$c_d$`" in masked and "$$" not in masked
    assert stash.math == [("$$y^2$$", r"\[y^2\]"), ("$x_1$", r"\(x_1\)")]
    assert stash.resolve(masked, False) == "a \\(x_1\\) b `$c_d$` e $5\n\n\\[y^2\\]\n"
    # whatever the input, putting back what was typed gives the input again
    pieces = ["$", "$$", "\\", "\\$", "`", "``", "```", "~~~", "\n", "\n\n", " ", "_", "^", "x", "1",
              "a_b", "<pre>", "</pre>", "    ", "#", "%", "[t](u)", "<b>", "\n```\n", "\n~~~\n"]
    rng = random.Random(4)
    for _ in range(3000):
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 30)))
        masked, stash = md_view._protect_math(text)
        assert stash.resolve(masked, True) == text, text


def test_a_code_span_does_not_reach_past_a_fenced_block():
    # a lone backtick before a fenced block and another one after it are two
    # characters, not a code span with the block inside
    _, body, _ = render(
        "Type a ` and $a_b$ like this:\n```\ncode $x_1$\n```\nthen a ` again with $c_d$.\n")
    text = text_of(body)
    assert "<pre>" in body and "```" not in text
    assert r"Type a ` and \(a_b\) like this:" in text and r"then a ` again with \(c_d\)." in text
    assert "code $x_1$" in text
    # and nothing that stands in for the block is left where it was
    source = "A formula $x_1 ``a\n```\nb\n```\nc`` y$ with code in it.\n"
    masked, stash = md_view._protect_math(source)
    assert stash.resolve(masked, True) == source
    page, _, _ = render(source)
    assert not re.search(r"[A-Z]{16}[CDM][a-j]*Z", page)


def test_no_stand_in_for_math_is_left_in_a_page():
    page, body, toc = render((FIXTURES / "math.md").read_text(encoding="utf-8"))
    assert not re.search(r"[A-Z]{16}[CDM][a-j]*Z", page)
    assert "MJSTASHM0END 는 그대로 둔다" in body
    assert body.count("\\(") == 5 and body.count("\\[") == 1 and toc.count("\\(") == 1


# --- the edit button ----------------------------------------------------------------

def edit_button(page):
    return re.search(r'<button[^>]*id="mdv-edit-btn"[^>]*>', page).group(0)


def test_the_edit_link_names_the_file_by_the_path_it_was_opened_with(tmp_path, monkeypatch):
    # A link stands in for a mapped drive letter: resolving either of them
    # gives another path, and the one behind a drive letter is refused.
    (tmp_path / "share").mkdir()
    (tmp_path / "share" / "메모 1.md").write_text("x", encoding="utf-8")
    drive = tmp_path / "drive"
    try:
        drive.symlink_to(tmp_path / "share", target_is_directory=True)
    except (OSError, NotImplementedError):        # no symlinks on this system
        return
    href = md_view._edit_href(drive / "메모 1.md")
    assert unquote(href) == f"mdedit:{drive / '메모 1.md'}"
    monkeypatch.chdir(tmp_path)
    assert unquote(md_view._edit_href(Path("a.md"))) == f"mdedit:{Path.cwd() / 'a.md'}"


def test_the_edit_button_is_off_for_files_the_handler_refuses(tmp_path):
    for name in ("a.md", "A.MarkDown", ".md"):
        href = md_view._edit_href(tmp_path / name)
        assert href.startswith("mdedit:"), name
        button = edit_button(md_view.render_html("x", name, "", href))
        assert html.escape(href) in button and "disabled" not in button
    for name in ("a.txt", "README", "a.md.bak", "a.mdown"):
        href = md_view._edit_href(tmp_path / name)
        assert href == "", name
        button = edit_button(md_view.render_html("x", name, "", href))
        assert " disabled" in button and ".markdown 파일에서만" in button


# --- what a document may bring along ---------------------------------------------

# Everything the sanitizer writes has one of these shapes; text between the
# tags never contains a raw "<" or ">".
_ATTRIBUTE = (r'(?:class|title|lang|alt|abbr|datetime|id|name|href|src|width|height|colspan|rowspan'
              r'|span|start|value|size|border|cellpadding|cellspacing|align|valign|style|dir|color'
              r'|type|scope|open|reversed)="[^"<>]*"')


# An inline style says at most how wide or high something is, what colour it
# has and how its text is aligned.
_DECLARATION = (r"(?:text-align: (?:left|right|center|justify)"
                r"|(?:width|height|max-width): (?:auto|0|[0-9]+(?:\.[0-9]+)?(?:px|%|em|rem|pt|cm|mm|in|vw|vh))"
                r"|(?:color|background-color): (?:[a-z]+|#[0-9a-f]+));")


def assert_harmless(markup):
    """The markup has only allowlisted tags and attributes, and safe addresses."""
    tag = "(?:" + "|".join(sorted(md_view._SAFE_TAGS, key=len, reverse=True)) + ")"
    assert re.fullmatch(
        rf'(?:[^<>]|<{tag}(?: {_ATTRIBUTE})*>|</{tag}>|<input type="checkbox" disabled(?: checked)?>)*',
        markup), markup
    for tag, name, value in re.findall(r'<(\w+)[^<>]* (href|src|style)="([^"]*)"', markup):
        value = html.unescape(value)
        address = re.sub(r"[\x00-\x20]", "", value).lower()
        if name == "style":
            assert re.fullmatch(rf"{_DECLARATION}(?: {_DECLARATION})*", value), markup
        elif name == "src":
            assert tag == "img", markup
            assert not address.startswith(("javascript:", "vbscript:", "mdedit:")), markup
            assert not address.startswith("data:") or address.startswith("data:image/"), markup
        else:
            assert tag == "a", markup
            assert not address.startswith(("javascript:", "vbscript:", "mdedit:", "data:")), markup


def test_nothing_that_runs_or_restyles_is_on_the_allowlist():
    assert not md_view._SAFE_TAGS & set(
        "script style iframe frame frameset object embed applet form button select textarea "
        "option link meta base title head body html main svg math template noscript video "
        "audio source track canvas dialog marquee".split())
    assert {"br", "sub", "sup", "span", "div", "details", "summary", "img", "table",
            "kbd", "mark"} <= md_view._SAFE_TAGS


def test_scripts_frames_and_styles_are_dropped_with_their_content():
    _, body, _ = render(
        "before\n\n<script>alert('s')</script>\n\n"
        "<iframe src=\"https://example.invalid/\">framed</iframe>\n\n"
        "<object data=\"x.swf\">object</object>\n\n<embed src=\"x.swf\">\n\n"
        "<style>.md-body{display:none}</style>\n\n"
        "<svg onload=\"alert(1)\"><script>alert('v')</script></svg>\n\n"
        "<math><mtext><script>alert('m')</script></mtext></math>\n\n"
        "<form action=\"https://example.invalid/\"><button>send</button></form>\n\nafter\n")
    assert_harmless(body)
    for gone in ("alert", "display:none", "framed", "<script", "<iframe", "<object", "<embed",
                 "<style", "<svg", "<math", "<form", "<button"):
        assert gone not in body, gone
    assert "<p>before</p>" in body and "<p>after</p>" in body
    assert "send" in body  # a tag that is merely not allowed keeps its text


def test_event_handlers_and_styles_that_restyle_are_dropped():
    _, body, _ = render(
        '<img src="a.png" onerror="alert(1)" ONLOAD=alert(2)>\n\n'
        '<div onclick="alert(3)" style="position:fixed;top:0">box</div>\n\n'
        '<details open ontoggle="alert(4)"><summary>s</summary>d</details>\n\n'
        '## Heading {: onclick="alert(5)" style="display:none" }\n\n'
        '![x](b.png){: onerror="alert(6)" }\n')
    assert_harmless(body)
    assert "alert" not in body and "position" not in body and "display" not in body
    assert '<img src="a.png">' in body and "<div>box</div>" in body
    assert '<details open=""><summary>s</summary>d</details>' in body
    assert '<h2 id="heading">Heading</h2>' in body
    assert '<img alt="x" src="b.png">' in body


def test_an_inline_style_keeps_size_colour_and_alignment_only():
    _, body, _ = render(
        '<img src="a.png" style="width:60px">\n\n'
        '<img src="b.png" style="WIDTH: 50% ; height:auto; max-width:30.5em">\n\n'
        '<span style="color:red; background-color:#FFEE00">coloured</span>\n\n'
        '<div style="position:fixed;top:0;width:10px;background:url(javascript:alert(1))">box</div>\n\n'
        '## Heading {: style="color:blue;display:none" }\n\n'
        "| a | b |\n|:--|--:|\n| 1 | 2 |\n")
    assert_harmless(body)
    for kept in ('<img src="a.png" style="width: 60px;">',
                 '<img src="b.png" style="width: 50%; height: auto; max-width: 30.5em;">',
                 '<span style="color: red; background-color: #ffee00;">coloured</span>',
                 '<div style="width: 10px;">box</div>',
                 '<h2 id="heading" style="color: blue;">Heading</h2>',
                 '<th style="text-align: left;">a</th>', '<td style="text-align: right;">2</td>'):
        assert kept in body, kept
    # a declaration of another kind, or with a value of another shape, is left out
    for value in ("", "position:fixed", "display:none", "font-size:200px", "float:right",
                  "width:60", "width:-5px", "width:1e9px", "width:999999px", "width:60px !important",
                  "width:calc(100% + 60px)", "width:expression(alert(1))", "width:60px /* x */",
                  "color:url(x)", "color:var(--bg)", "color:rgb(1,2,3)", "color:#12", "color:\xa0red",
                  "c\\6f lor:red", "color:r\\65 d", "bac\u212aground-color:red", "-moz-binding:url(x)",
                  "background:url(javascript:alert(1))", "background-image:url(x.png)", "x:'"):
        assert md_view._clean_attribute("div", "style", value) is None, value
    assert md_view._clean_attribute("div", "style", "top:0;; Color : Red ;x:';HEIGHT:3in") == "color: red; height: 3in;"


def test_links_and_images_cannot_carry_script_addresses():
    hrefs = ["javascript:alert(1)", "JaVaScRiPt:alert(1)", "  javascript:alert(1)",
             "java&#115;cript:alert(1)", "java&Tab;script:alert(1)", "java&#10;script:alert(1)",
             "javascript&colon;alert(1)", "&#x1;javascript:alert(1)", "vbscript:msgbox(1)",
             "data:text/html,<script>alert(1)</script>", "mdedit:C%3A%5Cnotes%5Cother.md"]
    md = "".join(f'<a href="{h}">link {i}</a>\n\n' for i, h in enumerate(hrefs))
    md += ("[md](javascript:alert(1))\n\n[ref][r]\n\n[r]: javascript:alert(2)\n\n"
           "![img](javascript:alert(3))\n\n<img src=\"data:text/html,x\" alt=\"d\">\n")
    _, body, _ = render(md)
    assert_harmless(body)
    assert "href" not in body and "src" not in body
    assert body.count("<a>") == len(hrefs) + 2 and "<a>link 10</a>" in body
    assert '<img alt="img">' in body and '<img alt="d">' in body


def test_ordinary_addresses_are_kept():
    _, body, _ = render(
        "[web](https://example.invalid/a?b=1&c=2) [mail](mailto:someone@example.invalid) "
        "[file](other.md) [anchor](#top) [drive](C:/notes/other.md)\n\n"
        "![rel](figures/a.png) ![web](https://example.invalid/b.png) ![drive](C:/figures/c.png)\n"
        '<img src="data:image/png;base64,iVBORw0KGgo=" alt="inline">\n')
    assert_harmless(body)
    for kept in ('href="https://example.invalid/a?b=1&amp;c=2"', 'href="mailto:someone@example.invalid"',
                 'href="other.md"', 'href="#top"', 'href="C:/notes/other.md"',
                 'src="figures/a.png"', 'src="https://example.invalid/b.png"',
                 'src="C:/figures/c.png"', 'src="data:image/png;base64,iVBORw0KGgo="'):
        assert kept in body, kept


def test_ordinary_formatting_survives():
    _, body, _ = render((FIXTURES / "formatting.md").read_text(encoding="utf-8"))
    assert_harmless(body)
    for kept in ("줄바꿈<br>다음 줄", "H<sub>2</sub>O", "x<sup>2</sup>", "<kbd>Ctrl</kbd>+<kbd>C</kbd>",
                 "<mark>형광펜</mark>", '<span class="note" title="풍선말">스팬</span>',
                 '<div align="center">가운데 정렬</div>',
                 "<details><summary>더 보기</summary>접힌 내용</details>",
                 '<img alt="옆 파일 그림" src="pic.svg" width="48">',
                 'alt="문서에 든 그림" width="24" height="24">',
                 'alt="크기를 준 그림" style="width: 60px;">',
                 '<span style="color: red; background-color: #ffee00;">색을 준 글씨</span>',
                 '<th style="text-align: left;">왼쪽</th>', '<td style="text-align: right;">나</td>',
                 '<sup id="fnref:1"><a class="footnote-ref" href="#fn:1">1</a></sup>',
                 '<li id="fn:1">', '<div class="codehilite"><pre><span></span><code>',
                 '<li class="task"><input type="checkbox" disabled checked> 끝낸 일</li>'):
        assert kept in body, kept


def test_angle_brackets_in_code_math_and_prose_stay_text():
    _, body, _ = render(
        "Inline `a < b && c > d` and `<script>x</script>`.\n\n"
        "    indented <b>code</b>\n\n"
        "```html\n<div onclick=\"x\">&amp;</div>\n```\n\n"
        "Math $a_1 < b_2$ and $c_3 > d_4$; prose 1 < 2 and 3 > 2, R&D, &lt;b&gt;.\n")
    assert_harmless(body)
    assert "<code>a &lt; b &amp;&amp; c &gt; d</code>" in body
    assert "<code>&lt;script&gt;x&lt;/script&gt;</code>" in body
    text = text_of(body)  # the code blocks are highlighted
    assert "indented <b>code</b>" in text and '<div onclick="x">&amp;</div>' in text
    assert r"\(a_1 &lt; b_2\)" in body and r"\(c_3 &gt; d_4\)" in body
    assert "prose 1 &lt; 2 and 3 &gt; 2, R&amp;D, &lt;b&gt;." in body


def test_a_document_cannot_close_or_imitate_the_viewers_own_elements():
    page, body, toc = render(
        "# mdv-zoom\n\n</main></div><div class=\"toolbar\">fake bar</div>\n\n"
        "<div id=\"mdv-toast\">x</div> <a name=\"mdv-edit-btn\">y</a> <span id=\"note-1\">z</span>\n")
    assert_harmless(body)
    assert page.count("</main>") == 1 and page.count('<main class="md-body">') == 1
    assert 'id="mdv-' not in body and 'name="mdv-' not in body and '<span id="note-1">z</span>' in body
    # the heading keeps a working anchor outside the names the viewer uses itself
    assert heading_ids(body) == ["section-mdv-zoom"] and 'href="#section-mdv-zoom"' in toc


def test_the_hostile_fixture_comes_out_harmless():
    _, body, toc = render((FIXTURES / "hostile.md").read_text(encoding="utf-8"))
    assert_harmless(body)
    assert_harmless(toc)
    # text that only looks like markup is still there to read
    text = text_of(body)
    assert "<img src=missing-w.png onerror=__pwn('inline-code')>" in text
    assert "<img src=missing-x.png onerror=__pwn('entities')>" in text
    assert "<script>__pwn('code-block')</script>" in text
    assert 'title="&lt;img src=missing-y.png onerror=__pwn(&#x27;entity-attribute&#x27;)&gt;"' in body


def test_sanitizer_output_keeps_its_shape_for_arbitrary_input():
    pieces = ["<", ">", "</", "/>", "<!--", "-->", "--!>", "<![CDATA[", "]]>", "<?", "?>", "<!",
              '"', "'", "=", " ", "\n", "\t", "\x00", "&", ";", "&lt;", "&#x6A;", "&colon;", "&Tab;",
              "script", "style", "img", "svg", "math", "a", "div", "p", "iframe", "textarea",
              "title", "template", "noscript", "xmp", "plaintext", "details", "input", "table",
              "td", "pre", "code", "mtext", "mglyph", "foreignObject", "onerror", "onclick",
              "href", "src", "style", "id", "class", "name", "type", "checkbox", "javascript:",
              "data:", "data:image/png", "mdedit:", "mdv-zoom", "text-align:left", "width:60px",
              "color:#f00", "position:fixed", "url(x)", "alert(1)", "x"]
    rng = random.Random(20240229)
    for _ in range(3000):
        markup = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 40)))
        assert_harmless(md_view._sanitize_html(markup))


def test_markup_the_parser_cannot_read_is_shown_as_text(monkeypatch):
    def broken(self, data):
        raise ValueError("unreadable")
    monkeypatch.setattr(md_view._Sanitizer, "feed", broken)
    assert md_view._sanitize_html('<img src=x onerror="alert(1)">') == (
        "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;")


def test_only_the_viewers_own_scripts_are_allowed_to_run():
    page, _, _ = render("# t\n\n$a_1$\n")
    policy = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', page).group(1)
    directives = dict(d.strip().split(" ", 1) for d in policy.split(";"))
    nonce = re.fullmatch(r"'nonce-([A-Za-z0-9_-]{16,})'", directives["script-src"]).group(1)
    assert directives["default-src"] == "'none'" and directives["form-action"] == "'none'"
    # the policy comes before anything a document could add, every script of the
    # page carries the nonce, and the toolbar no longer needs inline handlers
    assert page.index("Content-Security-Policy") < page.index("<base ")
    scripts = re.findall(r"<script\b([^>]*)>", page)
    assert len(scripts) == 3 and all(f'nonce="{nonce}"' in s for s in scripts)
    assert not re.search(r"\son\w+=", page.split("<script", 1)[0])
    other = re.search(r"'nonce-([^']*)'", render("# t\n")[0]).group(1)
    assert other != nonce


def test_tex_commands_that_set_attributes_only_show_their_content():
    # \mmlToken[href=..], \href, \class, \cssId, \style and \bbox would put links,
    # ids and styles of the author's choosing on the typeset formula
    config = md_view._MJ_CONFIG
    macros = config.split("macros:{", 1)[1].split("}}", 1)[0]
    for name in ("mmlToken", "href", "class", "cssId", "style", "bbox"):
        assert re.search(rf"\b{name}:\[", macros), name


def test_tex_packages_that_would_fetch_more_files_are_off():
    # only one MathJax file is bundled; a load that cannot succeed used to stop
    # typesetting for the whole page (the browser side is in native_smoke.js)
    assert "packages:{'[-]':['require','autoload']}" in md_view._MJ_CONFIG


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


# --- rendered copies in the temp folder -----------------------------------------

def test_old_rendered_pages_are_removed_at_start(tmp_path, monkeypatch):
    monkeypatch.setattr(md_view.webbrowser, "open", lambda url: None)
    monkeypatch.setattr(md_view.tempfile, "tempdir", str(tmp_path / "tmp"))
    src = tmp_path / "doc.md"
    src.write_text("# Title\n", encoding="utf-8")
    assert md_view.main([str(src)]) == 0          # first start: no folder yet
    out = tmp_path / "tmp" / "md-viewer"
    (own_page,) = [p.name for p in out.iterdir()]

    def put(name, days_old):
        path = out / name
        path.write_text("old", encoding="utf-8")
        stamp = time.time() - days_old * 86400
        os.utime(path, (stamp, stamp))

    put("0123456789ab.html", 10)       # a page of this viewer, long unused
    put("_message.html", 10)           # its error page
    put("fedcba987654.html", 1)        # opened yesterday
    put("notes.txt", 10)               # not this viewer's files
    put("keep-me.html", 10)
    put("0123456789abcdef.html", 10)
    (out / "aaaaaaaaaaaa.html").mkdir()
    stale = time.time() - 10 * 86400
    os.utime(out / "aaaaaaaaaaaa.html", (stale, stale))
    os.utime(out / own_page, (stale, stale))      # the document itself is written anew

    assert md_view.main([str(src)]) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted([
        own_page, "fedcba987654.html", "notes.txt", "keep-me.html",
        "0123456789abcdef.html", "aaaaaaaaaaaa.html"])
    assert (out / own_page).stat().st_mtime > time.time() - 60


def test_cleaning_up_follows_no_links_and_survives_a_missing_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(md_view.tempfile, "tempdir", str(tmp_path / "nowhere"))
    md_view._remove_old_pages()                   # no folder: nothing to do
    monkeypatch.setattr(md_view.tempfile, "tempdir", str(tmp_path))
    out = tmp_path / "md-viewer"
    out.mkdir()
    target = tmp_path / "elsewhere.html"
    target.write_text("someone else's file", encoding="utf-8")
    stale = time.time() - 10 * 86400
    os.utime(target, (stale, stale))
    try:
        (out / "0123456789ab.html").symlink_to(target)
    except (OSError, NotImplementedError):        # no symlinks on this system
        return
    md_view._remove_old_pages()
    assert target.read_text(encoding="utf-8") == "someone else's file"
    assert (out / "0123456789ab.html").is_symlink()


def test_the_folder_of_rendered_pages_is_private(tmp_path, monkeypatch):
    if os.name != "posix":                        # Windows has a temp folder per user
        return
    monkeypatch.setattr(md_view.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(md_view.webbrowser, "open", lambda *a, **k: True)
    src = tmp_path / "a.md"
    src.write_text("# A\n", encoding="utf-8")
    out = tmp_path / "md-viewer"
    for argv in ([str(src)], []):                 # a document, the message page
        out.mkdir(exist_ok=True)
        out.chmod(0o755)                          # as earlier versions left it
        md_view.main(argv)
        assert out.stat().st_mode & 0o777 == 0o700
        (page,) = out.iterdir()
        assert page.stat().st_mode & 0o777 == 0o600
        page.unlink()


def test_a_folder_of_someone_else_is_not_used_for_rendered_pages(tmp_path, monkeypatch):
    if os.name != "posix":
        pytest.skip("Windows has a temp folder per user")
    opened = []
    monkeypatch.setattr(md_view.webbrowser, "open", opened.append)
    src = tmp_path / "a.md"
    src.write_text("# A\n", encoding="utf-8")
    theirs = tmp_path / "theirs"
    theirs.mkdir()
    lstat = Path.lstat

    def lstat_of_their_folder(path):
        info = lstat(path)
        if path != tmp_path / "folder" / "md-viewer":
            return info
        return os.stat_result([*info[:4], os.getuid() + 1, *info[5:]])

    monkeypatch.setattr(Path, "lstat", lstat_of_their_folder)
    for kind, take_the_name in (
            ("folder", lambda path: path.mkdir()),
            ("link", lambda path: path.symlink_to(theirs, target_is_directory=True)),
            ("dangling", lambda path: path.symlink_to(tmp_path / "nowhere")),
            ("file", lambda path: path.write_text("x", encoding="utf-8"))):
        temp = tmp_path / kind
        temp.mkdir()
        monkeypatch.setattr(md_view.tempfile, "tempdir", str(temp))
        take_the_name(temp / "md-viewer")
        opened.clear()
        assert md_view.main([str(src)]) == 0
        assert md_view.main([]) == 2                  # finds the same folder again
        (spare,) = [p for p in temp.iterdir() if p.name != "md-viewer"]
        assert [url.rsplit("/", 2)[1] for url in opened] == [spare.name] * 2, kind
        assert spare.stat().st_mode & 0o777 == 0o700
        stale = time.time() - 10 * 86400
        for page in spare.iterdir():
            os.utime(page, (stale, stale))
        md_view._remove_old_pages()
        assert list(spare.iterdir()) == []
    assert list((tmp_path / "folder" / "md-viewer").iterdir()) == []
    assert list(theirs.iterdir()) == []


def test_a_link_in_place_of_a_rendered_page_is_not_followed(tmp_path, monkeypatch):
    if os.name != "posix":
        pytest.skip("Windows has a temp folder per user")
    monkeypatch.setattr(md_view.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(md_view.webbrowser, "open", lambda url: None)
    note = tmp_path / "note.txt"
    note.write_text("mine", encoding="utf-8")
    page = tmp_path / "md-viewer" / "_message.html"
    page.parent.mkdir()
    page.symlink_to(note)
    md_view.main([])
    assert note.read_text(encoding="utf-8") == "mine"
    assert not page.is_symlink() and "<!DOCTYPE html>" in page.read_text(encoding="utf-8")
