#!/usr/bin/env python3
"""Lightweight offline Markdown viewer.

Renders a single ``.md`` file to a self-contained HTML document and opens it
in the OS default browser. No network, no server: Markdown -> HTML is done
locally with python-markdown, everything (styles + scripts) is inlined, and
relative image links resolve against the source file's own folder.

Reading features (all client-side, no server):
  - table-of-contents sidebar (toggle)
  - dark / light theme toggle (defaults to OS theme)
  - copy button on code blocks
  - task-list checkboxes
  - click-to-zoom images
  - print / PDF friendly layout

Editing: a "✎ 편집" button opens the file in an external editor via the
``mdedit:`` custom protocol (handled by md_edit.exe). The viewer itself stays
read-only — no in-browser editor, no save server.

Usage: pyw md_view.py path\\to\\file.md
"""

from __future__ import annotations

import hashlib
import html
import locale
import os
import secrets
import stat
import string
import sys
import tempfile
import time
import unicodedata
import webbrowser
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

try:
    import markdown
except ImportError:  # pragma: no cover
    markdown = None  # type: ignore[assignment]


PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<base href="{base_href}">
<title>{title}</title>
<style>{css}{hl_css}</style>
</head>
<body class="{body_class}">
<div class="toolbar">
  <span class="tb-file">{title}</span>
  <span class="tb-spacer"></span>
  <button class="tb-btn" type="button" id="mdv-toc-btn" title="목차 보이기/숨기기">목차</button>
  <button class="tb-btn" type="button" id="mdv-edit-btn" data-edit="{edit_href}" {edit_state}>✎ 편집</button>
  <button class="tb-btn" type="button" id="mdv-theme-btn" title="라이트/다크 전환">◑ 테마</button>
</div>
<div class="layout">
  <aside class="toc-col">{toc}</aside>
  <main class="md-body">
{body}
  </main>
</div>
<div id="mdv-zoom" class="zoom-overlay"><img alt=""></div>
<script nonce="{nonce}">{script}</script>
{math}
</body>
</html>
"""

CSS = """
:root {
  --bg:#ffffff; --fg:#1f2328; --muted:#59636e; --border:#d1d9e0;
  --code-bg:#f6f8fa; --link:#0969da; --quote-fg:#59636e; --quote-bar:#d1d9e0;
  --table-stripe:#f6f8fa; --bar-bg:#f6f8faf2; --btn-bg:#ffffff; --btn-hover:#eef1f4;
}
@media (prefers-color-scheme: dark) {
  html:not([data-theme="light"]) {
    --bg:#0d1117; --fg:#e6edf3; --muted:#9198a1; --border:#30363d;
    --code-bg:#161b22; --link:#4493f8; --quote-fg:#9198a1; --quote-bar:#3d444d;
    --table-stripe:#161b22; --bar-bg:#161b22f2; --btn-bg:#21262d; --btn-hover:#30363d;
  }
}
html[data-theme="dark"] {
  --bg:#0d1117; --fg:#e6edf3; --muted:#9198a1; --border:#30363d;
  --code-bg:#161b22; --link:#4493f8; --quote-fg:#9198a1; --quote-bar:#3d444d;
  --table-stripe:#161b22; --bar-bg:#161b22f2; --btn-bg:#21262d; --btn-hover:#30363d;
}
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
  font-family:-apple-system,"Segoe UI","Malgun Gothic","Apple SD Gothic Neo",Helvetica,Arial,sans-serif;
  font-size:16px; line-height:1.7; }
.toolbar { position:sticky; top:0; z-index:20; display:flex; align-items:center; gap:8px;
  padding:8px 16px; background:var(--bar-bg); backdrop-filter:blur(6px);
  border-bottom:1px solid var(--border); }
.tb-file { font:12px ui-monospace,"Cascadia Code",Consolas,monospace; color:var(--muted);
  overflow:hidden; text-overflow:ellipsis; white-space:nowrap; max-width:50%; }
.tb-spacer { flex:1; }
.tb-btn { font-size:13px; color:var(--fg); background:var(--btn-bg); border:1px solid var(--border);
  border-radius:6px; padding:4px 10px; cursor:pointer; text-decoration:none; line-height:1.4; }
.tb-btn:hover { background:var(--btn-hover); }
.tb-btn:disabled { opacity:.5; cursor:default; }
.layout { display:flex; gap:24px; max-width:1140px; margin:0 auto; padding:0 24px; align-items:flex-start; }
.toc-col { position:sticky; top:53px; flex:0 0 240px; max-height:calc(100vh - 70px);
  overflow:auto; padding:24px 0 40px; font-size:13.5px; }
.toc-col .toc > ul { margin:0; padding-left:0; list-style:none; }
.toc-col ul { list-style:none; padding-left:14px; margin:.2em 0; }
.toc-col li { margin:.18em 0; }
.toc-col a { color:var(--muted); text-decoration:none; display:block; padding:2px 6px;
  border-radius:5px; border-left:2px solid transparent; }
.toc-col a:hover { color:var(--fg); background:var(--code-bg); }
.md-body { flex:1 1 auto; min-width:0; max-width:820px; padding:36px 0 96px; }
body.toc-hidden .toc-col, body.no-toc .toc-col { display:none; }
@media (max-width:900px){ .toc-col { display:none; } }
h1,h2,h3,h4,h5,h6 { font-weight:600; line-height:1.3; margin:1.6em 0 .6em; scroll-margin-top:64px; }
h1 { font-size:1.9em; padding-bottom:.3em; border-bottom:1px solid var(--border); margin-top:0; }
h2 { font-size:1.5em; padding-bottom:.3em; border-bottom:1px solid var(--border); }
h3 { font-size:1.25em; } h4 { font-size:1.05em; } h5,h6 { font-size:.95em; color:var(--muted); }
p,ul,ol,blockquote,table,pre { margin:0 0 1em; }
a { color:var(--link); text-decoration:none; } a:hover { text-decoration:underline; }
ul,ol { padding-left:1.6em; } li { margin:.25em 0; }
li.task { list-style:none; margin-left:-1.2em; } li.task input { margin-right:.5em; }
code { font-family:ui-monospace,"Cascadia Code",Consolas,monospace; font-size:85%;
  background:var(--code-bg); padding:.2em .4em; border-radius:6px; }
pre { position:relative; background:var(--code-bg); padding:14px 16px; border-radius:8px;
  overflow-x:auto; border:1px solid var(--border); }
pre code { background:none; padding:0; font-size:88%; }
.copy-btn { position:absolute; top:8px; right:8px; font-size:11px; color:var(--muted);
  background:var(--btn-bg); border:1px solid var(--border); border-radius:5px;
  padding:2px 8px; cursor:pointer; opacity:0; transition:opacity .12s; }
pre:hover .copy-btn { opacity:1; }
blockquote { margin-left:0; padding:.2em 1em; color:var(--quote-fg); border-left:4px solid var(--quote-bar); }
hr { border:none; border-top:1px solid var(--border); margin:2em 0; }
table { border-collapse:collapse; width:100%; display:block; overflow-x:auto; }
th,td { border:1px solid var(--border); padding:6px 13px; } tr:nth-child(2n){ background:var(--table-stripe); }
img { max-width:100%; }
.codehilite { background:var(--code-bg); border-radius:8px; }
.codehilite pre { margin:0; border:1px solid var(--border); border-radius:8px; }
.zoom-overlay { display:none; position:fixed; inset:0; z-index:50; background:rgba(0,0,0,.8);
  align-items:center; justify-content:center; cursor:zoom-out; padding:24px; }
.zoom-overlay img { max-width:96vw; max-height:96vh; border-radius:8px; }
@media print {
  .toolbar,.toc-col,.copy-btn { display:none !important; }
  .layout { display:block; padding:0; max-width:none; } .md-body { max-width:none; padding:0; }
  a { color:inherit; }
}
#mdv-toast { display:none; position:fixed; left:50%; bottom:22px; transform:translateX(-50%);
  z-index:60; background:var(--btn-bg); color:var(--fg); border:1px solid var(--border);
  border-radius:10px; padding:12px 16px; max-width:90vw; font-size:13px; line-height:1.55;
  box-shadow:0 6px 22px rgba(0,0,0,.20); }
#mdv-toast code { font-size:12px; background:var(--code-bg); padding:.1em .35em; border-radius:5px; }
#mdv-toast button { margin-left:6px; font-size:12px; border:1px solid var(--border);
  border-radius:5px; background:var(--btn-bg); color:var(--fg); padding:2px 9px; cursor:pointer; }
#mdv-toast button:hover { background:var(--btn-hover); }
"""

SCRIPT = """
(function(){
  var root=document.documentElement;
  try{var t=localStorage.getItem('mdv-theme'); if(t) root.setAttribute('data-theme',t);}catch(e){}
  window.mdvToggleTheme=function(){
    var cur=root.getAttribute('data-theme');
    var dark=window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches;
    var next=cur==='dark'?'light':(cur==='light'?'dark':(dark?'light':'dark'));
    root.setAttribute('data-theme',next);
    try{localStorage.setItem('mdv-theme',next);}catch(e){}
  };
  window.mdvToggleToc=function(){document.body.classList.toggle('toc-hidden');};
  window.mdvEdit=function(){
    var btn=document.getElementById('mdv-edit-btn'); var url=btn.getAttribute('data-edit');
    var blurred=false, on=function(){blurred=true;};
    window.addEventListener('blur',on,{once:true});
    try{ window.location.href=url; }catch(e){}
    setTimeout(function(){
      window.removeEventListener('blur',on);
      if(!blurred){ var p; try{p=decodeURIComponent(url.slice(url.indexOf(':')+1));}catch(e){p=url;} mdvToast(p); }
    },1400);
  };
  document.getElementById('mdv-toc-btn').addEventListener('click',window.mdvToggleToc);
  document.getElementById('mdv-edit-btn').addEventListener('click',window.mdvEdit);
  document.getElementById('mdv-theme-btn').addEventListener('click',window.mdvToggleTheme);
  function mdvToast(path){
    var t=document.getElementById('mdv-toast');
    if(!t){ t=document.createElement('div'); t.id='mdv-toast'; document.body.appendChild(t); }
    t.innerHTML='편집기가 안 열렸나요? 처음이라면 <b>브라우저를 완전히 닫았다 다시 열고</b> 눌러보세요 '+
      '(뜨는 "열기?" 창은 허용).<br><span style="opacity:.85">파일: <code>'+
      path.replace(/&/g,'&amp;').replace(/</g,'&lt;')+'</code></span>'+
      '<button type="button" id="mdv-toast-copy">경로 복사</button>'+
      '<button type="button" id="mdv-toast-x">닫기</button>';
    t.style.display='block';
    document.getElementById('mdv-toast-copy').onclick=function(){copy(path,this);};
    document.getElementById('mdv-toast-x').onclick=function(){t.style.display='none';};
    clearTimeout(window.__mdvT); window.__mdvT=setTimeout(function(){t.style.display='none';},9000);
  }
  function copy(txt,btn){
    function done(){var o=btn.textContent;btn.textContent='복사됨';setTimeout(function(){btn.textContent=o;},1200);}
    if(navigator.clipboard&&navigator.clipboard.writeText){
      navigator.clipboard.writeText(txt).then(done,function(){fallback(txt);done();});
    } else { fallback(txt); done(); }
  }
  function fallback(txt){var ta=document.createElement('textarea');ta.value=txt;
    ta.style.position='fixed';ta.style.opacity='0';document.body.appendChild(ta);ta.select();
    try{document.execCommand('copy');}catch(e){}document.body.removeChild(ta);}
  document.querySelectorAll('pre').forEach(function(pre){
    var code=pre.querySelector('code'); var txt=(code?code.innerText:pre.innerText);
    var b=document.createElement('button'); b.className='copy-btn'; b.type='button'; b.textContent='복사';
    b.onclick=function(){copy(txt,b);}; pre.appendChild(b);
  });
  var ov=document.getElementById('mdv-zoom'); var ovi=ov?ov.querySelector('img'):null;
  document.querySelectorAll('.md-body img').forEach(function(img){
    img.style.cursor='zoom-in';
    img.onclick=function(){ if(ovi){ovi.src=img.currentSrc||img.src; ov.style.display='flex';} };
  });
  if(ov) ov.onclick=function(){ov.style.display='none';};
  // In-page anchor links (TOC sidebar, [x](#section)). Because the page sets
  // <base href> for relative images, a bare "#id" would otherwise resolve
  // against the source folder and navigate to its directory listing. Never
  // follow such a link natively, even when it points at nothing: scroll
  // within the document instead.
  document.querySelectorAll('a[href^="#"]').forEach(function(a){
    a.addEventListener('click',function(e){
      e.preventDefault();
      var raw=a.getAttribute('href').slice(1);
      if(!raw){ window.scrollTo({top:0,behavior:'smooth'}); return; }
      var id; try{id=decodeURIComponent(raw);}catch(_){id=raw;}
      var el=document.getElementById(id)||document.getElementById(raw)||document.getElementsByName(id)[0];
      if(el) el.scrollIntoView({behavior:'smooth',block:'start'});
    });
  });
})();
"""

import re

# "- [ ] item". In a loose list (blank lines between the items) Markdown wraps
# each item in a paragraph, so the marker comes after "<li>\n<p>".
_TASK_RE = re.compile(r"<li>(\s*<p>)?\s*\[([ xX])\]\s+")


def _apply_task_lists(body: str) -> str:
    def repl(m: "re.Match[str]") -> str:
        checked = " checked" if m.group(2).lower() == "x" else ""
        return (f'<li class="task">{m.group(1) or ""}'
                f'<input type="checkbox" disabled{checked}> ')
    return _TASK_RE.sub(repl, body)


# --- HTML sanitizer -----------------------------------------------------------
# A document must not be able to run code in the viewer, and Markdown lets its
# author write any HTML. So the rendered HTML is rebuilt from an allowlist:
# only the tags and attributes named here come out, every text and attribute
# value is escaped again, and no piece of the input is passed through as it
# came. What the parser below makes of malformed markup therefore decides at
# most what is shown, never what can run.
_SAFE_TAGS = frozenset(
    "a abbr b bdi bdo blockquote br caption center cite code col colgroup dd "
    "del details dfn div dl dt em figcaption figure font h1 h2 h3 h4 h5 h6 hr "
    "i img input ins kbd li mark ol p pre q rp rt ruby s samp small span strike "
    "strong sub summary sup table tbody td tfoot th thead time tr tt u ul var "
    "wbr".split())
_VOID_TAGS = frozenset("br col hr img input wbr".split())
# Dropped together with everything inside them (not text meant for reading).
_DROP_WITH_CONTENT = frozenset(
    "script style template title textarea xmp iframe noembed noframes noscript "
    "plaintext svg math".split())
_NESTING_DROPS = frozenset("svg math template".split())
# A browser leaves <svg>/<math> again at these tags, so an unclosed "<svg>" in
# running text must not swallow the rest of the document here either.
_FOREIGN_BREAKOUT = frozenset(
    "b big blockquote br center code dd div dl dt em h1 h2 h3 h4 h5 h6 hr i img "
    "li ol p pre ruby s small span strong strike sub sup table tt u ul "
    "var".split())
# Addresses a link may not have: they run script in the page, or (mdedit:)
# belong to the viewer's own edit button.
_BLOCKED_LINK_SCHEMES = frozenset("javascript vbscript data mdedit".split())
_IMAGE_SCHEMES = frozenset(("", "http", "https", "file"))
_URL_SCHEME_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+.\-]*(?=:)")
_URL_IGNORED_RE = re.compile(r"[\t\n\r]")
_URL_LEADING = "".join(map(chr, range(0x21)))
_DATA_IMAGE_RE = re.compile(r"data:image/[a-z0-9.+\-]+[;,]", re.I)
_NUMBER_RE = re.compile(r"[+-]?[0-9]{1,5}%?")
_COLOR_RE = re.compile(r"#?[0-9a-zA-Z]{1,24}")
# What an inline style may say: how wide or high an element is (the way
# pictures are sized in Markdown), its colours, and the alignment that Markdown
# tables use, each with a value of the plain shape given here. A declaration of
# any other kind or shape (position, url(..), var(..), !important ...) is left
# out.
_STYLE_DECLARATION_RE = re.compile(r"""[ \t\n\r\f]*(?:
      (text-align)             [ \t\n\r\f]*:[ \t\n\r\f]* (left|right|center|justify)
    | (width|height|max-width) [ \t\n\r\f]*:[ \t\n\r\f]*
      (auto|0|[0-9]{1,5}(?:\.[0-9]{1,3})?(?:px|%|em|rem|pt|cm|mm|in|vw|vh))
    | (color|background-color) [ \t\n\r\f]*:[ \t\n\r\f]* ([a-z]{3,24}|\#[0-9a-f]{3,8})
    )[ \t\n\r\f]*""", re.I | re.A | re.X)
_ALIGN_VALUES = frozenset(
    "left right center justify top middle bottom baseline".split())
_TEXT_ATTRS = frozenset("class title lang alt abbr datetime".split())
_NUMBER_ATTRS = frozenset(
    "width height colspan rowspan span start value size border cellpadding "
    "cellspacing".split())
_RESERVED_ID_PREFIX = "mdv-"  # ids of the viewer's own toolbar and overlays
# Text in these is shown as it was typed; math is not typeset there.
_VERBATIM_TAGS = frozenset("pre code kbd samp tt".split())


def _url_scheme(url: str) -> str:
    """Scheme of a URL as a browser reads it, lower-case ("" when relative).

    Browsers skip control characters and spaces in front of a URL and tabs and
    line breaks anywhere in it, so ``" java\\tscript:"`` is ``javascript:``.
    """
    m = _URL_SCHEME_RE.match(_URL_IGNORED_RE.sub("", url).lstrip(_URL_LEADING))
    return m.group(0).lower() if m else ""


def _safe_link(url: str) -> bool:
    return _url_scheme(url) not in _BLOCKED_LINK_SCHEMES


def _safe_image(url: str) -> bool:
    scheme = _url_scheme(url)
    if scheme == "data":
        return bool(_DATA_IMAGE_RE.match(
            _URL_IGNORED_RE.sub("", url).lstrip(_URL_LEADING)))
    # one letter is a Windows drive ("C:/figures/a.png"), not a scheme
    return scheme in _IMAGE_SCHEMES or len(scheme) == 1


def _clean_style(value: str):
    """The declarations of an inline style that may stay, or None."""
    kept = []
    for declaration in value.split(";"):
        m = _STYLE_DECLARATION_RE.fullmatch(declaration)
        if m:  # the two groups of the alternative that matched: name and value
            kept.append(f"{m.group(m.lastindex - 1).lower()}: {m.group(m.lastindex).lower()};")
    return " ".join(kept) or None


def _clean_attribute(tag: str, name: str, value: str):
    """Value to keep for one attribute of an allowed tag, or None to drop it."""
    if name in _TEXT_ATTRS:
        return value
    if name == "id" or (name == "name" and tag == "a"):
        ok = value and not value.lower().startswith(_RESERVED_ID_PREFIX)
        return value if ok else None
    if name == "href" and tag == "a":
        return value if _safe_link(value) else None
    if name == "src" and tag == "img":
        return value if _safe_image(value) else None
    if name in _NUMBER_ATTRS:
        return value if _NUMBER_RE.fullmatch(value) else None
    if name in ("align", "valign"):
        return value.lower() if value.lower() in _ALIGN_VALUES else None
    if name == "style":
        return _clean_style(value)
    if name == "dir":
        return value.lower() if value.lower() in ("ltr", "rtl", "auto") else None
    if name == "color" and tag == "font":
        return value if _COLOR_RE.fullmatch(value) else None
    if name == "type" and tag == "ol":
        return value if value in ("1", "a", "A", "i", "I") else None
    if name == "scope" and tag == "th":
        return value.lower() if value.lower() in ("row", "col", "rowgroup", "colgroup") else None
    if (name, tag) in (("open", "details"), ("reversed", "ol")):
        return ""
    return None


class _Sanitizer(HTMLParser):
    def __init__(self, math=None) -> None:
        super().__init__(convert_charrefs=True)
        self.math = math            # a _MathStash: puts the math back
        self.out: list[str] = []
        self.open: list[str] = []   # allowed elements not closed yet
        self.skipping = ""          # dropped element we are inside of
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if self.skipping:
            if tag == self.skipping and tag in _NESTING_DROPS:
                self.skip_depth += 1
                return
            if not (self.skipping in ("svg", "math") and tag in _FOREIGN_BREAKOUT):
                return
            self.skipping = ""
        if tag in _DROP_WITH_CONTENT:
            self.skipping, self.skip_depth = tag, 1
            return
        if tag not in _SAFE_TAGS:
            return
        seen = {}
        for name, value in attrs:   # like a browser, the first one counts
            seen.setdefault(name, "" if value is None else value)
        if tag == "input":          # only the checkbox of a task list item
            if seen.get("type", "").lower() == "checkbox":
                checked = " checked" if "checked" in seen else ""
                self.out.append(f'<input type="checkbox" disabled{checked}>')
            return
        parts = [tag]
        for name, value in seen.items():
            if self.math:           # an attribute holds what was typed
                value = self.math.resolve(value, True)
            kept = _clean_attribute(tag, name, value)
            if kept is not None:
                parts.append(f'{name}="{html.escape(kept, quote=True)}"')
        self.out.append("<" + " ".join(parts) + ">")
        if tag not in _VOID_TAGS:
            self.open.append(tag)

    def handle_endtag(self, tag):
        if self.skipping:
            if tag == self.skipping:
                self.skip_depth -= 1
                if self.skip_depth <= 0:
                    self.skipping = ""
                return
            if not (self.skipping in ("svg", "math")
                    and (tag in ("p", "br") or tag in self.open)):
                return
            self.skipping = ""
        if tag in self.open:        # an end tag that closes nothing is dropped
            while True:
                closed = self.open.pop()
                self.out.append(f"</{closed}>")
                if closed == tag:
                    break

    def handle_data(self, data):
        if self.skipping:
            return
        if self.math is None:
            self.out.append(html.escape(data, quote=False))
        elif _VERBATIM_TAGS.isdisjoint(self.open):
            self.out.append(self.math.markup(data))
        else:
            self.out.append(html.escape(self.math.resolve(data, True), quote=False))

    def result(self) -> str:
        while self.open:            # the body cannot leave its container
            self.out.append(f"</{self.open.pop()}>")
        return "".join(self.out)


def _sanitize_html(html_text: str, math=None) -> str:
    """Rebuild rendered HTML from the allowlist above.

    ``math`` (a :class:`_MathStash`) puts the math back that was lifted out
    before Markdown ran. That happens here because only here is it known
    where a piece of text ended up: in running text it becomes a formula for
    MathJax, in code and in attribute values it stays as it was typed.
    """
    parser = _Sanitizer(math)
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:  # a parser failure must not open a hole
        return html.escape(math.resolve(html_text, True) if math else html_text)
    return parser.result()


# --- heading anchors ----------------------------------------------------------
def _slug(text: str) -> str:
    """Anchor for a heading, built the way GitHub builds it.

    Lower-case the text, drop everything that is not a letter, mark, digit,
    underscore, hyphen or space, then turn each space into a hyphen. Letters
    of every script are kept, so ``## 둘째 제목`` is reachable as
    ``#둘째-제목`` (python-markdown's default slugify drops non-ASCII text and
    leaves ``_1``).
    """
    kept = []
    for ch in text.strip().lower():
        cat = unicodedata.category(ch)
        if ch in "- " or cat[0] in "LMN" or cat == "Pc":
            kept.append(ch)
    return "".join(kept).replace(" ", "-")


def _make_slugify(as_written=None):
    """Slugify callback for the ``toc`` extension (one per document).

    Repeated headings get ``-1``, ``-2`` ... appended, again like GitHub.
    ``as_written`` turns the stand-ins for math in a heading back into what
    was typed, so that ``## Energy $E_0$`` is reachable as ``#energy-e_0``.
    """
    seen: dict[str, int] = {}

    def slugify(value: str, separator: str = "-") -> str:
        if as_written:
            value = as_written(value)
        base = _slug(value) or "section"
        if base.startswith(_RESERVED_ID_PREFIX):  # the viewer's own ids
            base = "section-" + base
        slug = base
        while slug in seen:
            seen[base] += 1
            slug = f"{base}-{seen[base]}"
        seen[slug] = 0
        return slug

    return slugify


# --- LaTeX math protection (so Markdown doesn't mangle $...$ before MathJax) -
# A fenced block (any fence length, closed by the same fence, also indented)
# and an inline code span (any number of backticks, within one paragraph).
_MJ_FENCE = re.compile(
    r"^[ \t]*(`{3,}(?!`)|~{3,}(?!~))[^\n]*\n(?s:.*?)^[ \t]*\1[ \t]*$", re.M)
_MJ_ICODE = re.compile(
    r"(?<![\\`])(`+)(?!`)((?:(?!\n[ \t]*\n).)+?)(?<!`)\1(?!`)", re.S)
# "\$" is a dollar sign, not a delimiter (the backslash itself not escaped).
_MJ_ESCAPED_DOLLAR = re.compile(r"(?<!\\)((?:\\\\)*)\\\$")
_MJ_DISPLAY = re.compile(r"\$\$(.+?)\$\$", re.S)
# Inline math has no space just inside the dollars, or one inside both (the
# "$ \sigma^2 $" that document converters write), and no digit right after
# the closing one: "$x_1$" is math, "$3 for a_b and $4" is not. A space
# inside one dollar only is the mark of such an amount.
_MJ_INLINE = re.compile(
    r"\$((?!\s)[^\$\n]+?(?<!\s)|(?=\s)[^\$\n]+?(?<=\s))\$(?!\d)")
# Corpus markdown sometimes embeds cross-reference links / HTML inside math,
# e.g. ``$1.38 \times [10](#block-5-0)^{-6}$`` (the ``#`` then crashes TeX with
# "macro parameter character #"). Strip those, escape any stray #/%, and only
# treat a span as math when it actually looks like math (so prose accidentally
# wrapped in stray ``$`` is left alone instead of italicised).
_MJ_MDLINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# "x<y, z>0" is an inequality, not a tag: see _clean_math_links.
_MJ_HTMLTAG = re.compile(
    r"""<(/?)([a-zA-Z][a-zA-Z0-9:-]*)"""
    r"""((?:\s+[^\s"'<>/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*)\s*/?>""")
# These have no closing tag to tell them by, so "a<br>c" always loses its middle.
_MJ_VOID_TAGS = {"br", "hr", "img", "wbr"}
_MJ_HASH = re.compile(r"(?<!\\)#")
_MJ_PCT = re.compile(r"(?<!\\)%")
_TO_LETTERS = str.maketrans("0123456789", "abcdefghij")
_FROM_LETTERS = str.maketrans("abcdefghij", "0123456789")


def _clean_math_links(s: str) -> str:
    s = _MJ_MDLINK.sub(r"\1", s)
    closed = {m.group(2).lower() for m in _MJ_HTMLTAG.finditer(s) if m.group(1)}

    def drop_tag(m: "re.Match[str]") -> str:
        # What looks like an opening tag may be "a<b>c": it takes a closing
        # tag or a quoted attribute to tell (or a tag that has no end).
        name = m.group(2).lower()
        is_tag = (m.group(1) or name in closed or name in _MJ_VOID_TAGS
                  or '"' in m.group(3) or "'" in m.group(3))
        return "" if is_tag else m.group(0)

    return _MJ_HTMLTAG.sub(drop_tag, s)


def _looks_math(s: str) -> bool:
    return "\\" in s or "^" in s or "_" in s


def _finalize_math(s: str) -> str:
    return _MJ_PCT.sub(r"\\%", _MJ_HASH.sub(r"\\#", s)).strip()


class _MathStash:
    """The math lifted out of one document and the tokens standing in for it.

    A token is a run of letters, so that Markdown, the code highlighter and
    the heading slugs leave it in one piece, and it starts with a random
    prefix that does not occur in the document, so that no text of the
    document can be mistaken for one.
    """

    def __init__(self, text: str) -> None:
        while True:
            prefix = "".join(secrets.choice(string.ascii_uppercase) for _ in range(16))
            if prefix not in text:
                break
        self._prefix = prefix
        self._token = re.compile(prefix + "([CDM])([a-j]*)Z")
        self.code: list[str] = []               # masked code, as written
        self.math: list[tuple[str, str]] = []   # (as written, for MathJax)

    def token(self, kind: str, index: int = 0) -> str:
        """Stand-in for code ("C"), an escaped dollar ("D") or math ("M")."""
        return f"{self._prefix}{kind}{str(index).translate(_TO_LETTERS)}Z"

    def resolve(self, text: str, as_written: bool) -> str:
        """Put back what the tokens in ``text`` stand for.

        ``as_written`` gives the characters of the source (for code, attribute
        values and slugs); otherwise math comes back in the ``\\(..\\)`` form
        that MathJax typesets and an escaped dollar as a plain ``$``.
        """
        def put(m: "re.Match[str]") -> str:
            kind, index = m.group(1), int(m.group(2).translate(_FROM_LETTERS) or 0)
            if kind == "D":
                return "\\$" if as_written else "$"
            if kind == "C":
                return self.code[index]
            return self.math[index][0 if as_written else 1]

        return self._token.sub(put, text)

    def markup(self, text: str) -> str:
        """``text`` as HTML for running text.

        Like ``resolve(text, False)``, escaped, but an escaped dollar gets an
        element of its own: MathJax looks for delimiters within one run of
        text, so two escaped dollars in a row are not a ``$$`` delimiter.
        """
        out, last = [], 0
        for m in self._token.finditer(text):
            out.append(html.escape(text[last:m.start()], quote=False))
            out.append("<span>$</span>" if m.group(1) == "D" else
                       html.escape(self.resolve(m.group(0), False), quote=False))
            last = m.end()
        out.append(html.escape(text[last:], quote=False))
        return "".join(out)

    def unmask_code(self, text: str) -> str:
        """Put the masked code back and leave the other tokens in place."""
        return self._token.sub(
            lambda m: self.resolve(m.group(0), True) if m.group(1) == "C" else m.group(0), text)


def _protect_math(text: str) -> tuple[str, _MathStash]:
    """Lift math spans out of the text before Markdown runs.

    Code (fenced + inline) is masked first so a ``$`` inside code is left
    alone, and ``\\$`` is taken as a literal dollar. ``$$..$$`` / ``$..$``
    become opaque tokens that survive Markdown unchanged; the sanitizer puts
    them back afterwards (:meth:`_MathStash.resolve`). Code that cannot be
    recognised here (an indented block, raw ``<pre>``) is handled there too:
    a token that ends up in code or in an attribute value turns back into
    what was typed.
    """
    stash = _MathStash(text)

    def mask_code(m: "re.Match[str]") -> str:
        stash.code.append(m.group(0))
        return stash.token("C", len(stash.code) - 1)

    def take(m: "re.Match[str]", opening: str, closing: str) -> str:
        inner = _clean_math_links(stash.resolve(m.group(1), True))
        if not _looks_math(inner):
            return m.group(0)
        stash.math.append((stash.resolve(m.group(0), True),
                           opening + _finalize_math(inner) + closing))
        return stash.token("M", len(stash.math) - 1)

    # A fenced block ends the paragraph before it, so a code span is looked
    # for on either side of it and never across it.
    pieces, last = [], 0
    for fence in _MJ_FENCE.finditer(text):
        pieces += [_MJ_ICODE.sub(mask_code, text[last:fence.start()]), mask_code(fence)]
        last = fence.end()
    masked = "".join(pieces) + _MJ_ICODE.sub(mask_code, text[last:])
    masked = _MJ_ESCAPED_DOLLAR.sub(lambda m: m.group(1) + stash.token("D"), masked)
    masked = _MJ_DISPLAY.sub(lambda m: take(m, "\\[", "\\]"), masked)
    masked = _MJ_INLINE.sub(lambda m: take(m, "\\(", "\\)"), masked)
    return stash.unmask_code(masked), stash


def _build_highlight_css() -> str:
    try:
        from pygments.formatters import HtmlFormatter
    except ImportError:
        return ""
    light = HtmlFormatter(style="default").get_style_defs(".codehilite")
    try:
        dfmt = HtmlFormatter(style="github-dark")
    except Exception:
        dfmt = HtmlFormatter(style="monokai")
    dark_media = dfmt.get_style_defs('html:not([data-theme="light"]) .codehilite')
    dark_forced = dfmt.get_style_defs('html[data-theme="dark"] .codehilite')
    # Pygments' default style draws a red box around "Error" tokens
    # (.err { border:1px solid #F00 }). When a code fence contains text the
    # lexer can't tokenize (e.g. Korean inside a code block), every such
    # char gets that red border. Harmless but ugly — neutralize it.
    err_fix = (
        ".codehilite .err { border: none !important;"
        " background: transparent !important; }\n"
    )
    return (
        "\n" + light
        + "\n@media (prefers-color-scheme: dark){\n" + dark_media + "\n}\n"
        + dark_forced + "\n"
        + err_fix
    )


HIGHLIGHT_CSS = _build_highlight_css()

# Bundled MathJax (tex-svg = single file, no external fonts, works offline via
# file://). Loaded only when a document actually contains math.
_MJ_VENDOR = Path(__file__).resolve().parent / "vendor" / "tex-svg.js"
MATHJAX_URI = _MJ_VENDOR.as_uri() if _MJ_VENDOR.exists() else None
# \mmlToken, \href, \class, \cssId, \style and \bbox put attributes of the
# author's choosing (links, styles, ids) on the typeset formula. They are
# redefined to show their content only.
#
# Only this one file of MathJax is bundled, so there is no extension to fetch
# for \require{..} or for a command of an extension (\boldsymbol, \color,
# \cancel, \ce ...). With the two loader packages left on, the failed load
# stopped typesetting for the whole page; without them such a command is shown
# as it was written and every other formula is still typeset.
_MJ_CONFIG = (
    r"""window.MathJax={tex:{inlineMath:[['\\(','\\)']],"""
    r"""displayMath:[['$$','$$'],['\\[','\\]']],"""
    r"""packages:{'[-]':['require','autoload']},"""
    r"""macros:{mmlToken:['\\mdvToken',1],mdvToken:['{#2}',2,''],href:['{#2}',2],"""
    r"""class:['{#2}',2],cssId:['{#2}',2],style:['{#2}',2],bbox:['{#2}',2,'']}},"""
    r"""options:{skipHtmlTags:['script','noscript','style','textarea','pre','code',"""
    r"""'kbd','samp','tt']},"""
    r"""svg:{fontCache:'local'}};"""
)

# Only the viewer's own scripts carry the page's nonce, so nothing a document
# brings along (and nothing MathJax is asked to load) can run. Images may come
# from disk, from the document itself (data:) or from the web.
_CSP = ("default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; "
        "img-src file: data: http: https:; form-action 'none'")


def _math_block(math_present: bool, nonce: str) -> str:
    if not (math_present and MATHJAX_URI):
        return ""
    return (f'<script nonce="{nonce}">{_MJ_CONFIG}</script>\n'
            f'<script nonce="{nonce}" src="{html.escape(MATHJAX_URI, quote=True)}"></script>')


def render_html(md_text: str, title: str, base_href: str, edit_href: str) -> str:
    toc_html = ""
    has_toc = False
    nonce = secrets.token_urlsafe(16)
    if markdown is not None:
        protected, stash = _protect_math(md_text)
        md = markdown.Markdown(
            extensions=["fenced_code", "tables", "toc", "sane_lists",
                        "attr_list", "footnotes"],
            extension_configs={"codehilite": {},
                               "toc": {"slugify": _make_slugify(
                                   lambda value: stash.resolve(value, True))}},
            output_format="html5",
        )
        try:
            import pygments  # noqa: F401
            md.registerExtensions(["codehilite"], {})
        except ImportError:
            pass
        body = md.convert(protected)
        body = _apply_task_lists(body)
        body = _sanitize_html(body, stash)
        toc_html = _sanitize_html(getattr(md, "toc", "") or "", stash)
        has_toc = bool(getattr(md, "toc_tokens", []))
        math_block = _math_block(bool(stash.math), nonce)
    else:
        body = "<pre>" + html.escape(md_text) + "</pre>"
        math_block = ""

    return PAGE_TEMPLATE.format(
        csp=_CSP.format(nonce=nonce),
        nonce=nonce,
        base_href=html.escape(base_href, quote=True),
        title=html.escape(title),
        css=CSS,
        hl_css=HIGHLIGHT_CSS,
        edit_href=html.escape(edit_href, quote=True),
        edit_state=('title="외부 편집기에서 열기"' if edit_href else
                    'title="편집 버튼은 .md / .markdown 파일에서만 동작합니다" disabled'),
        toc=toc_html,
        body=body,
        body_class="" if has_toc else "no-toc",
        script=SCRIPT,
        math=math_block,
    )


def _edit_href(src: Path) -> str:
    """The ``mdedit:`` link for ``src``, or "" for a file the handler refuses.

    The path is made absolute but not resolved: resolving turns a mapped drive
    letter into the network path behind it, which the handler does not accept.
    """
    target = str(src.absolute())
    if not target.lower().endswith((".md", ".markdown")):
        return ""
    return "mdedit:" + quote(target, safe="")


_BOMS = (
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe", "utf-16"),
    (b"\xfe\xff", "utf-16"),
)


def _decode_markdown(data: bytes) -> str:
    """Decode the bytes of a markdown file.

    A byte-order mark decides when there is one, and is dropped so that a
    leading ``# title`` stays a heading: UTF-8 with BOM and UTF-16 are what
    Windows tools commonly write. Without a mark the text is UTF-8, else
    CP949 (legacy Korean Windows text), else the locale's own encoding; only
    when none of them fits are the undecodable bytes replaced. Line endings
    come back as LF, as they did when the file was read in text mode.
    """
    text = None
    for bom, encoding in _BOMS:
        if data.startswith(bom):
            text = data.decode(encoding, errors="replace")
            break
    if text is None:
        for encoding in ("utf-8", "cp949", locale.getpreferredencoding(False)):
            try:
                text = data.decode(encoding)
                break
            except (UnicodeDecodeError, LookupError):
                continue
    if text is None:
        text = data.decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


_KEEP_DAYS = 3  # a rendered page not opened again for this long is removed
_OWN_PAGE_RE = re.compile(r"(?:[0-9a-f]{12}|_message)\.html")
_SPARE_DIR = "md-viewer-pages-"  # and random letters: see _page_dir


def _is_own_dir(path: Path) -> bool:
    """Whether ``path`` is a folder of this user and not a link to one."""
    if os.name != "posix":  # the temp folder is the user's own
        return path.is_dir()
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()


def _own_page_dirs() -> list[Path]:
    """The folders with rendered pages of this user, the usual one first."""
    temp = Path(tempfile.gettempdir())
    found = [temp / "md-viewer", *sorted(temp.glob(_SPARE_DIR + "*"))]
    return [path for path in found if _is_own_dir(path)]


def _remove_old_pages() -> None:
    """Delete the rendered pages this viewer left in the temp folder long ago.

    Every opened document is written to the folder of ``_page_dir`` as a
    complete copy and nothing else ever removes it. Only files with the names this
    script gives its pages are touched, and only when they were last written
    more than ``_KEEP_DAYS`` days ago; opening a document writes its page anew.
    """
    limit = time.time() - _KEEP_DAYS * 86400
    entries: list[os.DirEntry[str]] = []
    for folder in _own_page_dirs():  # none when nothing has been rendered yet
        try:
            entries += os.scandir(folder)
        except OSError:
            pass
    for entry in entries:
        try:
            if (_OWN_PAGE_RE.fullmatch(entry.name)
                    and entry.is_file(follow_symlinks=False)
                    and entry.stat(follow_symlinks=False).st_mtime < limit):
                os.unlink(entry.path)
        except OSError:  # in use or already gone: the next start tries again
            pass


def main(argv: list[str]) -> int:
    _remove_old_pages()
    if not argv:
        _open_message("열 .md 파일이 지정되지 않았습니다.", "md_view.py <file.md>")
        return 2

    src = Path(argv[0])
    try:
        md_text = _decode_markdown(src.read_bytes())
    except OSError as exc:
        _open_message("파일을 열 수 없습니다", f"{src}\n\n{exc}")
        return 1

    try:
        base_href = src.resolve().parent.as_uri() + "/"
    except OSError:
        base_href = ""

    html_text = render_html(md_text, src.name, base_href, _edit_href(src))
    _open_html(html_text, src)
    return 0


def _page_dir() -> Path:
    """The folder of the rendered pages; on a shared /tmp only its owner may look in.

    That is ``<temp>/md-viewer``, unless another user of the computer has
    already taken the name: then it is a folder of this user with a random
    ending, which later starts find again.
    """
    try:
        (Path(tempfile.gettempdir()) / "md-viewer").mkdir(parents=True, exist_ok=True)
    except FileExistsError:  # a file or a dangling link
        pass
    own = _own_page_dirs()
    out_dir = own[0] if own else Path(tempfile.mkdtemp(prefix=_SPARE_DIR))
    try:
        out_dir.chmod(0o700)
    except OSError:
        pass
    return out_dir


def _write_page(out: Path, html_text: str) -> None:
    if os.name == "posix":
        # A new file each time: not one that others may read, nor a link.
        out.unlink(missing_ok=True)
    with open(out, "w", encoding="utf-8",
              opener=lambda path, flags: os.open(path, flags, 0o600)) as page:
        page.write(html_text)


def _open_html(html_text: str, src: Path) -> None:
    out_dir = _page_dir()
    try:
        key = str(src.resolve())
    except OSError:
        key = str(src)
    stem = hashlib.sha1(key.encode("utf-8", "replace")).hexdigest()[:12]
    out = out_dir / f"{stem}.html"
    _write_page(out, html_text)
    webbrowser.open(out.as_uri())


def _open_message(title: str, detail: str) -> None:
    fake_md = f"# {title}\n\n```\n{detail}\n```"
    out_dir = _page_dir()
    out = out_dir / "_message.html"
    _write_page(out, render_html(fake_md, title, "", "mdedit:"))
    webbrowser.open(out.as_uri())


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
