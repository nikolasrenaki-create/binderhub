// A seller raises the price after the buyer has seen it: the purchase is refused and the new price shows (demo mode).
// Run: node tests/e2e/price_seen.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
import { createRequire } from 'node:module';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(import.meta.url)('playwright');
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.webp': 'image/webp' };
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(new URL(req.url, 'http://x').pathname), f = path.join(ROOT, u === '/' ? 'index.html' : u);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end() }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}/`;
let fails = 0;
const check = (ok, m) => { if (ok) console.log('PASS', m); else { console.error('FAIL', m); fails++ } };

const MSGS = ['The price of Test Card is now €20.00. Look at it again before you buy',
  'Until your first parcel arrives you can have up to 150 cards or €1000 on order', 'You can have up to 1500 cards on order. Wait until some are sent'];
async function run(browser, lang) {
  const page = await (await browser.newContext()).newPage(), say = m => `${lang}: ${m}`;
  page.on('pageerror', e => check(false, say('page error ' + e.message)));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(l => { localStorage.setItem('bh-g', 'yugioh'); localStorage.setItem('bh-lang', l) }, lang);
  const user = name => page.evaluate(async name => { const B = window.BH; if (B.user()) await B.signOut();
    if (await B.signUp({ email: name + '@example.test', username: name, password: 'Passw0rd!x9' }).then(() => true)) { await B.saveProfile({ country_code: 'GR', country: 'GR' });
      await B.saveAddress({ name: 'Test Person', line1: 'Street 1', postcode: '10431', city: 'Town' }) } }, name);
  await page.goto(base + '#info/help'); await page.waitForFunction(() => window.BH && document.querySelector('[data-p=help]'));
  if (lang !== 'en') { await page.waitForFunction(() => !document.documentElement.classList.contains('i18n-wait'));
    const left = await page.evaluate(ms => ms.filter(m => BHI18N.t(m) === m), MSGS); check(!left.length, say('the new messages are translated ' + left.join(' | '))) }
  await user('seller');
  await page.evaluate(() => window.BH.addListing({ game: 'yugioh', card_key: 'TEST-1|x', card_name: 'Test Card', condition: 'NM', language: 'EN', price: 1, quantity: 5, accepts_offers: true }));
  await user('buyer');
  await page.evaluate(async () => { const l = (await window.BH.offersForKeys('yugioh', ['TEST-1|x']))[0];
    localStorage.setItem('bh-cart', JSON.stringify([{ id: l.id, qty: 1, price: 1, avail: 5, game: l.game, card_key: l.card_key, card_name: l.card_name, condition: 'NM', language: 'EN', foil: false, seller_id: l.seller_id, seller: 'seller', gone: false }])) });
  await page.reload(); await page.waitForFunction(() => window.BH && window.BH.user());
  await page.evaluate(() => { location.hash = 'cart' }); await page.waitForSelector('#cartGo');
  // the seller raises the price while the cart is open: change it where the demo keeps it, as another browser would
  const raise = p => page.evaluate(p => { for (const k of Object.keys(localStorage)) { let d; try { d = JSON.parse(localStorage.getItem(k)) } catch (e) { continue }
    if (d && Array.isArray(d.listings)) { d.listings.forEach(l => { if (l.card_key === 'TEST-1|x') l.price = p }); localStorage.setItem(k, JSON.stringify(d)) } } }, p);
  await raise(20);
  await page.click('#cartGo'); await page.click('#cartGo');
  await page.waitForFunction(() => /20[.,]00/.test(document.querySelector('#cartBody').innerText));
  check((await page.evaluate(() => window.BH.purchases())).length === 0, say('nothing is bought at the higher price, and the cart shows the new one'));
  await page.waitForSelector('#cartGo'); await page.click('#cartGo'); await page.click('#cartGo');
  await page.waitForFunction(() => location.hash === '#account/purchases');
  check(+(await page.evaluate(() => window.BH.purchases()))[0].unit_price === 20, say('confirmed again, it is bought at the price shown'));
}
const browser = await chromium.launch();
await Promise.all(['en', 'de', 'fr', 'it', 'es', 'el'].map(l => run(browser, l).catch(e => check(false, l + ': ' + e.message.split('\n')[0]))));
await browser.close(); server.close();
console.log(fails ? fails + ' failed' : 'all passed'); process.exit(fails ? 1 : 0);
