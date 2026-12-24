// Browser smoke test for the native viewer: renders tests/fixtures/*.md through
// md_view.main() (everything the launcher does except opening a browser) and
// opens the result from file:// in headless Chromium.
//
//   node tests/native_smoke.js
//
// Needs a Python with the packages of tests/requirements.txt (set PYTHON to
// choose the interpreter) and the `playwright` npm package with Chromium.

const { chromium } = require('playwright');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const FIXTURES = path.join(__dirname, 'fixtures');
const PYTHON = process.env.PYTHON || 'python3';
const DRIVER = [
  'import os, sys, webbrowser',
  'sys.path.insert(0, sys.argv[1])',
  'import md_view',
  'webbrowser.open = lambda *a, **k: True',
  // lets a test look at the content security policy on its own: math is put
  // back as before, but nothing is filtered
  "if os.environ.get('MDV_SMOKE_NO_SANITIZER'):",
  "    md_view._sanitize_html = lambda text, math=None: getattr(math, 'resolve', math)(text, False) if math else text",
  'sys.exit(md_view.main(sys.argv[2:]))',
].join('\n');

let failed = 0;
function check(name, ok, detail) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok || detail === undefined ? '' : ' -- ' + JSON.stringify(detail)));
  if (!ok) failed++;
}

// Render one markdown file; returns the path of the HTML the viewer wrote.
function render(tmp, mdFile, extraEnv) {
  const env = Object.assign({}, process.env, { TMPDIR: tmp, TEMP: tmp, TMP: tmp, PYTHONDONTWRITEBYTECODE: '1' }, extraEnv);
  const out = path.join(tmp, 'md-viewer');
  fs.rmSync(out, { recursive: true, force: true });
  const r = spawnSync(PYTHON, ['-c', DRIVER, ROOT, mdFile], { env, encoding: 'utf8' });
  if (r.error || r.status !== 0) {
    console.error('could not render ' + mdFile + ' with ' + PYTHON + ': ' + (r.error || r.stderr));
    console.error('install tests/requirements.txt or point PYTHON at an interpreter that has it');
    process.exit(2);
  }
  const files = fs.readdirSync(out).filter(f => f.endsWith('.html'));
  return path.join(out, files[0]);
}

async function open(browser, htmlFile) {
  const ctx = await browser.newContext({ viewport: { width: 1100, height: 500 } });
  const seen = { requests: [], errors: [], fired: new Set(), blocked: [] };
  await ctx.route(/^https?:/, route => { seen.requests.push(route.request().url()); route.abort(); });
  // tests/fixtures/hostile.md calls __pwn('name') from everything that should not run
  await ctx.exposeBinding('__pwn', (source, name) => { seen.fired.add(String(name)); });
  await ctx.exposeBinding('__blocked', (source, directive) => { seen.blocked.push(directive); });
  await ctx.addInitScript(() => document.addEventListener('securitypolicyviolation', e => window.__blocked(e.violatedDirective)));
  const page = await ctx.newPage();
  page.on('pageerror', e => seen.errors.push(String(e)));
  const url = 'file://' + htmlFile;
  await page.goto(url);
  await page.waitForTimeout(500);
  return { ctx, page, seen, url };
}

const inViewer = page => page.evaluate(() => !!document.getElementById('mdv-edit-btn')).catch(() => false);

async function anchors(browser, tmp) {
  const { ctx, page, seen, url } = await open(browser, render(tmp, path.join(FIXTURES, 'sample.md')));
  const ids = await page.evaluate(() => [...document.querySelectorAll('.md-body h1,.md-body h2,.md-body h3')].map(h => h.id));
  check('headings carry readable ids', ids.join(' ') === '한글-제목-하나 둘째-제목 english-heading 셋째-h3-제목', ids);

  // Click a link of the document; report whether the viewer page survived and how far it scrolled.
  async function follow(selector) {
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.click(selector);
    await page.waitForTimeout(900);
    const r = { stayed: await inViewer(page), y: await page.evaluate(() => window.scrollY).catch(() => -1) };
    if (!r.stayed) { await page.goto(url); await page.waitForTimeout(300); }
    return r;
  }
  const link = text => '.md-body a:text-is("' + text + '")';
  let r = await follow(link('한글 앵커로 이동'));
  check('a Korean #anchor scrolls inside the document', r.stayed && r.y > 0, r);
  r = await follow(link('영문 앵커'));
  check('an English #anchor scrolls inside the document', r.stayed && r.y > 0, r);
  r = await follow(link('없는 앵커'));
  check('an #anchor without a target does not leave the document', r.stayed, r);
  r = await follow(link('맨 위로'));
  check('a bare # link does not leave the document', r.stayed, r);
  r = await follow('.toc-col a >> nth=2');
  check('the sidebar scrolls to its heading', r.stayed && r.y > 0, r);
  check('no script errors', seen.errors.length === 0, seen.errors);
  check('no network requests', seen.requests.length === 0, seen.requests);
  await ctx.close();
}

async function tasks(browser, tmp) {
  const { ctx, page } = await open(browser, render(tmp, path.join(FIXTURES, 'tasks.md')));
  const r = await page.evaluate(() => {
    const items = [...document.querySelectorAll('.md-body li.task')];
    return {
      boxes: items.filter(li => li.querySelector('input[type=checkbox][disabled]')).length,
      checked: document.querySelectorAll('.md-body li.task input:checked').length,
      bullets: items.map(li => getComputedStyle(li).listStyleType).filter(s => s !== 'none'),
      plain: document.querySelectorAll('.md-body li:not(.task)').length,
      text: document.querySelector('.md-body').innerText,
    };
  });
  check('tight, loose and numbered task items all get a checkbox', r.boxes === 6 && r.checked === 2 && r.plain === 2, r);
  check('task items have no list bullet', r.bullets.length === 0, r.bullets);
  check('no "[ ]" marker is left in the text', !/\[[ xX]\]/.test(r.text), r.text);
  await ctx.close();
}

// Send pointer, focus and load events to everything the document contributed,
// then click its links and controls one at a time (a later navigation would
// cancel one that is still pending).
async function provoke(page) {
  await page.evaluate(() => {
    for (const el of document.querySelectorAll('.md-body *'))
      for (const type of ['mouseover', 'pointerover', 'focus', 'toggle', 'error', 'load'])
        el.dispatchEvent(new Event(type, { bubbles: true }));
  });
  const clickable = '.md-body a, .md-body button, .md-body summary, .md-body div, .md-body h3, .md-body x-unknown';
  const count = await page.evaluate(sel => document.querySelectorAll(sel).length, clickable);
  for (let i = 0; i < count; i++) {
    await page.evaluate(([sel, i]) => {
      const el = document.querySelectorAll(sel)[i];
      if (el) el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
    }, [clickable, i]).catch(() => {});
    await page.waitForTimeout(30);
  }
  await page.waitForTimeout(300);
}

// What an inline style may still say: a size, a colour, the alignment of text.
const STYLE = /^(?:(?:text-align: (?:left|right|center|justify)|(?:width|height|max-width): (?:auto|0|[\d.]+(?:px|%|em|rem|pt|cm|mm|in|vw|vh))|(?:color|background-color): (?:[a-z]+|#[\da-f]+));(?: (?=.)|$))*$/;

// What a hostile document left in the page. Typeset formulas, the copy buttons
// and the zoom cursor on images are the viewer's own additions.
const leftovers = page => page.evaluate(style => {
  const active = 'script,style,link,meta,base,iframe,object,embed,form,button,textarea,select,svg,math,template,video,audio,marquee,noscript,title,x-unknown';
  const fromDocument = [...document.querySelectorAll('.md-body *, .toc-col *')].filter(el => !el.closest('mjx-container') && !el.matches('button.copy-btn'));
  const attributes = [];
  for (const el of fromDocument) {
    for (const a of el.attributes) {
      const address = a.value.replace(/[\u0000-\u0020]/g, '').toLowerCase();
      if (/^on/i.test(a.name) || ['srcdoc', 'action', 'formaction'].includes(a.name)
          || (a.name === 'style' && !new RegExp(style).test(el.localName === 'img' ? a.value.replace(/ ?cursor: zoom-in;$/, '') : a.value))
          || /^(javascript|vbscript|mdedit):/.test(address)
          || (/^data:/.test(address) && !(a.name === 'src' && /^data:image\//.test(address))))
        attributes.push(el.localName + ' ' + a.name + '=' + a.value.slice(0, 40));
    }
  }
  const body = document.querySelector('.md-body');
  const entity = [...body.querySelectorAll('p[title]')].map(p => p.title);
  return {
    elements: [...new Set(fromDocument.filter(el => el.matches(active)).map(el => el.localName))],
    attributes,
    text: body.innerText,
    entityTitle: entity,
    toolbars: document.querySelectorAll('.toolbar').length,
    bodies: document.querySelectorAll('main').length,
    outside: [...document.body.children].filter(el => !el.matches('.toolbar, .layout, #mdv-zoom, script')).map(el => el.localName),
    zoom: [...document.querySelectorAll('[id="mdv-zoom"]')].map(el => el.className),
    fileColour: getComputedStyle(document.querySelector('.tb-file')).color,
    boxPosition: document.getElementById('styled-box') ? getComputedStyle(document.getElementById('styled-box')).position : 'missing',
    formulas: document.querySelectorAll('.md-body mjx-container').length,
    formulaLinks: document.querySelectorAll('.md-body mjx-container a').length,
  };
}, STYLE.source);

async function hostile(browser, tmp) {
  const fixture = path.join(FIXTURES, 'hostile.md');
  const settle = page => page.waitForFunction(() => document.querySelector('mjx-container'), null, { timeout: 20000 }).catch(() => {});

  // the page as the viewer writes it
  const htmlFile = render(tmp, fixture);
  let { ctx, page, seen } = await open(browser, htmlFile);
  await settle(page);
  await provoke(page);
  const r = await leftovers(page);
  check('nothing in a hostile document runs', seen.fired.size === 0, [...seen.fired].sort());
  check('no active element of it is left', r.elements.length === 0, r.elements);
  check('no event handler, style or script address of it is left', r.attributes.length === 0, r.attributes);
  check('text that only looks like markup is still shown',
    r.text.includes("<img src=missing-w.png onerror=__pwn('inline-code')>")
    && r.text.includes("<img src=missing-x.png onerror=__pwn('entities')>")
    && r.text.includes("<script>__pwn('code-block')</script>")
    && r.entityTitle.includes("<img src=missing-y.png onerror=__pwn('entity-attribute')>"), [r.text.slice(0, 900), r.entityTitle]);
  check('the document stays inside its own part of the page',
    r.toolbars === 1 && r.bodies === 1 && r.outside.length === 0 && r.zoom.join() === 'zoom-overlay', r);
  check('it cannot restyle the viewer', r.fileColour !== 'rgb(1, 2, 3)' && r.boxPosition === 'static', [r.fileColour, r.boxPosition]);
  check('formulas are typeset, without links of the author\'s choosing', r.formulas >= 1 && r.formulaLinks === 0, [r.formulas, r.formulaLinks]);
  check('no script errors on the hostile page', seen.errors.length === 0, seen.errors);
  check('no network requests from the hostile page', seen.requests.length === 0, seen.requests);
  await ctx.close();

  // each of the two defences also holds without the other
  const noPolicy = path.join(path.dirname(htmlFile), 'without-policy.html');
  fs.writeFileSync(noPolicy, fs.readFileSync(htmlFile, 'utf8').replace(/<meta http-equiv="Content-Security-Policy"[^>]*>/, ''));
  ({ ctx, page, seen } = await open(browser, noPolicy));
  await settle(page);
  await provoke(page);
  check('the sanitizer alone stops it (policy removed)', seen.fired.size === 0, [...seen.fired].sort());
  await ctx.close();

  ({ ctx, page, seen } = await open(browser, render(tmp, fixture, { MDV_SMOKE_NO_SANITIZER: '1' })));
  await page.waitForTimeout(1500);
  await provoke(page);
  check('the policy alone stops it (sanitizer bypassed)', seen.fired.size === 0 && seen.blocked.length > 0,
    { fired: [...seen.fired].sort(), blocked: seen.blocked.length });
  await ctx.close();
}

// Ordinary formatting, and the viewer's own controls, under the sanitizer and the policy.
async function formatting(browser, tmp) {
  const { ctx, page, seen } = await open(browser, render(tmp, path.join(FIXTURES, 'formatting.md')));
  await page.waitForFunction(() => document.querySelectorAll('mjx-container').length === 3, null, { timeout: 20000 }).catch(() => {});
  let r = await page.evaluate(() => {
    const body = document.querySelector('.md-body');
    const count = sel => body.querySelectorAll(sel).length;
    return {
      tags: ['br', 'sub', 'sup', 'kbd', 'mark', 'span.note[title]', 'div[align=center]', 'details > summary',
        'table th', 'sup > a.footnote-ref', '.footnote li', 'li.task input', '.codehilite pre code span'].filter(sel => !count(sel)),
      images: [...body.querySelectorAll('img')].map(img => img.naturalWidth),
      styled: [body.querySelector('img[style*=width]'), body.querySelector('span[style*=color]')].map(el => el
        ? [el.getAttribute('style'), el.getBoundingClientRect().width, getComputedStyle(el).color, getComputedStyle(el).backgroundColor].join(' / ') : 'missing'),
      align: getComputedStyle(body.querySelector('td:last-child')).textAlign,
      code: [...body.querySelectorAll('code')].map(c => c.textContent.trim()),
      formulas: count('mjx-container'),
      rawMath: /\\[(\[]/.test(body.innerText),
      detailsOpen: body.querySelector('details').open,
    };
  });
  check('ordinary formatting tags survive', r.tags.length === 0, r.tags);
  check('an image next to the file and those inside the document load', r.images.join() === '48,24,24', r.images);
  check('an inline style keeps the size of a picture and the colour of text', r.styled[0].startsWith('width: 60px; cursor: zoom-in; / 60 / ')
    && r.styled[1].startsWith('color: red; background-color: #ffee00; / ') && r.styled[1].endsWith(' / rgb(255, 0, 0) / rgb(255, 238, 0)'), r.styled);
  check('table alignment is kept', r.align === 'right', r.align);
  check('angle brackets in code stay text', r.code.join('|') === 'a < b && c > d|<p class="x">꺾쇠 &amp; 태그</p>', r.code);
  check('formulas with < and > are typeset', r.formulas === 3 && !r.rawMath, [r.formulas, r.rawMath]);

  // the toolbar and the page's own scripts still work
  await page.click('.md-body summary');
  await page.click('.tb-btn >> nth=2');
  await page.click('.tb-btn >> nth=0');
  await page.click('.md-body img >> nth=0');
  r = await page.evaluate(() => ({
    detailsOpen: document.querySelector('.md-body details').open,
    theme: document.documentElement.getAttribute('data-theme'),
    tocHidden: document.body.classList.contains('toc-hidden'),
    zoom: getComputedStyle(document.getElementById('mdv-zoom')).display,
    copyButtons: document.querySelectorAll('.md-body pre .copy-btn').length,
  }));
  check('details open, the theme and contents buttons work, images zoom, code has a copy button',
    r.detailsOpen && /^(dark|light)$/.test(r.theme) && r.tocHidden && r.zoom === 'flex' && r.copyButtons === 1, r);
  await page.click('#mdv-zoom');
  await page.click('.tb-btn >> nth=1');
  await page.waitForTimeout(1800);
  const toast = await page.evaluate(() => { const t = document.getElementById('mdv-toast'); return t ? getComputedStyle(t).display : 'missing'; });
  check('the edit button reacts (no editor here, so it explains)', toast === 'block', toast);
  check('the policy blocks nothing of the viewer itself', seen.blocked.length === 0, seen.blocked);
  check('no script errors on an ordinary page', seen.errors.length === 0, seen.errors);
  check('no network requests from an ordinary page', seen.requests.length === 0, seen.requests);
  await ctx.close();
}

// Commands of TeX extensions that are not bundled (\\boldsymbol, \\color,
// \\cancel, \\require) must not stop the other formulas from being typeset.
async function extensions(browser, tmp) {
  const { ctx, page, seen } = await open(browser, render(tmp, path.join(FIXTURES, 'extensions.md')));
  await page.waitForFunction(() => document.querySelectorAll('mjx-container').length === 7, null, { timeout: 20000 }).catch(() => {});
  const r = await page.evaluate(() => ({
    formulas: document.querySelectorAll('.md-body mjx-container').length,
    text: document.querySelector('.md-body').innerText,
  }));
  check('formulas are typeset although some use an extension that is not bundled', r.formulas === 7, r);
  check('the unavailable command is shown as it was written', r.text.includes('\\boldsymbol') && !r.text.includes('\\('), r.text);
  check('no script errors and nothing blocked while typesetting', seen.errors.length === 0 && seen.blocked.length === 0, [seen.errors, seen.blocked]);
  await ctx.close();
}

// Math is typeset in running text and left as typed in code, addresses and attributes.
async function math(browser, tmp) {
  const { ctx, page, seen, url } = await open(browser, render(tmp, path.join(FIXTURES, 'math.md')));
  await page.waitForFunction(() => document.querySelectorAll('mjx-container').length >= 7, null, { timeout: 20000 }).catch(() => {});
  const r = await page.evaluate(() => {
    const body = document.querySelector('.md-body');
    return {
      formulas: [body.querySelectorAll('mjx-container').length, document.querySelectorAll('.toc-col mjx-container').length],
      code: [...body.querySelectorAll('code, pre')].filter(el => !el.querySelector('code')).map(el => {
        const copy = el.cloneNode(true);
        copy.querySelectorAll('.copy-btn').forEach(b => b.remove());  // the viewer's own button
        return copy.textContent.trim();
      }),
      href: body.querySelector('a[href^="http"]').getAttribute('href'),
      title: body.querySelector('span[title]').title,
      text: body.innerText,
      ids: [...body.querySelectorAll('h2')].map(h => h.id),
      standIns: /[A-Z]{16}[CDM][a-j]*Z/.test(document.documentElement.outerHTML),
    };
  });
  check('formulas in text and in a heading are typeset', r.formulas.join() === '6,1', r.formulas);
  check('a formula with a space inside both dollars is typeset, one with a space inside one is not',
    r.text.includes('띄어 쓴 수식') && !r.text.includes('$ F') && r.text.includes('한쪽만 띄어 쓴 $a_b $ 는 수식이 아니다.'), r.text.slice(0, 300));
  check('dollars in code stay as typed',
    r.code.join('|') === '$c_d$|$e_f$ ` 백틱|$g_h$|```\n$i_j$\n```|indented $m_n$ code\ncost=\\$5|$o_p$', r.code);
  check('dollars in an address and in an attribute stay as typed',
    r.href === 'http://example.invalid/?a=$b_c$' && r.title === '$j_k$', [r.href, r.title]);
  check('amounts of money and escaped dollars are plain text',
    r.text.includes('file_name costs $3 and other_file costs $4 today') && r.text.includes('price $5 and x_1 then $6')
    && /\$5 에서 [^$]* 까지/.test(r.text) && r.text.includes('디스플레이 수식은 $$ 로 열고 $$ 로 닫는다.'), r.text.slice(-400));
  check('text that looks like a placeholder is untouched and no stand-in is left',
    r.text.includes('MJSTASHM0END 는 그대로 둔다') && !r.standIns, r.standIns);
  check('a heading with math has a readable id', r.ids[r.ids.length - 1] === '둘째-제목-수식-x_i2', r.ids);
  await page.click('.md-body a:text-is("수식이 든 제목으로")');
  await page.waitForTimeout(900);
  const y = await page.evaluate(() => window.scrollY).catch(() => -1);
  check('and a link in the document reaches it', (await inViewer(page)) && y > 0, y);
  check('no script errors on the math page', seen.errors.length === 0, seen.errors);
  await ctx.close();
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'mdv-smoke-'));
  const browser = await chromium.launch();
  try {
    await anchors(browser, tmp);
    await tasks(browser, tmp);
    await hostile(browser, tmp);
    await formatting(browser, tmp);
    await extensions(browser, tmp);
    await math(browser, tmp);
  } finally {
    await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  console.log(failed ? failed + ' check(s) failed' : 'all checks passed');
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
