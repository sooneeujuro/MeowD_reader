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
  'import sys, webbrowser',
  'sys.path.insert(0, sys.argv[1])',
  'import md_view',
  'webbrowser.open = lambda *a, **k: True',
  'sys.exit(md_view.main(sys.argv[2:]))',
].join('\n');

let failed = 0;
function check(name, ok, detail) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok || detail === undefined ? '' : ' -- ' + JSON.stringify(detail)));
  if (!ok) failed++;
}

// Render one markdown file; returns the path of the HTML the viewer wrote.
function render(tmp, mdFile) {
  const env = Object.assign({}, process.env, { TMPDIR: tmp, TEMP: tmp, TMP: tmp, PYTHONDONTWRITEBYTECODE: '1' });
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
  const seen = { requests: [], errors: [] };
  await ctx.route(/^https?:/, route => { seen.requests.push(route.request().url()); route.abort(); });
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

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'mdv-smoke-'));
  const browser = await chromium.launch();
  try {
    await anchors(browser, tmp);
    await tasks(browser, tmp);
  } finally {
    await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  console.log(failed ? failed + ' check(s) failed' : 'all checks passed');
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
