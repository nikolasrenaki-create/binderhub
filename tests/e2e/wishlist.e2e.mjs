// Wishlist: each wish has its own options, and the list and the seller finder follow them (demo mode).
// Run: node tests/e2e/wishlist.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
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

async function run(browser, view, opts, lang, theme) {
  const page = await (await browser.newContext(opts)).newPage(), say = m => `${view}: ${m}`;
  page.on('pageerror', e => check(false, say('page error ' + e.message)));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  if (!SHOTS) await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(([l, t]) => { localStorage.setItem('bh-g', 'yugioh'); localStorage.setItem('bh-lang', l); localStorage.setItem('bh-theme', t); window.BH_TEST = {} }, [lang, theme]);
  await page.goto(base + '#cards/all');
  await page.waitForFunction(() => { try { return window.BH_TEST.search().results.length > 0 } catch (e) { return false } }, null, { timeout: 60000 });
  await page.evaluate(async () => {
    const B = window.BH, K = 'bh-demo-db', read = () => JSON.parse(localStorage.getItem(K));
    /* stand-in until js/backend.js has the options of a wish (the same shapes); it steps aside once wishOffers() is there */
    if (!B.wishOffers) {
      const OPT = ['any_print', 'qty', 'min_cond', 'lang'], X = {}, id = (g, k) => g + '|' + k, up = B.updateWish.bind(B), list = B.wishlist.bind(B);
      B.updateWish = async (g, k, p) => { await up(g, k, p); X[id(g, k)] = { ...X[id(g, k)], ...Object.fromEntries(OPT.filter(o => o in p).map(o => [o, p[o]])) } };
      B.wishlist = async () => (await list()).map(w => ({ any_print: false, qty: 1, min_cond: null, lang: null, ...w, ...X[id(w.game, w.card_key)] }));
      B.wishOffers = async () => { const C = ['MT', 'NM', 'EX', 'GD', 'LP', 'PL', 'PO'], out = {}, me = B.user().id;
        for (const w of await B.wishlist()) { const L = read().listings.filter(l => l.seller_id !== me && l.game === w.game && (w.any_print ? l.card_name === w.card_name : l.card_key === w.card_key) && (!w.min_cond || C.indexOf(l.condition) <= C.indexOf(w.min_cond)) && (!w.lang || l.language === w.lang)), F = L.filter(l => w.max_price == null || l.price <= w.max_price), m = a => a.length ? Math.min(...a.map(l => l.price)) : null;
          out[id(w.game, w.card_key)] = { min: m(F), n: F.length, low: m(L) } } return out };
    }
    await B.signUp({ email: 'b@example.test', username: 'buyer1', password: 'Passw0rd!x9', country: 'DE', agree: true, age: true, terms: true });
  });
  await page.fill('#cq', 'accesscode talker');
  await page.waitForFunction(() => { const s = window.BH_TEST.search(); return s.results.length > 3 && s.results.every(i => /accesscode talker/i.test(s.card(i)[0])) }, null, { timeout: 30000 });
  // sellers list printing A (worn; German) and printing B (near mint, English)
  const c = await page.evaluate(() => { const s = window.BH_TEST.search(), [a, b] = s.results, K = 'bh-demo-db', db = JSON.parse(localStorage.getItem(K));
    const L = (id, seller_id, i, condition, language, price, quantity) => ({ id, seller_id, game: 'yugioh', card_key: s.key(i), card_name: s.card(i)[0], condition, language, price, quantity, status: 'active', accepts_offers: true, created_at: new Date().toISOString() });
    for (const n of ['s1', 's2']) db.users.push({ id: n, username: n, email: n + '@example.test', created_at: new Date().toISOString() });
    db.seq = 100; db.listings.push(L(90, 's1', a, 'PL', 'EN', 1, 5), L(91, 's1', a, 'NM', 'DE', 2, 5), L(92, 's2', b, 'NM', 'EN', 3, 2)); localStorage.setItem(K, JSON.stringify(db));
    return { i: a, name: s.card(a)[0], key: s.key(a) } });
  const row = page.locator('.wl li').first(), price = () => row.locator('.p').innerText(), saved = () => page.waitForSelector('#wsDlg', { state: 'hidden' });
  const shot = async n => { if (SHOTS) { await page.waitForTimeout(1500); await page.screenshot({ path: `${SHOTS}/w-${view}-${n}.png` }) } };

  await page.locator(`#grid .tile[data-i="${c.i}"]`).click(); await page.click('#dWish');
  await page.waitForSelector('#dWish[aria-pressed=true]');
  check(await page.locator('#wsDlg').isHidden(), say('the heart saves at once'));
  await page.click('#dWish'); check(await page.locator('#wsT').innerText() === c.name, say('tapped again, it opens the options'));
  await shot('card'); await page.keyboard.press('Escape');
  check(await page.locator('#wsDlg').isHidden() && await page.locator('#dName').isVisible(), say('Escape closes only the options'));
  await page.click('#dClose'); await page.waitForFunction(() => !(history.state && history.state.bhDlg)); await page.waitForTimeout(300); // closing a window takes its Back step off first
  await page.evaluate(() => { location.hash = 'account/wishlist' });
  await row.waitFor({ timeout: 30000 });
  check(/1[.,]00/.test(await price()), say('a plain wish shows the cheapest copy of that printing'));

  await row.click(); await page.selectOption('#wsC', 'NM'); await page.click('#wsGo'); await saved();
  await page.waitForFunction(() => /2[.,]00/.test(document.querySelector('.wl .p').innerText)); check(true, say('NM or better leaves out the worn copy'));
  await row.click(); await page.locator('#wsF [name=wsP][value="1"]').check({ force: true }); await page.selectOption('#wsL', 'EN'); await page.fill('#wsQ', '3'); await page.click('#wsGo'); await saved();
  await page.waitForFunction(() => /3[.,]00/.test(document.querySelector('.wl .p').innerText)); check(true, say('any printing in English finds the other printing'));
  await page.click('#wlGo'); await page.waitForSelector('#dkCart');
  check(/2/.test(await page.locator('#dkCart').innerText()) && /2 \/ 3/.test(await page.locator('#wlOut .kpis').innerText()), say('the finder takes only copies that fit: 2 of the 3 wanted'));
  await shot('find');
  await row.click(); await page.fill('#wsQ', '0'); await page.click('#wsGo');
  check(await page.locator('#wsMsg').innerText() !== '', say('0 copies is refused with a reason'));
  await page.fill('#wsQ', '3'); await page.fill('#wsM', '2.50'); await shot('options'); await page.click('#wsGo'); await saved();
  await page.waitForFunction(() => !document.querySelector('.wl .p .up') && /3[.,]00/.test(document.querySelector('.wl .p').innerText)); check(true, say('above the price limit it says so'));
  await row.click(); await page.fill('#wsM', '3'); await page.click('#wsGo'); await saved();
  await page.waitForSelector('.wl .p .up'); check(true, say('within the price limit it says so')); await shot('list');
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), say('nothing sticks out sideways'));
  await row.click(); await page.click('#wsRm'); await saved(); await page.waitForFunction(() => !document.querySelector('.wl li')); check(true, say('Remove takes it off the list'));
}
const browser = await chromium.launch();
try { await Promise.all([run(browser, 'desktop', { viewport: { width: 1366, height: 900 } }, 'en', 'dark'), run(browser, 'phone', devices['Pixel 7'], 'de', 'light')]) }
catch (e) { check(false, e.message.split('\n').slice(0, 4).join(' ')) }
finally { await browser.close(); server.close() }
process.exit(fails ? 1 : 0);
