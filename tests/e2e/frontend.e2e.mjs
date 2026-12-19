// QA audit BH-10, UI-20, BH-12 and BH-13 in the real page, on a desktop and a phone screen (demo mode, no network).
// Run: node tests/e2e/frontend.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
import { createRequire } from 'node:module';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium, devices } = createRequire(import.meta.url)('playwright');
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css', '.webmanifest': 'application/json' };
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(new URL(req.url, 'http://x').pathname), f = path.join(ROOT, u === '/' ? 'index.html' : u);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end() }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}/`;
let fails = 0;
const fail = m => { console.error('FAIL', m); fails++ };
const pass = m => console.log('PASS', m);
const check = (ok, m) => ok ? pass(m) : fail(m);

async function open(browser, view, { lang = 'en', game = 'dbsm', storage = true, i18n } = {}) {
  const ctx = await browser.newContext(view === 'phone' ? devices['Pixel 7'] : { viewport: { width: 1366, height: 900 } });
  const page = await ctx.newPage();
  const errors = [], failed = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('response', r => { if (r.status() >= 400 && r.url().startsWith(base)) failed.push(r.status() + ' ' + r.url().slice(base.length)) });
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  if (i18n) await page.route('**/i18n/*.json*', i18n);
  await page.addInitScript(([lang, game, storage]) => {
    if (!sessionStorage.getItem('bh-e2e')) { localStorage.clear(); localStorage.setItem('bh-g', game); localStorage.setItem('bh-lang', lang); sessionStorage.setItem('bh-e2e', '1') }
    window.BH_TEST = {};
    if (!storage) {          // storage full: every write of the stock fails
      const set = Storage.prototype.setItem;
      Storage.prototype.setItem = function (k, v) { if (k === 'bh-v3') throw new DOMException('quota', 'QuotaExceededError'); return set.call(this, k, v) };
    }
  }, [lang, game, storage]);
  await page.goto(base + '#cards/all');
  return { ctx, page, errors, failed };
}
const loaded = (page, game) => page.waitForFunction(g => { try { const s = window.BH_TEST.search(); return s.game === g && s.results.length > 0 } catch (e) { return false } }, game, { timeout: 60000 });

const browser = await chromium.launch();
try {
  for (const view of ['desktop', 'phone']) {
    console.log(`-- ${view}`);
    // BH-10: both Dragon Ball games load without asking for files they do not have
    {
      const { ctx, page, errors, failed } = await open(browser, view, { game: 'dbsfw' });
      await loaded(page, 'dbsfw');
      await page.evaluate(() => document.querySelector('#games [data-gm="dbsm"]').click());
      await loaded(page, 'dbsm');
      await page.waitForTimeout(3500);           // the idle prefetch of every game's first screen and sprites
      check(!failed.length, `BH-10 no failed requests to the site${failed.length ? ': ' + failed.join(', ') : ''}`);
      check(!errors.length, `no page errors${errors.length ? ': ' + errors.join(' | ') : ''}`);

      // UI-20: every version is offered with its count, a search box narrows the list, and a rare one finds its cards
      if (await page.locator('#filters').evaluate(e => e.classList.contains('hide'))) await page.click('#fBtn');
      const opts = await page.$$eval('#cVar option', os => os.map(o => [o.value, o.textContent]));
      check(opts.length > 300, `UI-20 ${opts.length - 3} versions offered (was 20)`);
      check(await page.locator('#cVarQ').isVisible(), 'UI-20 version search box shown');
      const target = 'Gold-Stamped Shatterfoil';
      const t = opts.find(o => o[0] === target);
      check(t && /\(10\)$/.test(t[1]), `UI-20 "${t && t[1]}" carries its count`);
      await page.fill('#cVarQ', 'shatter');
      const few = await page.$$eval('#cVar option', os => os.map(o => o.value).filter(v => v && v !== '*' && v !== '-'));
      check(few.length > 0 && few.every(v => /shatter/i.test(v)), `UI-20 search narrows to ${few.length} versions`);
      await page.selectOption('#cVar', target);
      await page.waitForTimeout(300);
      const got = await page.evaluate(v => { const s = window.BH_TEST.search(); return s.results.map(i => s.card(i)[4].split(' · ').includes(v)) }, target);
      check(got.length === 10 && got.every(Boolean), `UI-20 "${target}" shows ${got.length} printings from all sets`);
      await ctx.close();
    }
    // BH-12: when the browser refuses to save, the page says so and offers an export
    {
      const { ctx, page, errors } = await open(browser, view, { storage: false });
      await loaded(page, 'dbsm');
      check(await page.locator('#unsaved').isHidden(), 'BH-12 no notice before anything fails');
      await page.locator('#grid .tile').first().click();
      await page.waitForSelector('#aAdd', { state: 'attached' });
      await page.evaluate(() => document.getElementById('aAdd').click());
      await page.waitForSelector('#unsaved:not(.hide)', { timeout: 5000 }).catch(() => {});
      check(await page.locator('#unsaved').isVisible(), 'BH-12 "not saved" notice shown');
      const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 5000 }).catch(() => null), page.click('#unsavedX')]);
      let ok = false;
      if (dl) { const s = JSON.parse(fs.readFileSync(await dl.path(), 'utf8')); ok = s.stock && s.stock.length === 1 }
      check(ok, `BH-12 export holds the unsaved stock (${dl && dl.suggestedFilename()})`);
      check(!errors.length, `no page errors${errors.length ? ': ' + errors.join(' | ') : ''}`);
      await ctx.close();
    }
  }
  // BH-13: Greek. A slow download shows a loading line, then the page in Greek; a failed one says so with a retry
  {
    const { ctx, page } = await open(browser, 'desktop', { lang: 'el', i18n: async r => { await new Promise(x => setTimeout(x, 1200)); r.continue() } });
    await page.waitForTimeout(500);
    const msg = await page.evaluate(() => document.documentElement.classList.contains('i18n-wait') && getComputedStyle(document.documentElement, '::after').content);
    check(msg === '"Φόρτωση…"', `BH-13 loading line while the words arrive (${msg})`);
    await page.waitForFunction(() => !document.documentElement.classList.contains('i18n-wait'), null, { timeout: 5000 });
    const head = await page.locator('#cats a[data-cat="popular"]').textContent();
    check(head === 'Δημοφιλέστερες', `BH-13 header in Greek as soon as the page shows (${head})`);
    check(await page.locator('#i18nNote').count() === 0, 'BH-13 no notice once loaded');
    await ctx.close();
  }
  {
    let calls = 0;
    const { ctx, page } = await open(browser, 'phone', { lang: 'el', i18n: r => { calls++; r.fulfill({ status: 503, body: '' }) } });
    await page.waitForSelector('#i18nNote', { timeout: 5000 }).catch(() => {});
    const note = await page.locator('#i18nNote').textContent().catch(() => '');
    check(/μετάφρασης/.test(note) && await page.locator('#i18nNote button').count() === 1, `BH-13 failure explained with a retry (${note})`);
    check(await page.locator('body').isVisible(), 'BH-13 page still usable (in English)');
    check(calls === 2, `BH-13 one quiet retry, then no more requests (${calls})`);
    await ctx.close();
  }
} finally {
  await browser.close(); server.close();
}
if (fails) { console.error(`${fails} failed`); process.exit(1) }
console.log('all passed');
