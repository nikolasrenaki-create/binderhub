// Help and order pages, boxes and packs, and "Sold here" on the card page (demo mode).
// Run: node tests/e2e/trust.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
import { createRequire } from 'node:module';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium, devices } = createRequire(import.meta.url)('playwright');
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.webp': 'image/webp' };
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(new URL(req.url, 'http://x').pathname), f = path.join(ROOT, u === '/' ? 'index.html' : u);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end() }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}/`, SHOTS = process.env.SHOTS;
let fails = 0;
const check = (ok, m) => { if (ok) console.log('PASS', m); else { console.error('FAIL', m); fails++ } };

async function run(browser, view, opts, lang, theme, full) {
  const page = await (await browser.newContext(opts)).newPage(), say = m => `${view} ${lang}: ${m}`;
  page.on('pageerror', e => check(false, say('page error ' + e.message)));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: `window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};` }));
  if (!SHOTS) await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(([l, t]) => { localStorage.setItem('bh-g', 'yugioh'); localStorage.setItem('bh-lang', l); localStorage.setItem('bh-theme', t); localStorage.setItem('bh-i18n-miss', '1'); window.BH_TEST = {} }, [lang, theme]);
  const shot = async n => { if (SHOTS) { await page.waitForTimeout(700); await page.screenshot({ path: `${SHOTS}/t-${view}-${lang}-${n}.png` }) } };
  const go = async (h, sel) => { await page.waitForFunction(() => !(history.state && history.state.bhDlg)); await page.waitForTimeout(300); /* closing a window takes its Back step off first */ await page.evaluate(h => { location.hash = h }, h); await page.waitForSelector(sel) };
  await page.goto(base + '#info/help'); await page.waitForSelector('[data-p=help] h1', { state: 'visible' });
  check(await page.locator('[data-p=help] [data-pay="1"]:not(.hide)').count() === 0 && await page.locator('[data-p=help] [data-pay="0"]:not(.hide)').count() === 2, say('without card payments the help page does not promise them'));
  await page.locator('[data-p=help] summary').nth(1).click(); await shot('help');
  await page.evaluate(() => document.querySelectorAll('[data-p=help] details').forEach(d => { d.open = true }));
  await go('info/orders', '[data-p=orders] .steps'); await shot('orders');
  check(await page.locator('[data-p=orders] [data-pay="0"]').isVisible() && await page.locator('[data-p=orders] [data-pay="1"]').isHidden(), say('the order page says who holds the money today'));
  await page.waitForFunction(() => window.BH && document.querySelector('#v-cards'));
  await page.evaluate(async () => {
    const B = window.BH;
    await B.signUp({ email: 'b@example.test', username: 'seller1', password: 'Passw0rd!x9' });
  });
  await go('sell', '.sellm summary'); await page.click('.sellm summary'); await page.click('#boxNew'); await page.waitForSelector('#boxDlg:not(.hide)');
  await page.fill('#boxN', 'Quarter Century Bonanza'); await page.click('#boxGo');
  check(await page.locator('#boxMsg').innerText() !== '', say('a missing price is asked for'));
  await page.fill('#boxP', '79.90'); await page.click('#boxGo'); await page.waitForSelector('#boxPost:not(.hide)'); check(true, say('a seller without postage for it is told'));
  await page.selectOption('#boxK', 'tin'); check(await page.inputValue('#boxW') === '600', say('the usual weight is filled in for the kind'));
  await page.selectOption('#boxK', 'box');
  await page.setInputFiles('#boxPh input[type=file]', path.join(ROOT, 'icons/icon-512.png')); await page.waitForSelector('#boxPh [data-phx]'); await shot('form');
  await page.click('#boxGo'); await page.waitForSelector('#lotV:not(.hide) .lotp');
  const box = await page.locator('#lotVB').innerText(); check(!/450/.test(box), say('a box is not shown as 450 cards')); await shot('box');
  if (lang === 'en') check(/Booster box/.test(box) && /Sealed/.test(box), say('it says what it is and that it is sealed'));
  await page.click('#lotV [data-close]');
  await go('cards/sealed', '#catGrid [data-lot]'); check(await page.locator('#catGrid [data-lot]').count() === 1, say('it is under Boxes and packs')); await page.waitForTimeout(400);
  check(await page.evaluate(() => { const r = document.querySelector('#catSub [aria-current]').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth }), say('its button is fully in view')); await shot('list');
  if (full) {
    await go('cards/lots', '#catGrid .empty'); check(true, say('and not among the lots'));
    // a buyer: the cart counts one item, and the postage uses its weight
    await page.evaluate(async () => { const B = window.BH; await B.signOut(); await B.signUp({ email: 'c@example.test', username: 'buyer1', password: 'Passw0rd!x9' }) });
    await go('cards/sealed', '#catGrid [data-lot]'); await page.click('#catGrid [data-lot]'); await page.click('[data-lcart]'); await page.click('#lotV [data-close]');
    await go('cart', '#cartBody .total'); const tot = await page.locator('#cartBody .total').innerText();
    check(!/450/.test(tot) && /(^|\D)1 /.test(tot), say('the cart counts it as one item')); check(await page.locator('#cartBody a[href="#info/orders"]').count() === 1, say('the cart links to the order help')); await shot('cart');
  }
  // four finished sales of the first card, by three buyers
  await go('cards/all', '#grid .tile'); await page.waitForFunction(() => window.BH_TEST.search().results.length > 0);
  await page.evaluate(() => { const s = window.BH_TEST.search(), i = +document.querySelector('#grid .tile').dataset.i, K = 'bh-demo-db', db = JSON.parse(localStorage.getItem(K)), c = s.card(i);
    [['x1', 3.5], ['x2', 3], ['x3', 3.25], ['x1', 3.25]].forEach(([b, p], n) => db.orders.push({ id: 900 + n, buyer_id: b, seller_id: 'sx', game: 'yugioh', card_key: s.key(i), card_name: c[0], condition: 'NM', language: 'EN', foil: false, unit_price: p, quantity: 1, total: p, status: 'received', created_at: new Date(Date.now() - (n + 1) * 864e5).toISOString() }));
    localStorage.setItem(K, JSON.stringify(db)) });
  await page.locator('#grid .tile').first().click();
  await page.waitForSelector('#dSold:not(.hide)'); check(/3[.,]25/.test(await page.locator('#dSold summary').innerText()), say('the card page shows what it sold for here')); await page.click('#dSold summary'); await page.locator('#dSold').scrollIntoViewIfNeeded(); await shot('sold');
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), say('nothing sticks out sideways'));
  if (lang !== 'en') { const m = await page.evaluate(() => [...(window.__i18nMiss || [])]); if (process.env.MISS) console.log(lang, JSON.stringify(m));
    const bad = m.filter(x => /[a-z]{3} [a-z]{2}/.test(x) && /box|pack|seal|sold|refund|seller|parcel|help|pay/i.test(x)); check(!bad.length, say('every new text is translated' + (bad.length ? ': ' + bad.slice(0, 6).join(' | ') : ''))) }
}
const browser = await chromium.launch();
const P = devices['Pixel 7'], D = { viewport: { width: 1366, height: 900 } };
try { for (const part of [[['desktop', D, 'en', 'dark', 1], ['phone', P, 'de', 'light', 1], ['phone', P, 'el', 'dark']], [['phone', P, 'fr', 'light'], ['phone', P, 'it', 'dark'], ['desktop', D, 'es', 'light']]]) await Promise.all(part.map(a => run(browser, ...a))) }
catch (e) { check(false, e.message.split('\n').slice(0, 5).join(' ')) }
finally { await browser.close(); server.close() }
process.exit(fails ? 1 : 0);
