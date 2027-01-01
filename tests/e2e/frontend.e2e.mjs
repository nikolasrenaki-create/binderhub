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
  // the published card files hold euro prices (tools/update_prices.py apply); the ones in the repository may still say dollars
  if (/\/data\/\w+\/(cat|first)\.json$/.test(u)) { res.writeHead(200, { 'Content-Type': 'application/json' }); return res.end(fs.readFileSync(f, 'utf8').replace(/"currency": ?"USD"/, '"currency":"EUR"')) }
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
  // the other filters and paging on a search with more than 3,000 results (Yu-Gi-Oh "dragon"), desktop and phone
  for (const view of ['desktop', 'phone']) {
    const { ctx, page, errors } = await open(browser, view, { game: 'yugioh' });
    await loaded(page, 'yugioh');
    await page.fill('#cq', 'dragon');
    await page.waitForFunction(() => window.BH_TEST.search().results.length > 3000, null, { timeout: 30000 });
    await page.keyboard.press('Escape'); await page.locator('#cq').blur(); await page.waitForTimeout(300);
    const res = () => page.evaluate(() => { const s = window.BH_TEST.search(); return s.results.map(i => { const c = s.card(i); return { i, r: c[3], v: c[4], p: c[6] } }) });
    const all = await res();
    // every result can be reached by paging
    await page.evaluate(async n => { const more = document.getElementById('more'); for (let k = 0; k < 200 && document.querySelectorAll('#grid .tile').length < n; k++) { more.click(); await new Promise(r => setTimeout(r, 0)) } }, all.length);
    const tiles = await page.locator('#grid .tile').count();
    const last = await page.locator('#grid .tile').last().getAttribute('data-i');
    check(tiles === all.length && +last === all[all.length - 1].i, `${view}: paging reaches result ${tiles} of ${all.length}`);
    if (await page.locator('#filters').evaluate(e => e.classList.contains('hide'))) await page.click('#fBtn');
    await page.selectOption('#cRar', 'Secret Rare'); await page.waitForTimeout(200);
    let got = await res();
    check(got.length > 0 && got.length < all.length && got.every(x => x.r === 'Secret Rare'), `${view}: rarity filter (${got.length} Secret Rares)`);
    await page.selectOption('#cRar', ''); await page.waitForTimeout(200);
    for (const [so, ok] of [['hi', (a, b) => (a ?? -1) >= (b ?? -1)], ['lo', (a, b) => (a ?? 1e9) <= (b ?? 1e9)]]) {
      await page.selectOption('#cSort', so); await page.waitForTimeout(200);
      got = await res();
      check(got.length === all.length && got.every((x, k) => !k || ok(got[k - 1].p, x.p)), `${view}: sort ${so} keeps all ${got.length} results in order`);
    }
    await page.selectOption('#cSort', 'set'); await page.waitForTimeout(200);
    const band = async k => { await page.click(`#chips [data-pb="${k}"]`); await page.waitForTimeout(200); const r = await res(); await page.click(`#chips [data-pb="${k}"]`); await page.waitForTimeout(200); return r };
    const u1 = await band('u1'), b1 = await band('b1');
    const maxU1 = Math.max(...u1.map(x => x.p)), minB1 = Math.min(...b1.map(x => x.p));
    check(u1.length && b1.length && u1.every(x => x.p != null) && maxU1 < minB1, `${view}: price bands split the results (${u1.length} under €1, ${b1.length} €1–10)`);
    await page.selectOption('#cVar', '*'); await page.waitForTimeout(200);
    got = await res();
    check(got.every(x => x.v) && got.length === all.filter(x => x.v).length, `${view}: special versions only (${got.length})`);
    await page.selectOption('#cVar', '-'); await page.waitForTimeout(200);
    const reg = await res();
    check(reg.every(x => !x.v) && reg.length + got.length === all.length, `${view}: regular versions only (${reg.length})`);
    check((await res()).length === reg.length && (await page.locator('#cN').textContent()).includes('results'), `${view}: the count line follows the filters`);
    check(!errors.length, `no page errors${errors.length ? ': ' + errors.join(' | ') : ''}`);
    await ctx.close();
  }
  // BH-13: Greek. A slow download shows a loading line, then the page in Greek; a failed one says so with a retry
  {
    const { ctx, page } = await open(browser, 'desktop', { lang: 'el', i18n: async r => { await new Promise(x => setTimeout(x, 1200)); r.continue() } });
    await page.waitForTimeout(500);
    const msg = await page.evaluate(() => document.documentElement.classList.contains('i18n-wait') && getComputedStyle(document.documentElement, '::after').content);
    check(msg === '"Φόρτωση…"', `BH-13 loading line while the words arrive (${msg})`);
    await page.waitForFunction(() => !document.documentElement.classList.contains('i18n-wait'), null, { timeout: 5000 });
    const head = await page.locator('#cats a[data-cat="popular"]').textContent();
    check(head === 'Δημοφιλή', `BH-13 header in Greek as soon as the page shows (${head})`);
    check(await page.locator('#i18nNote').count() === 0, 'BH-13 no notice once loaded');
    await ctx.close();
  }
  // switching language in the page: English -> Greek -> English, no failed requests
  {
    const { ctx, page, failed, errors } = await open(browser, 'phone', { game: 'dbsfw' });
    await loaded(page, 'dbsfw');
    const head = () => page.locator('#cats a[data-cat="popular"]').textContent();
    const en = await head();
    const pick = async l => { await Promise.all([page.waitForNavigation(), page.evaluate(l => { const s = document.querySelector('.langsel'); s.value = l; s.dispatchEvent(new Event('change')) }, l)]); await page.waitForFunction(() => !document.documentElement.classList.contains('i18n-wait'), null, { timeout: 10000 }) };
    await pick('el');
    const el = await head();
    await pick('en');
    const back = await head();
    check(en === 'Popular' && el === 'Δημοφιλή' && back === 'Popular', `locale change en -> el -> en (${en} / ${el} / ${back})`);
    check(!failed.length && !errors.length, `locale change: no failed requests or page errors ${failed.concat(errors).join(' | ')}`);
    await ctx.close();
  }
  // merged with main's sell page: a printing waiting for Konami says so, and "Sell this card" opens and closes its page
  for (const view of ['desktop', 'phone']) {
    const { ctx, page, errors } = await open(browser, view, { game: 'yugioh' });
    await loaded(page, 'yugioh');
    await page.fill('#cq', 'WP11-EN007');
    await page.waitForSelector('#grid .tile[data-ck="WP11|WP11-EN007|||0"]', { timeout: 30000 });
    await page.click('#grid .tile[data-ck="WP11|WP11-EN007|||0"]');
    await page.waitForSelector('#dMain', { timeout: 10000 });
    check(/Rarity not confirmed yet/.test(await page.locator('#dMain .facts').textContent()), `${view}: unconfirmed rarity is labelled in the card window`);
    await page.click(view === 'phone' ? '#dBarGo' : '#dSellB');
    check(await page.locator('#dSellP').isVisible() && !(await page.locator('#dMain').isVisible()), `${view}: "Sell this card" opens the sell page`);
    await page.click('#dSBack');
    check(await page.locator('#dMain').isVisible() && !(await page.locator('#dSellP').isVisible()), `${view}: Back returns to the card`);
    check(!errors.length, `${view}: card window without page errors ${errors.join(' | ')}`);
    await ctx.close();
  }
  // misnumbered copies (1 January 2027): stock saved in this browser under a key another card took over moves only when
  // it was saved under the old card's name
  {
    const { ctx, page, errors } = await open(browser, 'desktop', { game: 'yugioh' });
    await loaded(page, 'yugioh');
    const item = (k, name, no) => ({ id: Math.random(), g: 'yugioh', k, name, set: k.split('|')[0], setName: '', no, rar: k.split('|')[2], v: '', cond: 'NM', foil: false, qty: 1, price: 1, listed: false });
    await page.evaluate(st => localStorage.setItem('bh-v3', JSON.stringify({ stock: st, orders: [], keys: [] })), [
      item('BLCR|BLCR-EN013|Secret Rare||0', 'Advanced Crystal Beast Emerald Tortoise', 'BLCR-EN013'),
      item('BLCR|BLCR-EN013|Secret Rare||0', 'Advanced Crystal Beast Topaz Tiger', 'BLCR-EN013'),
      item('SGX3|SGX3-ENA11|Common||0', 'Dark Fusion', 'SGX3-ENA11')]);
    await page.reload();
    await loaded(page, 'yugioh');
    await page.waitForFunction(() => JSON.parse(localStorage.getItem('bh-v3')).stock[0].no === 'BLCR-EN012', null, { timeout: 30000 }).catch(() => {});
    const st = await page.evaluate(() => JSON.parse(localStorage.getItem('bh-v3')).stock.map(x => [x.name, x.k, x.no]));
    check(JSON.stringify(st) === JSON.stringify([
      ['Advanced Crystal Beast Emerald Tortoise', 'BLCR|BLCR-EN012|Secret Rare||0', 'BLCR-EN012'],
      ['Advanced Crystal Beast Topaz Tiger', 'BLCR|BLCR-EN013|Secret Rare||0', 'BLCR-EN013'],
      ['Dark Fusion', 'SGX3|SGX3-ENA13|Common||0', 'SGX3-ENA13']]), `misnumbered copies: browser stock follows the card, today's card stays (${JSON.stringify(st)})`);
    check(!errors.length, `misnumbered copies: no page errors ${errors.join(' | ')}`);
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
