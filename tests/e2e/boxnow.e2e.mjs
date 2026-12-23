// BOX NOW for sellers in Greece: add it, buy with it, send the locker, track the parcel (demo mode).
// Run: node tests/e2e/boxnow.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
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
  const page = await (await browser.newContext(opts)).newPage(), say = m => `${view} ${lang}: ${m}`;
  page.on('pageerror', e => check(false, say('page error ' + e.message)));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  if (!SHOTS) await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(([l, t]) => { localStorage.setItem('bh-g', 'yugioh'); localStorage.setItem('bh-lang', l); localStorage.setItem('bh-theme', t); localStorage.setItem('bh-i18n-miss', '1') }, [lang, theme]);
  const shot = async n => { if (SHOTS) { await page.waitForTimeout(700); await page.screenshot({ path: `${SHOTS}/b-${view}-${lang}-${n}.png` }) } };
  const go = async (h, sel) => { await page.waitForFunction(() => !(history.state && history.state.bhDlg)); await page.waitForTimeout(300); await page.evaluate(h => { location.hash = h }, h); await page.waitForSelector(sel) };
  const user = (name, cc) => page.evaluate(async ([name, cc]) => { const B = window.BH; if (B.user()) await B.signOut();
    await B.signUp({ email: name + '@example.test', username: name, password: 'Passw0rd!x9' }); await B.saveProfile({ country_code: cc, country: cc });
    await B.saveAddress({ name: 'Test Person', line1: 'Street 1', postcode: '10431', city: 'Town' }) }, [name, cc]);
  await page.goto(base + '#info/help'); await page.waitForFunction(() => window.BH && document.querySelector('[data-p=help]'));

  await user('german', 'DE'); await go('account/shipping', '#ownAdd'); check(await page.locator('#ownBN').count() === 0, say('only sellers in Greece see it'));
  await go('cards/popular', '#cats'); await user('greek', 'GR'); await go('account/shipping', '#ownBN');
  await page.click('#ownBN'); check(await page.locator('[data-own]').count() === 2 && await page.locator('#ownBN').isHidden() && await page.locator('#bnNote').isVisible(), say('one tap adds both sizes and asks to check the prices'));
  check(await page.locator('#shipF select[data-of=zones] option[value=world], #shipF optgroup[label="Outside Europe"]').count() === 0 && await page.locator('#shipPrev th').count() === 5, say('postage is for Europe only'));
  await page.locator('#bnNote').scrollIntoViewIfNeeded(); await shot('seller');
  if (lang !== 'en') { const L = await page.evaluate(() => ['Binderhub is for buyers and sellers in Europe only', 'greek: Binderhub is for buyers and sellers in Europe only'].filter(x => BHI18N.t(x) === x)); check(!L.length, say('the Europe-only messages are translated ' + L.join(' | '))) }
  await page.click('#shipF button[type=submit]'); await page.waitForSelector('#shipMsg.okm, #shipF .okm');
  await page.evaluate(() => window.BH.addListing({ game: 'yugioh', card_key: 'TEST-1|x', card_name: 'Test Card', condition: 'NM', language: 'EN', price: 0.3, quantity: 200, accepts_offers: true }));

  await go('cards/popular', '#cats'); await user('buyer', 'GR');
  // 100 cards: for a few cards ELTA's letter price is lower than BOX NOW, and the cart picks the cheapest
  await page.evaluate(async () => { const l = (await window.BH.offersForKeys('yugioh', ['TEST-1|x']))[0]; localStorage.setItem('bh-cart', JSON.stringify([{ id: l.id, qty: 100, price: l.price, avail: 200, game: l.game, card_key: l.card_key, card_name: l.card_name, condition: 'NM', language: 'EN', foil: false, seller_id: l.seller_id, seller: 'greek' }])); localStorage.setItem('bh-shipto', 'GR') });
  await page.reload(); await page.waitForFunction(() => window.BH && window.BH.user()); await go('cart', '#cartBody .total');
  const cart = await page.locator('#cartBody').innerText();
  check(/BOX NOW S/.test(cart) && /3[.,]00/.test(cart) && /locker|casier|taquilla/i.test(cart), say('the cart shows BOX NOW, its price and that it goes to a locker')); await shot('cart');
  await page.evaluate(async () => { const c = JSON.parse(localStorage.getItem('bh-cart')); await window.BH.buyCart([{ listing_id: c[0].id, qty: 100 }]) });
  await go('account/purchases', '[data-bn]'); await shot('order'); await page.click('[data-bn]');
  await page.waitForFunction(() => /^BOX NOW\n/.test(document.querySelector('#msgIn').value)); check(true, say('“Send your locker” opens a ready message')); await shot('message');
  await page.fill('#msgIn', 'BOX NOW\nLocker: 1234'); await page.click('#msgSend'); await page.waitForSelector('#msgList .mb.me'); await page.click('#msgClose');

  await page.waitForTimeout(300); await page.evaluate(async () => { await window.BH.signOut(); await window.BH.signIn({ email: 'greek@example.test', password: 'Passw0rd!x9' }) });
  await go('orders', '[data-os=shipped]'); await page.click('[data-os=shipped]'); await page.waitForSelector('#shipDlg:not(.hide)');
  check(await page.inputValue('#shipCar') === 'boxnow', say('BOX NOW is chosen as the carrier when it ships'));
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), say('nothing sticks out sideways'));
  if (lang !== 'en') { const bad = await page.evaluate(() => [...(window.__i18nMiss || [])].filter(x => /your locker|a BOX NOW locker|Phone:|Add BOX|Europe|untick/i.test(x))); check(!bad.length, say('every new text is translated ' + bad.join(' | '))) }
}
const browser = await chromium.launch();
const P = devices['Pixel 7'], D = { viewport: { width: 1366, height: 900 } };
try { for (const part of [[['desktop', D, 'en', 'dark'], ['phone', P, 'el', 'light'], ['phone', P, 'de', 'dark']], [['phone', P, 'fr', 'light'], ['phone', P, 'it', 'dark'], ['desktop', D, 'es', 'light']]]) await Promise.all(part.map(a => run(browser, ...a))) }
catch (e) { check(false, e.message.split('\n').slice(0, 5).join(' ')) }
finally { await browser.close(); server.close() }
process.exit(fails ? 1 : 0);
