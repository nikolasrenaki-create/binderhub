// Simpler pages: the More menu, the Sell page and the phone card page (demo mode).
// Run: node tests/e2e/simple.e2e.mjs   (SHOTS=<dir> saves pictures)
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
  const page = await (await browser.newContext(opts)).newPage(), say = m => `${view} ${lang}: ${m}`, phone = view === 'phone';
  page.on('pageerror', e => check(false, say('page error ' + e.message)));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  if (!SHOTS) await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(([l, t]) => { localStorage.setItem('bh-g', 'magic'); localStorage.setItem('bh-lang', l); localStorage.setItem('bh-theme', t); localStorage.setItem('bh-i18n-miss', '1') }, [lang, theme]);
  const shot = async n => { if (SHOTS) { await page.waitForTimeout(1500); await page.screenshot({ path: `${SHOTS}/s-${view}-${lang}-${n}.png` }) } };
  const links = () => page.evaluate(() => [...document.querySelectorAll('#more2 div a')].filter(a => a.offsetParent).map(a => a.hash));
  await page.goto(base + '#sell'); await page.waitForSelector('#sellF'); await page.waitForFunction(() => window.BH);
  await page.click('#more2 summary'); check((await links()).join() === '#cart/deck,#stores,#info/help', say('signed out, More has three links ' + await links())); await shot('more');
  await page.click('#more2 summary');
  check(await page.locator('#v-sell .pri:visible').count() === 1 && !(await page.locator('#lotNew').isVisible()), say('Sell has one main button')); await shot('sell');
  await page.click('.sellm summary'); check(await page.locator('.sellx > *:visible').count() === 4, say('the other ways to sell open below')); await shot('sell-more');
  await page.evaluate(() => { location.hash = 'cards/all' }); await page.waitForSelector('#grid .tile', { timeout: 40000 }); await page.waitForTimeout(500);
  const key = await page.locator('#grid .tile').first().getAttribute('data-ck');
  await page.locator('#grid .tile').first().click(); await page.waitForSelector('#dMain');
  if (phone) { await page.waitForTimeout(500);
    const full = async () => page.evaluate(() => { const b = document.querySelector('#dbox').getBoundingClientRect(), r = document.querySelector('#dBar').getBoundingClientRect(); return b.width === innerWidth && Math.abs(b.height - innerHeight) < 2 && Math.abs(r.bottom - innerHeight) < 2 });
    check(await full(), say('the card fills the screen with its bar at the bottom'));
    await page.click('#dBarGo'); check(await page.locator('#dSellP').isVisible(), say('no offers: the bar sells')); await page.click('#dSBack'); await shot('card-empty');
    await page.click('#dBarX'); await page.waitForFunction(() => !(history.state && history.state.bhDlg)); await page.waitForTimeout(300);
    await page.evaluate(async key => { const B = window.BH, L = { game: 'magic', card_key: key, card_name: 'Test Card', condition: 'NM', language: 'EN', quantity: 1, accepts_offers: true };
      await B.signUp({ email: 's@example.test', username: 'anna', password: 'Passw0rd!x9' }); await B.saveProfile({ country_code: 'DE', country: 'Germany' }); await B.addListing({ ...L, price: 9 }); await B.addListing({ ...L, price: 4, condition: 'EX' }); await B.signOut();
      await B.signUp({ email: 'b@example.test', username: 'buyer', password: 'Passw0rd!x9' }); await B.saveProfile({ country_code: 'DE', country: 'Germany' }) }, key);
    await page.locator('#grid .tile').first().click(); await page.waitForSelector('#dBarP b'); await page.waitForTimeout(500);
    check(/4[.,]00/.test(await page.textContent('#dBarP')) && /EX/.test(await page.textContent('#dBarP')), say('the bar shows the cheapest offer and its condition')); await shot('card');
    await page.evaluate(() => { document.querySelector('#dbox').scrollTop = 600 }); check(await full(), say('the bar stays while scrolling')); await shot('card-scrolled');
    await page.click('#dBarGo'); await page.waitForFunction(() => JSON.parse(localStorage.getItem('bh-cart') || '[]').length === 1); check((await page.evaluate(() => JSON.parse(localStorage.getItem('bh-cart'))[0].price)) == 4, say('it adds that offer to the cart'));
    await page.click('#dBarX'); check(await page.locator('#dlg').isHidden(), say('✕ closes the card'));
    await page.click('#more2 summary'); check((await links()).slice(0, 2).join() === '#stock,#orders', say('signed in, More also has Stock and Orders'));
  } else check(await page.locator('#dBar').isHidden() && await page.locator('#dSellB').isVisible(), say('the card window is as before'));
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), say('nothing sticks out sideways'));
  if (lang !== 'en') { const bad = await page.evaluate(() => [...(window.__i18nMiss || [])].filter(x => /More ways|sell/i.test(x))); check(!bad.length, say('every new text is translated ' + bad.join(' | '))) }
}
const browser = await chromium.launch();
const P = devices['Pixel 7'], D = { viewport: { width: 1366, height: 900 } };
try { for (const part of [[['desktop', D, 'en', 'dark'], ['phone', P, 'el', 'light'], ['phone', P, 'en', 'light']], [['phone', P, 'fr', 'light'], ['phone', P, 'de', 'dark'], ['desktop', D, 'es', 'light'], ['phone', P, 'it', 'dark']]]) await Promise.all(part.map(a => run(browser, ...a))) }
catch (e) { check(false, e.message.split('\n').slice(0, 5).join(' ')) }
finally { await browser.close(); server.close() }
process.exit(fails ? 1 : 0);
