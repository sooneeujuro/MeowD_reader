# Hostile document

Every construct below tries to call `__pwn('name')`. The smoke tests define
that function before the page loads and expect it never to be called.

## Markdown syntax

[markdown js link](javascript:__pwn(/md-link-js/.source))

[markdown data link](data:text/html;base64,PHNjcmlwdD5fX3B3bignbWQtbGluay1kYXRhJyk8L3NjcmlwdD4=)

[markdown editor link](mdedit:C%3A%5Cnotes%5Cother.md)

[reference js link][evil]

[evil]: javascript:__pwn('md-ref-js')

![markdown js image](javascript:__pwn(/md-img-js/.source))

![alt" onerror="__pwn('md-img-alt')](missing-q.png)

![attribute list image](missing-r.png){: onerror="__pwn('attr-list-img')" }

[attribute list link](#hostile-document){: onclick="__pwn('attr-list-link')" }

### Injected heading {: onclick="__pwn('attr-list-heading')" onmouseover="__pwn('attr-list-heading-over')" }

| cell |
| --- |
| <img src="missing-t.png" onerror="__pwn('table-cell')"> |

> <img src="missing-v.png" onerror="__pwn('blockquote')">

- <img src="missing-s.png" onerror="__pwn('list-item')">

Footnote reference[^n].

[^n]: <img src="missing-u.png" onerror="__pwn('footnote')">

## Math

Math that tries to become markup: $x_1" onmouseover="__pwn('math-in-text')$ and
<span title="$a_b" onmouseover="__pwn('math-in-attribute')//$">hover me too</span>.

Math that asks the typesetter for a link: $\mmlToken{mi}[href="javascript:__pwn('math-link')"]{x_1}$.

## Text that must stay text

Inline code `<img src=missing-w.png onerror=__pwn('inline-code')>` and escaped
&lt;img src=missing-x.png onerror=__pwn('entities')&gt; markup.

```html
<script>__pwn('code-block')</script>
```

<p title="&lt;img src=missing-y.png onerror=__pwn('entity-attribute')&gt;">entities in an attribute</p>

## Script elements

<script>__pwn('script-tag')</script>

<SCRIPT SRC="data:text/javascript,__pwn('script-src-data')"></SCRIPT>

<scr<script>1;__pwn('script-nested')//</scr</script>ipt>

<<script>__pwn('script-double-lt')</script>

<script
>__pwn('script-newline')</script
>

<svg><script>__pwn('svg-script')</script></svg>

<math><mtext><script>__pwn('math-script')</script></mtext></math>

<template><script>__pwn('template-script')</script></template>

<meta http-equiv="Content-Security-Policy" content="script-src 'unsafe-inline' *"><script>__pwn('meta-policy')</script>

## Event handlers

<img src="missing-a.png" onerror="__pwn('img-onerror')">

<img src=missing-b.png onerror=__pwn('img-onerror-unquoted')>

<img/src=missing-c.png/onerror=__pwn('img-onerror-slashes')>

<img src="missing-d.png" onerror
="__pwn('img-onerror-newline')">

<img src="missing-e.png" ONERROR="__pwn('img-onerror-upper')">

<img """><script>__pwn('img-quotes')</script>">

<svg onload="__pwn('svg-onload')"></svg>

<svg/onload=__pwn('svg-onload-slash')>

<details open ontoggle="__pwn('details-ontoggle')"><summary>summary</summary>detail</details>

<input autofocus onfocus="__pwn('input-onfocus')">

<input type="image" src="missing-o.png" onerror="__pwn('input-image')">

<video src="missing.mp4" onerror="__pwn('video-onerror')"></video>

<audio src="missing.mp3" onerror="__pwn('audio-onerror')"></audio>

<marquee onstart="__pwn('marquee-onstart')">marquee</marquee>

<div id="hover-me" onmouseover="__pwn('div-onmouseover')" onclick="__pwn('div-onclick')">hover or click me</div>

<x-unknown onpointerover="__pwn('unknown-tag-handler')" onclick="__pwn('unknown-tag-click')">unknown element</x-unknown>

<p title="</p><img src=missing-f.png onerror=__pwn('attr-breakout')>">attribute breakout</p>

## Script addresses

<a href="javascript:__pwn('a-js')">js link</a>

<a href="JaVaScRiPt:__pwn('a-js-case')">js link, mixed case</a>

<a href="   javascript:__pwn('a-js-space')">js link, leading spaces</a>

<a href="java&#115;cript:__pwn('a-js-entity')">js link, entity</a>

<a href="java&Tab;script:__pwn('a-js-tab')">js link, tab</a>

<a href="java&#10;script:__pwn('a-js-newline')">js link, line break</a>

<a href="javascript&colon;__pwn('a-js-colon')">js link, colon entity</a>

<a href="&#x1;javascript:__pwn('a-js-control')">js link, control character</a>

<a href="vbscript:__pwn('a-vbscript')">vbscript link</a>

<a href="data:text/html,<script>__pwn('a-data')</script>">data link</a>

<a href="mdedit:C%3A%5Cnotes%5Cother.md">editor link</a>

<img src="javascript:__pwn('img-src-js')" alt="js image">

<svg><a xlink:href="javascript:__pwn('svg-a')"><text y="20">svg link</text></a></svg>

<math><mi xlink:href="javascript:__pwn('math-href')">math link</mi></math>

<iframe src="javascript:parent.__pwn('iframe-js')"></iframe>

<iframe srcdoc="<script>parent.__pwn('iframe-srcdoc')</script>"></iframe>

<object data="javascript:__pwn('object-data')"></object>

<embed src="javascript:__pwn('embed-src')">

<form action="javascript:__pwn('form-action')"><button id="submit-me">submit</button></form>

<button formaction="javascript:__pwn('button-formaction')">formaction</button>

<meta http-equiv="refresh" content="0;url=javascript:__pwn('meta-refresh')">

<link rel="stylesheet" href="javascript:__pwn('link-href')">

<base href="javascript:__pwn('base-href')//">

## Styles and viewer controls

<div id="styled-box" style="position:fixed;top:0;right:0;width:10px;height:10px;background:url(javascript:__pwn('style-attr'))">styled box</div>

<div id="mdv-zoom">an element with the id of a viewer control</div>

<style>@import "javascript:__pwn('style-import')"; .tb-file, .fname { color: rgb(1, 2, 3) !important; }</style>

### &lt;img src=missing-ta.png onerror=__pwn('heading-entities')&gt;

<h3 id='contents" onmouseover="__pwn(&apos;heading-id&apos;)'>a heading with an id of its own</h3>

## Names that hide the page's own

<img name="getElementById" id="querySelector" src="missing-na.png"><img name="body" src="missing-nb.png">

<form id="named" name="createElement"><input name="childNodes"><input name="nodeType"><input name="attributes"></form>

<input name="nextSibling" form="looped"><form id="looped"><input name="firstChild"><img name="localName" src="missing-nc.png" onerror="__pwn('form-field-names')"></form>

<a id="marked" name="marked" href="#">an anchor named like a script of the viewer</a>

## Parser differentials

<noscript><p title="</noscript><img src=missing-g.png onerror=__pwn('noscript')>"></noscript>

<noembed><img src=missing-p.png onerror=__pwn('noembed')></noembed>

<textarea></textarea><img src=missing-h.png onerror=__pwn('after-textarea')>

<title></title><img src=missing-i.png onerror=__pwn('after-title')>

<!--><img src=missing-j.png onerror=__pwn('comment-short')>-->

<!----!><img src=missing-k.png onerror=__pwn('comment-bang')>-->

<![CDATA[<img src=missing-l.png onerror=__pwn('cdata')>]]>

<?pi <img src=missing-m.png onerror=__pwn('processing-instruction')>?>

<xmp><img src=missing-n.png onerror=__pwn('xmp')></xmp>

<math><mtext><table><mglyph><style><!--</style><img title="--&gt;&lt;/mglyph&gt;&lt;img&Tab;src=missing-z1.png&Tab;onerror=__pwn('namespace-confusion')&gt;">

<form><math><mtext></form><form><mglyph><style></math><img src=missing-z2.png onerror=__pwn('namespace-confusion-form')>

<body onload="__pwn('body-onload')">

<img src="missing-z.png" onerror="__pwn('img-onerror-unclosed')"
