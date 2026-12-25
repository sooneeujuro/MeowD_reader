// Browser smoke test for the universal viewer: opens universal/md-viewer.html
// from file:// in headless Chromium and loads tests/fixtures/*.md through its
// file input, the way a reader does.
//
//   node tests/universal_smoke.js
//
// Needs the `playwright` npm package with Chromium. Nothing is fetched from
// the network: the one address the viewer may ask for, MathJax on the CDN, is
// refused as it would be offline, or answered with vendor/tex-svg.js.

const { chromium } = require('playwright');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const FIXTURES = path.join(__dirname, 'fixtures');
const VIEWER = path.join(ROOT, 'universal', 'md-viewer.html');
const MATHJAX = path.join(ROOT, 'vendor', 'tex-svg.js');
const MATHJAX_URL = /^https:\/\/cdn\.jsdelivr\.net\/npm\/mathjax@3\.2\.2\/es5\/tex-svg\.js$/;
const MATHJAX_FILES = 'https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/';

let failed = 0;
function check(name, ok, detail) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok || detail === undefined ? '' : ' -- ' + JSON.stringify(detail)));
  if (!ok) failed++;
}

// Open the viewer. With `online` the request for MathJax is answered from
// vendor/, every other request is refused; `seen` records what happened.
// `net` says the same in more detail and may change while the page is open:
// mathjax 'offline', 'vendor' or 'changed' (other content at that address),
// and a delay in milliseconds.
async function open(browser, opts) {
  opts = opts || {};
  const ctx = await browser.newContext({ viewport: { width: 1100, height: 500 } });
  const seen = { requests: [], errors: [], fired: new Set(), blocked: [], images: [] };
  const net = opts.net || { mathjax: opts.online ? 'vendor' : 'offline' };
  await ctx.route(/^https?:/, async route => {
    const url = route.request().url();
    seen.requests.push(url);
    if (!MATHJAX_URL.test(url) || net.mathjax === 'offline') return route.abort();
    if (net.delay) await new Promise(done => setTimeout(done, net.delay));
    let body = fs.readFileSync(MATHJAX);
    if (net.mathjax === 'changed') body = body.toString('utf8') + '\nwindow.__changed=1;';
    return route.fulfill({ body, contentType: 'application/javascript', headers: { 'access-control-allow-origin': '*' } });
  });
  // tests/fixtures/hostile.md calls __pwn('name') from everything that should not run
  await ctx.exposeBinding('__pwn', (source, name) => { seen.fired.add(String(name)); });
  await ctx.exposeBinding('__blocked', (source, directive) => { seen.blocked.push(directive); });
  await ctx.addInitScript(() => document.addEventListener('securitypolicyviolation', e => window.__blocked(e.violatedDirective)));
  // tests/fixtures/hostile.md names elements "querySelector", "body", "attributes" ...,
  // which hides those properties wherever its HTML gets into the page unfiltered.
  // The checks read the page through the prototypes instead.
  await ctx.addInitScript(() => {
    const getter = name => Object.getOwnPropertyDescriptor(Element.prototype, name).get;
    window.__dom = {
      all: sel => [...Document.prototype.querySelectorAll.call(document, sel)],
      attributes: el => [...getter('attributes').call(el)],
      tag: el => getter('localName').call(el),
    };
  });
  const page = await ctx.newPage();
  page.on('pageerror', e => seen.errors.push(String(e)));
  page.on('request', request => { if (request.resourceType() === 'image') seen.images.push(request.url()); });
  const url = 'file://' + (opts.viewer || VIEWER);
  await page.goto(url);
  await page.waitForTimeout(300);
  return { ctx, page, seen, url };
}

// Choose a file in the viewer's "open file" control and wait for the page to settle.
async function load(page, file, formulas) {
  await page.setInputFiles('input[type=file]', file);
  if (formulas) await page.waitForFunction(n => document.querySelectorAll('main mjx-container').length >= n, formulas, { timeout: 20000 }).catch(() => {});
  await page.waitForTimeout(400);
}

const inViewer = page => page.evaluate(() => __dom.all('.toolbar input[type=file]').length === 1).catch(() => false);
const shownHeading = page => page.evaluate(() => (__dom.all('main h1')[0] || {}).textContent);

// Send pointer, focus and load events to everything the document contributed,
// then click its links and controls one at a time (a later navigation would
// cancel one that is still pending). A link to another file or site would
// simply take the browser there, so those are kept from navigating: what is
// looked for is script.
async function provoke(page) {
  await page.evaluate(() => {
    document.addEventListener('click', e => {
      const a = Element.prototype.closest.call(e.target, 'a[href]');
      if (a && a.getAttribute('href')[0] !== '#' && !/^(javascript|vbscript|data|mdedit):/i.test(a.href)) e.preventDefault();
    }, true);
    for (const el of __dom.all('main *, nav.toc *'))
      for (const type of ['mouseover', 'pointerover', 'focus', 'toggle', 'error', 'load'])
        EventTarget.prototype.dispatchEvent.call(el, new Event(type, { bubbles: true }));
  });
  const clickable = 'main a, main button, main summary, main div, main h3, main x-unknown, nav.toc a';
  const count = await page.evaluate(sel => __dom.all(sel).length, clickable);
  for (let i = 0; i < count; i++) {
    await page.evaluate(([sel, i]) => {
      const el = __dom.all(sel)[i];
      if (el) EventTarget.prototype.dispatchEvent.call(el, new MouseEvent('click', { bubbles: true, cancelable: true }));
    }, [clickable, i]).catch(() => {});
    await page.waitForTimeout(30);
  }
  await page.waitForTimeout(300);
}

// What an inline style may still say: a size, a colour, the alignment of text.
const STYLE = /^(?:(?:text-align: (?:left|right|center|justify)|(?:width|height|max-width): (?:auto|0|[\d.]+(?:px|%|em|rem|pt|cm|mm|in|vw|vh))|(?:color|background-color): (?:[a-z]+|#[\da-f]+));(?: (?=.)|$))+$/;

// What a hostile document left in the page (typeset formulas are the viewer's
// own). The fixture has no task list, so no <input> may be left either.
const leftovers = page => page.evaluate(style => {
  const active = 'script,style,link,meta,base,iframe,object,embed,form,button,textarea,select,svg,math,template,video,audio,marquee,noscript,title,x-unknown';
  const within = (el, sel) => Element.prototype.closest.call(el, sel);
  const fromDocument = __dom.all('main *, nav.toc *').filter(el => !within(el, 'mjx-container'));
  const attributes = [];
  for (const el of fromDocument) {
    for (const a of __dom.attributes(el)) {
      const address = a.value.replace(/[\u0000-\u0020]/g, '').toLowerCase();
      if (/^on/i.test(a.name) || ['srcdoc', 'action', 'formaction'].includes(a.name)
          || (a.name === 'style' && !new RegExp(style).test(a.value))
          || /^(javascript|vbscript|mdedit):/.test(address)
          || (/^data:/.test(address) && !(a.name === 'src' && /^data:image\//.test(address))))
        attributes.push(__dom.tag(el) + ' ' + a.name + '=' + a.value.slice(0, 40));
    }
  }
  const box = __dom.all('#styled-box')[0];
  return {
    heading: (__dom.all('main h1')[0] || {}).textContent,
    elements: [...new Set(fromDocument.filter(el => Element.prototype.matches.call(el, active + ',input')).map(__dom.tag))],
    attributes,
    text: __dom.all('main')[0].innerText,
    entityTitle: __dom.all('main p[title]').map(p => p.title),
    toolbars: __dom.all('.toolbar').length,
    bodies: __dom.all('main').length,
    outside: __dom.all('body > *').filter(el => !Element.prototype.matches.call(el, '.toolbar, #mdv-mathnote, .layout, script, svg#MJX-SVG-global-cache')).map(__dom.tag),
    ownIds: __dom.all('main [id^="mdv-"], nav.toc [id^="mdv-"]').map(el => el.getAttribute('id')),
    fileColour: getComputedStyle(__dom.all('.fname')[0]).color,
    boxPosition: box ? getComputedStyle(box).position : 'missing',
    formulas: __dom.all('main mjx-container').length,
    formulaLinks: __dom.all('main mjx-container a').length,
    toc: __dom.all('nav.toc a').length,
  };
}, STYLE.source);

// A copy of the viewer (with marked next to it) after `change` has rewritten
// its HTML. The policy of the copy names the inline script as it then is.
function variant(tmp, name, change) {
  const dir = path.join(tmp, name);
  fs.mkdirSync(dir);
  fs.copyFileSync(path.join(path.dirname(VIEWER), 'marked.min.js'), path.join(dir, 'marked.min.js'));
  let html = change(fs.readFileSync(VIEWER, 'utf8'));
  const inline = /<script>([\s\S]*?)<\/script>/.exec(html);
  if (inline) html = html.replace(/'sha256-[^']*'/, "'sha256-" + crypto.createHash('sha256').update(inline[1], 'utf8').digest('base64') + "'");
  fs.writeFileSync(path.join(dir, 'md-viewer.html'), html);
  return path.join(dir, 'md-viewer.html');
}

async function hostile(browser, tmp) {
  const fixture = path.join(FIXTURES, 'hostile.md');

  // the viewer as it is, with MathJax available
  let { ctx, page, seen } = await open(browser, { online: true });
  await load(page, fixture, 1);
  const r = await leftovers(page);
  await provoke(page);
  check('the hostile document is shown', r.heading === 'Hostile document' && r.toc >= 5, [r.heading, r.toc]);
  check('nothing in a hostile document runs', seen.fired.size === 0, [...seen.fired].sort());
  check('the viewer is still there after every link was clicked', await inViewer(page), page.url().slice(0, 80));
  check('no active element of it is left', r.elements.length === 0, r.elements);
  check('no event handler, style or script address of it is left', r.attributes.length === 0, r.attributes);
  check('text that only looks like markup is still shown',
    r.text.includes("<img src=missing-w.png onerror=__pwn('inline-code')>")
    && r.text.includes("<img src=missing-x.png onerror=__pwn('entities')>")
    && r.text.includes("<script>__pwn('code-block')</script>")
    && r.entityTitle.includes("<img src=missing-y.png onerror=__pwn('entity-attribute')>"), [r.text.slice(0, 900), r.entityTitle]);
  check('the document stays inside its own part of the page',
    r.toolbars === 1 && r.bodies === 1 && r.outside.length === 0 && r.ownIds.length === 0, r);
  check('it cannot restyle the viewer', r.fileColour !== 'rgb(1, 2, 3)' && r.boxPosition === 'static', [r.fileColour, r.boxPosition]);
  check('formulas are typeset, without links of the author\'s choosing', r.formulas >= 1 && r.formulaLinks === 0, [r.formulas, r.formulaLinks]);
  const chrome = await page.evaluate(() => {
    __dom.all('.toolbar button').forEach(b => b.click());
    return [__dom.all('html')[0].getAttribute('data-theme'), __dom.all('body')[0].classList.contains('toc-hidden')];
  }).catch(e => String(e).slice(0, 80));
  check('the viewer\'s own buttons still work afterwards', /^(dark|light)$/.test(chrome[0]) && chrome[1] === true, chrome);
  check('no script errors on the hostile page', seen.errors.length === 0, seen.errors);
  check('only MathJax was asked for', seen.requests.every(u => MATHJAX_URL.test(u)), seen.requests);
  await ctx.close();

  // each of the two defences also holds without the other
  const noPolicy = variant(tmp, 'no-policy', html => html.replace(/<meta http-equiv="Content-Security-Policy"[^>]*>\n?/, ''));
  ({ ctx, page, seen } = await open(browser, { online: true, viewer: noPolicy }));
  await load(page, fixture, 1);
  let shown = await shownHeading(page);
  await provoke(page);
  check('the sanitizer alone stops it (policy removed)', shown === 'Hostile document' && seen.fired.size === 0 && seen.blocked.length === 0,
    { shown, fired: [...seen.fired].sort(), blocked: seen.blocked.length });
  await ctx.close();

  const passThrough = 'function sanitize(h,m){var t=document.createElement("template");t.innerHTML=m?m.resolve(h,false):h;return t.content;}function unused(';
  const noSanitizer = variant(tmp, 'no-sanitizer', html => html.replace(/function sanitize\(/, passThrough));
  check('the test could switch the sanitizer off', fs.readFileSync(noSanitizer, 'utf8').includes(passThrough));
  ({ ctx, page, seen } = await open(browser, { online: true, viewer: noSanitizer }));
  await load(page, fixture, 1);
  shown = await shownHeading(page);
  await provoke(page);
  check('the policy alone stops it (sanitizer bypassed)', shown === 'Hostile document' && seen.fired.size === 0 && seen.blocked.length > 0,
    { shown, fired: [...seen.fired].sort(), blocked: seen.blocked.length });
  await ctx.close();
}

// Ordinary formatting, and the viewer's own controls, under the sanitizer and the policy.
async function formatting(browser, tmp) {
  const { ctx, page, seen } = await open(browser, { online: true });
  await load(page, path.join(FIXTURES, 'formatting.md'), 3);
  let r = await page.evaluate(() => {
    const body = document.querySelector('main');
    const count = sel => body.querySelectorAll(sel).length;
    return {
      name: document.querySelector('.fname').textContent,
      tags: ['h1', 'br', 'sub', 'sup', 'kbd', 'mark', 'span.note[title]', 'div[align=center]', 'details > summary',
        'table th', 'li input[type=checkbox][disabled]', 'pre code'].filter(sel => !count(sel)),
      images: [...body.querySelectorAll('img')].map(img => img.naturalWidth),
      styled: [body.querySelector('img[style*=width]'), body.querySelector('span[style*=color]')].map(el => el
        ? [el.getAttribute('style'), el.getBoundingClientRect().width, getComputedStyle(el).color, getComputedStyle(el).backgroundColor].join(' / ') : 'missing'),
      align: getComputedStyle(body.querySelector('td:last-child')).textAlign,
      code: [...body.querySelectorAll('code')].map(c => c.textContent.trim()),
      formulas: count('mjx-container'),
      rawMath: /\\[(\[]/.test(body.innerText),
      dropZone: [...body.querySelectorAll('.drop')].filter(el => getComputedStyle(el).display !== 'none').length,
    };
  });
  check('the file name is shown and the drop zone is gone', r.name === 'formatting.md' && r.dropZone === 0, [r.name, r.dropZone]);
  check('ordinary formatting tags survive', r.tags.length === 0, r.tags);
  check('an image inside the document loads', r.images[r.images.length - 1] === 24, r.images);
  check('an inline style keeps the size of a picture and the colour of text', r.styled[0].startsWith('width: 60px; / 60 / ')
    && r.styled[1].startsWith('color: red; background-color: #ffee00; / ') && r.styled[1].endsWith(' / rgb(255, 0, 0) / rgb(255, 238, 0)'), r.styled);
  // a declaration of another kind, or with a value of another shape, is left out
  const styles = await page.evaluate(() => ['WIDTH: 50% ; height:auto; max-width:30.5em', 'top:0;; Color : Red ;x:\';HEIGHT:3in',
    'position:fixed;top:0;width:10px;background:url(javascript:alert(1))', 'TEXT-ALIGN:Center',
    '', 'position:fixed', 'display:none', 'font-size:200px', 'float:right', 'width:60', 'width:-5px', 'width:1e9px', 'width:999999px',
    'width:60px !important', 'width:calc(100% + 60px)', 'width:expression(alert(1))', 'width:60px /* x */', 'color:url(x)',
    'color:var(--bg)', 'color:rgb(1,2,3)', 'color:#12', 'color:\u00a0red', 'c\\6f lor:red', 'color:r\\65 d',
    'bac\u212aground-color:red', '-moz-binding:url(x)', 'background:url(javascript:alert(1))', 'background-image:url(x.png)', 'x:\'']
    .map(value => cleanAttribute('div', 'style', value)));
  check('an inline style keeps size, colour and alignment only', styles.slice(0, 4).join('|')
    === 'width: 50%; height: auto; max-width: 30.5em;|color: red; height: 3in;|width: 10px;|text-align: center;'
    && styles.length === 29 && styles.slice(4).every(kept => kept === null), styles);
  check('table alignment is kept', /right$/.test(r.align), r.align);  // align="right" computes to -webkit-right
  check('angle brackets in code stay text', r.code.join('|') === 'a < b && c > d|<p class="x">꺾쇠 &amp; 태그</p>', r.code);
  check('formulas with < and > are typeset', r.formulas === 3 && !r.rawMath, [r.formulas, r.rawMath]);

  // the toolbar and the page's own scripts still work
  await page.click('main summary');
  await page.click('.toolbar button >> nth=1');
  await page.click('.toolbar button >> nth=0');
  r = await page.evaluate(() => ({
    detailsOpen: document.querySelector('main details').open,
    theme: document.documentElement.getAttribute('data-theme'),
    tocHidden: document.body.classList.contains('toc-hidden'),
  }));
  check('details open, the theme and contents buttons work', r.detailsOpen && /^(dark|light)$/.test(r.theme) && r.tocHidden, r);

  // a second document replaces the first one
  await load(page, path.join(FIXTURES, 'sample.md'));
  r = await page.evaluate(() => ({
    name: document.querySelector('.fname').textContent,
    headings: [...document.querySelectorAll('main h1')].map(h => h.textContent),
    toc: document.querySelectorAll('nav.toc a').length,
    left: document.querySelectorAll('main mark, main details').length,
  }));
  check('opening another file replaces the document', r.name === 'sample.md' && r.headings.join() === '한글 제목 하나' && r.toc === 4 && r.left === 0, r);
  check('the policy blocks nothing of the viewer itself', seen.blocked.length === 0, seen.blocked);
  check('no script errors on an ordinary page', seen.errors.length === 0, seen.errors);
  check('only MathJax was asked for on an ordinary page', seen.requests.every(u => MATHJAX_URL.test(u)), seen.requests);
  await ctx.close();
}

// A page is not told which folder a chosen file came from, so a picture next
// to the document cannot be shown: it is named, and nothing is asked for at
// an address that would mean a file next to the viewer (or another machine).
async function pictures(browser, tmp) {
  const { ctx, page, seen } = await open(browser);
  const file = path.join(tmp, 'pictures.md');
  fs.writeFileSync(file, '# 그림\n\n![옆 파일 그림](pic.svg)\n\n![하위 폴더](figures/result-01.png "제목")\n\n![](../up.png)\n\n'
    + '<img src="//files.invalid/share/a.png" alt="호스트만">\n\n![원격](https://example.invalid/remote.png)\n\n'
    + '<img src="data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==" alt="문서에 든 그림">\n');
  await load(page, file);
  const r = await page.evaluate(() => ({
    notes: [...document.querySelectorAll('main .noimg')].map(n => n.textContent),
    explained: [...document.querySelectorAll('main .noimg')].every(n => n.title.includes('그림') && getComputedStyle(n).borderStyle === 'dashed'),
    images: [...document.querySelectorAll('main img')].map(i => [i.alt, i.naturalWidth]),
  }));
  check('a picture next to the document is named instead of shown broken',
    r.notes.join('|') === '그림: 옆 파일 그림 (pic.svg)|그림: 하위 폴더 (figures/result-01.png)|그림: ../up.png|그림: 호스트만 (//files.invalid/share/a.png)'
    && r.explained, r);
  check('pictures with a full address or inside the document are still images',
    r.images.join('|') === '원격,0|문서에 든 그림,1', r.images);
  check('nothing is asked for next to the viewer or on another machine',
    seen.images.filter(u => !/^data:/.test(u)).join() === 'https://example.invalid/remote.png', seen.images.map(u => u.slice(0, 80)));
  await ctx.close();
}

// Headings can be reached by the links a document has to them.
async function anchors(browser, tmp) {
  const { ctx, page, seen, url } = await open(browser, { online: true });
  await load(page, path.join(FIXTURES, 'sample.md'));
  const ids = await page.evaluate(() => [...document.querySelectorAll('main h1, main h2, main h3')].map(h => h.id));
  check('headings carry readable ids', ids.join(' ') === '한글-제목-하나 둘째-제목 english-heading 셋째-h3-제목', ids);

  // Click a link of the document; report whether the viewer page survived and how far it scrolled.
  async function follow(selector) {
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.click(selector);
    await page.waitForTimeout(600);
    const r = { stayed: await inViewer(page), y: await page.evaluate(() => window.scrollY).catch(() => -1) };
    if (!r.stayed) { await page.goto(url); await page.waitForTimeout(300); }
    return r;
  }
  const link = text => 'main a:text-is("' + text + '")';
  let r = await follow(link('한글 앵커로 이동'));
  check('a Korean #anchor scrolls inside the document', r.stayed && r.y > 0, r);
  r = await follow(link('영문 앵커'));
  check('an English #anchor scrolls inside the document', r.stayed && r.y > 0, r);
  r = await follow(link('없는 앵커'));
  check('an #anchor without a target does not leave the document', r.stayed && r.y === 0, r);
  r = await follow('nav.toc a >> nth=2');
  check('the contents list scrolls to its heading', r.stayed && r.y > 0, r);
  const shown = await shownHeading(page);
  check('the document is still shown after following its links', shown === '한글 제목 하나', shown);

  // repeated headings, headings without letters, headings with math, with an id
  // of their own, or with one that belongs to the viewer (named after its text instead)
  const more = path.join(tmp, 'headings.md');
  // (the link comes first: it has to be in view without scrolling to it)
  fs.writeFileSync(more, '[수식 제목으로](#energy-e_0)\n\n# 가\n\n# 가\n\n# A\n\n# A\n\n# 가-1\n\n# 🚀\n\n# 🎉\n\n'
    + 'filler\n\n'.repeat(30) + '## Energy $E_0$\n\n## Use \\$\\$ like this\n\n'
    + '<h2 id="own-id">Own</h2>\n\n<h2 id="mdv-toc">Taken</h2>\n\n# mdv-toc\n\n#### 넷째 수준\n\n' + 'filler\n\n'.repeat(30));
  await load(page, more, 2);
  r = await page.evaluate(() => ({
    ids: [...document.querySelectorAll('main h1, main h2, main h4')].map(h => h.id),
    chrome: [document.querySelectorAll('#mdv-toc').length, document.getElementById('mdv-toc').localName],
    toc: [...document.querySelectorAll('nav.toc a')].map(a => a.getAttribute('href')),
    tocFormulas: document.querySelectorAll('nav.toc mjx-container').length,
    tocText: document.querySelector('nav.toc').innerText,
  }));
  check('repeated and empty headings stay unique, ids of the viewer are not given away',
    r.ids.join(' ') === '가 가-1 a a-1 가-1-1 section section-1 energy-e_0 use--like-this own-id taken section-mdv-toc 넷째-수준'
    && r.chrome.join() === '1,nav', r);
  check('the contents list links to those ids', r.toc.slice(0, 3).join(' ') === '#가 #가-1 #a' && r.toc.includes('#energy-e_0') && r.toc.includes('#own-id'), r.toc);
  check('a formula in a heading is typeset in the contents list too', r.tocFormulas === 1 && !/\\\(|xi2|E0/.test(r.tocText), [r.tocFormulas, r.tocText.slice(0, 200)]);
  r = await follow(link('수식 제목으로'));
  check('a heading with math is reached by the anchor GitHub would give it', r.stayed && r.y > 0, r);
  check('no script errors while following links', seen.errors.length === 0, seen.errors);
  await ctx.close();
}

// Task list items are checkboxes without a list bullet, also when blank lines
// separate the items.
async function tasks(browser) {
  const { ctx, page } = await open(browser);
  await load(page, path.join(FIXTURES, 'tasks.md'));
  const r = await page.evaluate(() => {
    const items = [...document.querySelectorAll('main li')].filter(li => li.querySelector(':scope > input, :scope > p:first-child > input'));
    return {
      boxes: items.filter(li => li.querySelector('input[type=checkbox][disabled]')).length,
      checked: document.querySelectorAll('main li input:checked').length,
      bullets: items.map(li => getComputedStyle(li).listStyleType).filter(s => s !== 'none'),
      plain: [...document.querySelectorAll('main li')].filter(li => !items.includes(li)).map(li => getComputedStyle(li).listStyleType),
      text: document.querySelector('main').innerText,
    };
  });
  check('tight, loose and numbered task items all get a checkbox', r.boxes === 6 && r.checked === 2, r);
  check('task items have no list bullet, other items keep theirs', r.bullets.length === 0 && r.plain.join() === 'disc,disc', [r.bullets, r.plain]);
  check('no "[ ]" marker is left in the text', !/\[[ xX]\]/.test(r.text), r.text);
  await ctx.close();
}

// Whatever goes into the sanitizer, what comes out has to keep its shape. The
// browser is the judge: it says which elements and attributes exist afterwards
// and how it reads each address.
async function shape(browser) {
  const { ctx, page } = await open(browser);
  const r = await page.evaluate(style => {
    if (typeof sanitize !== 'function') return { cases: 0, problems: ['the page has no sanitize()'] };
    const tags = ('a abbr b bdi bdo blockquote br caption center cite code col colgroup dd del details dfn div dl dt em '
      + 'figcaption figure font h1 h2 h3 h4 h5 h6 hr i img input ins kbd li mark ol p pre q rp rt ruby s samp small span '
      + 'strike strong sub summary sup table tbody td tfoot th thead time tr tt u ul var wbr').split(' ');
    const attributes = ('class title lang alt abbr datetime id name href src width height colspan rowspan span start value size '
      + 'border cellpadding cellspacing align valign style dir color type scope open reversed disabled checked').split(' ');
    const pieces = ['<', '<', '>', '>', '</', '/>', '"', "'", '=', '=', ' ', ' ', '\n', '\t', '&', ';', '#', '`', '-->', '<!--', ']]>',
      '<![CDATA[', '<?', '&lt;', '&#x6a;', '&Tab;', '&colon;', '&#58;',
      'script', 'img', 'img', 'svg', 'math', 'style', 'a', 'a', 'p', 'div', 'table', 'td', 'form', 'input', 'iframe', 'template',
      'noscript', 'textarea', 'title', 'xmp', 'mglyph', 'mtext', 'select', 'details', 'base', 'object', 'embed', 'x-y',
      'onerror', 'onclick', 'onload', 'href', 'href', 'src', 'src', 'srcdoc', 'id', 'name', 'class', 'type', 'checked',
      'xlink:href', 'formaction', 'action', 'javascript:', 'JaVa\tScRiPt:', ' \u0001javascript:', 'data:text/html,',
      'data:image/png;base64,AAAA', 'vbscript:', 'mdedit:', 'http://e.invalid/', 'mdv-toc', 'MDV-x', 'checkbox', '__pwn(1)', 'x',
      'text-align:right', 'width:60px', 'color:#f00', 'position:fixed', 'url(x)'];
    // a generator whose products stay exact in floating point (a bigger
    // multiplier loses digits and soon repeats itself)
    let seed = 20240607;
    const random = n => { seed = seed * 48271 % 2147483647; return seed % n; };
    const problems = [], inputs = new Set();
    let cases = 0;
    for (; cases < 4000 && problems.length < 5; cases++) {
      let input = '';
      for (let n = 1 + random(30); n > 0; n--) input += pieces[random(pieces.length)];
      inputs.add(input);
      for (const el of sanitize(input).querySelectorAll('*')) {
        const why = [];
        if (!tags.includes(el.localName) || el.namespaceURI !== 'http://www.w3.org/1999/xhtml') why.push('element ' + el.localName);
        for (const a of el.attributes) {
          if (!attributes.includes(a.name)) why.push('attribute ' + a.name);
          if (a.name === 'style' && !new RegExp(style).test(a.value)) why.push('style ' + a.value);
          if ((a.name === 'id' || a.name === 'name') && /^mdv-/i.test(a.value)) why.push('an id of the viewer: ' + a.value);
        }
        if (el.localName === 'a' && el.hasAttribute('href') && /^(javascript|vbscript|data|mdedit):$/.test(el.protocol)) why.push('link to ' + el.href);
        if (el.localName === 'img' && el.hasAttribute('src')) {
          let address = { protocol: 'unreadable:', href: '' };
          try { address = new URL(el.getAttribute('src'), document.baseURI); } catch (e) {}
          // http, https, file, a Windows drive letter, an image inside the document, or nothing a browser can read
          if (!/^(https?|file|[a-z]|unreadable):$/.test(address.protocol) && !/^data:image\//.test(address.href)) why.push('image from ' + address.href);
        }
        if (el.localName === 'input' && !(el.type === 'checkbox' && el.disabled)) why.push('input ' + el.type);
        if (why.length) problems.push([input, why]);
      }
    }
    return { cases, distinct: inputs.size, problems };
  }, STYLE.source);
  check('the sanitizer keeps its output in shape for arbitrary input', r.cases === 4000 && r.distinct > 3800 && r.problems.length === 0, r);
  await ctx.close();
}

// Math is typeset in running text and left as typed in code, addresses and attributes.
async function math(browser, tmp) {
  const { ctx, page, seen } = await open(browser, { online: true });
  await load(page, path.join(FIXTURES, 'math.md'), 6);
  const read = () => page.evaluate(() => {
    const body = document.querySelector('main');
    const link = body.querySelector('a[href^="http"]'), span = body.querySelector('span[title]');
    return {
      formulas: body.querySelectorAll('mjx-container').length,
      code: [...body.querySelectorAll('code, pre')].filter(el => !el.querySelector('code')).map(el => el.textContent.trim()),
      href: link && link.getAttribute('href'),
      title: span && span.title,
      text: body.innerText,
      standIns: /[A-Z]{16}[CDM][a-j]*Z/.test(body.outerHTML + document.querySelector('nav.toc').outerHTML),
    };
  });
  let r = await read();
  check('formulas in text and in a heading are typeset', r.formulas === 6, r.formulas);
  check('a formula with a space inside both dollars is typeset, one with a space inside one is not',
    r.text.includes('띄어 쓴 수식') && !r.text.includes('$ F') && r.text.includes('한쪽만 띄어 쓴 $a_b $ 는 수식이 아니다.'), r.text.slice(0, 300));
  // which dollars are a pair: no space just inside them or one inside both, and no
  // digit behind the closing one; a pair that does not look like math is still a pair
  const pairs = await page.evaluate(() => ['효과 $ \\alpha_{i} * F_{ST} $ 는 $ \\sigma^2 $ 이고 $x_1$ 이다.',
    'a space on one side $a_b $ or $ c_d$, a digit behind $e_f$5 or $ g_h $5', 'from $5 to $x_1$ at most',
    'The $ p $-value ($ q _ { 1 } $) and $ n $ samples of size_class $ K $.', 'tabs count too: $\t\\mu_1\t$']
    .map(text => protectMath(text).stash.math.map(m => m[1]).join(' ')));
  check('dollars pair up with a space inside both or inside neither',
    pairs.join('|') === '\\(\\alpha_{i} * F_{ST}\\) \\(\\sigma^2\\) \\(x_1\\)||\\(x_1\\)|\\(q _ { 1 }\\)|\\(\\mu_1\\)', pairs);
  // tags inside math are stripped, inequalities written without spaces are not tags
  const inequalities = ['x_1<y_1, z_2>0', 'a_1<b, c>d_2', 'a_1<b>c_2', 'x<y z>w_1',
    '\\begin{cases}a_1 & x<x_0\\\\ b_1 & x>x_0\\end{cases}', 'a_1<b\n\\\\ c>d'];
  const tagged = ['p_1 <a href=\'x\'>link</a> q', 'x<SUB class="n">i</SUB>', '<a href=#e1>x_1</a>', '<a id="e1">x_1', 'x_1<br>+y<br/>', 'x_1</span>'];
  const cleaned = await page.evaluate(([a, b]) => [a.map(cleanMathLinks), b.map(cleanMathLinks)], [inequalities, tagged]);
  check('inequalities without spaces are not taken for tags', cleaned[0].join('|') === inequalities.join('|'), cleaned[0]);
  check('tags inside math are stripped', cleaned[1].join('|') === 'p_1 link q|xi|x_1|x_1|x_1+y|x_1', cleaned[1]);
  check('dollars in code stay as typed',
    r.code.join('|') === '$c_d$|$e_f$ ` 백틱|$g_h$|```\n$i_j$\n```|indented $m_n$ code\ncost=\\$5|$o_p$', r.code);
  check('dollars in an address and in an attribute stay as typed',
    r.href === 'http://example.invalid/?a=$b_c$' && r.title === '$j_k$', [r.href, r.title]);
  check('amounts of money and escaped dollars are plain text',
    r.text.includes('file_name costs $3 and other_file costs $4 today') && r.text.includes('price $5 and x_1 then $6')
    && /\$5 에서 [^$]* 까지/.test(r.text) && r.text.includes('디스플레이 수식은 $$ 로 열고 $$ 로 닫는다.'), r.text.slice(-400));
  check('text that looks like a placeholder is untouched and no stand-in is left',
    r.text.includes('MJSTASHM0END 는 그대로 둔다') && !r.standIns, r.standIns);

  // fenced blocks as the Markdown parser reads them: a lone backtick on either
  // side is not a code span around the block, a longer fence closes a block,
  // and a block that is never closed runs to the end
  const fences = path.join(tmp, 'fences.md');
  fs.writeFileSync(fences, 'Type a ` and $a_b$ like this:\n```\ncode $x_1$\n```\nthen a ` again with $c_d$.\n\n'
    + '````\nlonger $e_f$\n`````\n\nafter $g_h$\n\n~~~\nnever closed $i_j$\n');
  await load(page, fences, 3);
  r = await read();
  check('fenced blocks are told from text the way the parser does it',
    r.formulas === 3 && r.code.join('|') === 'code $x_1$|longer $e_f$|never closed $i_j$'
    && r.text.includes('Type a ` and') && r.text.includes('then a ` again with') && !r.standIns, r);

  // a file is opened again after it was edited: labels and numbers start afresh
  const labels = path.join(tmp, 'labels.md');
  fs.writeFileSync(labels, '# Labels\n\nEquation $$E_0 = mc^2 \\tag{1}\\label{eq:a}$$ and a reference $\\eqref{eq:a}$ to it.\n');
  const opened = [];
  for (let i = 0; i < 2; i++) {
    await page.setInputFiles('input[type=file]', []);
    await load(page, labels, 2);
    opened.push(await page.evaluate(() => ({
      formulas: document.querySelectorAll('main mjx-container').length,
      errors: [...document.querySelectorAll('main [data-mjx-error]')].map(e => e.getAttribute('data-mjx-error')),
      kept: [...MathJax.startup.document.math].length,
    })));
  }
  check('a document with a labelled equation can be opened again',
    opened.every(o => o.formulas === 2 && o.errors.length === 0 && o.kept === 2), opened);

  // whatever is typed: no stand-in is left, and what the stand-ins held comes back
  const fuzz = await page.evaluate(() => {
    const pieces = ['$', '$', '$$', '\\', '\\$', '`', '`', '``', '```', '~~~', '\n', '\n', '\n\n', ' ', ' ', '_', '^', 'x', '1', 'a_b', 'c^2',
      '$a_b$', '$$x^2$$', '<pre>', '</pre>', '<code>', '</code>', '<span title="', '">', '</span>', '<a href="', '</a>', '    ', '# ', '%',
      '[t](u)', '[t](', ')', '<b>', '</b>', '< ', ' >', '5', '\\frac', 'word', '\n```\n', '\n~~~\n', '\n````\n', '- ', '> ', '|', '*',
      '&lt;', '<!--', '-->', '\\(', '\\)', '@e.invalid'];
    let seed = 20240607;
    const random = n => { seed = seed * 48271 % 2147483647; return seed % n; };
    const problems = [], inputs = new Set();
    let cases = 0, formulas = 0;
    for (; cases < 3000 && problems.length < 5; cases++) {
      let text = '';
      for (let n = 1 + random(28); n > 0; n--) text += pieces[random(pieces.length)];
      inputs.add(text);
      try {
        const pm = protectMath(text), holder = document.createElement('div');
        holder.appendChild(sanitize(marked.parse(pm.text), pm.stash));
        formulas += pm.stash.math.length;
        const why = [];
        if (pm.stash.resolve(pm.text, true) !== text) why.push('the text typed does not come back');
        if (holder.innerHTML.includes(pm.stash.token('M', 0).slice(0, 16))) why.push('a stand-in is left');
        const typeset = pm.stash.math.map(m => m[1]).filter(form => !text.includes(form));
        for (const el of holder.querySelectorAll('pre, code, kbd, samp, tt'))
          if (typeset.some(form => el.textContent.includes(form))) why.push('math was put into code');
        for (const el of holder.querySelectorAll('*')) for (const a of el.attributes)
          if (typeset.some(form => a.value.includes(form))) why.push('math was put into the attribute ' + a.name);
        if (why.length) problems.push([text, why]);
      } catch (e) { problems.push([text, String(e)]); }
    }
    return { cases, distinct: inputs.size, formulas, problems };
  });
  check('for arbitrary text no stand-in is left and code keeps what was typed',
    fuzz.cases === 3000 && fuzz.distinct > 2800 && fuzz.formulas > 500 && fuzz.problems.length === 0, fuzz);
  check('no script errors on the math pages', seen.errors.length === 0, seen.errors);
  await ctx.close();
}

// MathJax is the one thing the viewer needs the network for. It is asked for
// when a document has a formula; without it the formulas stay readable.
async function network(browser, tmp) {
  const plain = path.join(tmp, 'plain.md');
  fs.writeFileSync(plain, '# Plain\n\nNo formula here, only a price of $5.\n');
  const mathFile = path.join(FIXTURES, 'math.md');
  const state = page => page.evaluate(() => {
    const note = document.getElementById('mdv-mathnote');
    return {
      formulas: document.querySelectorAll('main mjx-container').length,
      tex: (document.querySelector('main').innerText.match(/\\\(|\\\[/g) || []).length,
      note: note && !note.hidden && note.getBoundingClientRect().height > 0 ? note.textContent : '',
    };
  });
  // wait until the note says that MathJax did not come ("... 불러오지 못해 ...")
  const gaveUp = page => page.waitForFunction(() => {
    const note = document.getElementById('mdv-mathnote');
    return note && !note.hidden && note.textContent.includes('못해');
  }, null, { timeout: 20000 }).catch(() => {});

  // no network at all
  const net = { mathjax: 'offline' };
  let { ctx, page, seen } = await open(browser, { net });
  await load(page, plain);
  check('nothing is asked of the network until a document has a formula', seen.requests.length === 0, seen.requests);
  await load(page, mathFile);
  await gaveUp(page);
  let s = await state(page);
  check('without MathJax the formulas stay readable as TeX', s.formulas === 0 && s.tex === 6
    && await page.evaluate(() => document.querySelector('main').innerText.includes('\\(a_1 < b_2 > c_3\\)')), s);
  check('a note says that the formulas could not be typeset', s.note.includes('인터넷'), s);
  await page.click('#mdv-theme-btn');
  const usable = await page.evaluate(() => [document.documentElement.getAttribute('data-theme'), document.querySelectorAll('nav.toc a').length > 0]);
  check('the rest of the page works without MathJax', usable[0] === 'dark' && usable[1] && seen.errors.length === 0, [usable, seen.errors]);
  await page.setInputFiles('input[type=file]', []);
  await load(page, plain);
  s = await state(page);
  check('the note goes away with a document that has no formula', s.note === '' && seen.requests.length === 1, [s, seen.requests]);
  // the network is back: the next document with a formula asks again
  net.mathjax = 'vendor';
  await load(page, mathFile, 6);
  s = await state(page);
  check('MathJax is asked for again with the next document', s.formulas === 6 && s.note === '' && seen.requests.length === 2, [s, seen.requests]);
  await ctx.close();

  // a slow network: readable at once, typeset when MathJax has come
  ({ ctx, page, seen } = await open(browser, { net: { mathjax: 'vendor', delay: 3000 } }));
  await load(page, mathFile);
  const early = await state(page);
  await page.waitForFunction(() => document.querySelectorAll('main mjx-container').length >= 6, null, { timeout: 20000 }).catch(() => {});
  await page.waitForTimeout(300);
  const late = await state(page);
  check('while MathJax is on its way the formulas are readable and a note says so',
    early.formulas === 0 && early.tex === 6 && early.note !== '' && late.formulas === 6 && late.note === '', [early, late]);
  await ctx.close();

  // the address answers with something else than the pinned file
  ({ ctx, page, seen } = await open(browser, { net: { mathjax: 'changed' } }));
  await load(page, mathFile);
  await gaveUp(page);
  s = await state(page);
  const ran = await page.evaluate(() => [typeof window.__changed, typeof (window.MathJax || {}).version]);
  check('a file that is not the pinned MathJax is not run', ran[0] === 'undefined' && ran[1] === 'undefined'
    && s.formulas === 0 && s.tex === 6 && s.note.includes('못해') && seen.requests.length === 1, [ran, s, seen.requests]);
  await ctx.close();

  // MathJax is there, the files it fetches for single commands are not
  ({ ctx, page, seen } = await open(browser, { online: true }));
  await load(page, path.join(FIXTURES, 'extensions.md'), 7);
  s = await state(page);
  const parts = seen.requests.filter(u => !MATHJAX_URL.test(u));
  check('when the file for a command does not come the other formulas are still typeset',
    s.formulas === 7 && s.tex === 0 && s.note !== '' && parts.length > 0, [s, seen.requests]);
  check('MathJax fetches such files from its own release only',
    parts.every(u => u.startsWith(MATHJAX_FILES)), seen.requests);
  await ctx.close();
}

// The name of the opened file is text too.
async function fileName(browser, tmp) {
  const name = "<img src=missing-fn.png onerror=__pwn('file-name')>.md";
  try {
    fs.writeFileSync(path.join(tmp, name), '# Named\n\nText.\n');
  } catch (e) {
    console.log('skip the file name check: this system cannot store ' + name);
    return;
  }
  const { ctx, page, seen } = await open(browser);
  await load(page, path.join(tmp, name));
  const r = await page.evaluate(() => [document.querySelector('.fname').textContent, document.querySelectorAll('.toolbar img').length]);
  check('a file name with markup in it is shown as text', r[0] === name && r[1] === 0 && seen.fired.size === 0, [r, [...seen.fired]]);
  await ctx.close();
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'mdv-universal-'));
  const browser = await chromium.launch();
  try {
    await hostile(browser, tmp);
    await formatting(browser, tmp);
    await anchors(browser, tmp);
    await pictures(browser, tmp);
    await tasks(browser);
    await shape(browser);
    await math(browser, tmp);
    await network(browser, tmp);
    await fileName(browser, tmp);
  } finally {
    await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  console.log(failed ? failed + ' check(s) failed' : 'all checks passed');
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
