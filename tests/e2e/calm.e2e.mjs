// Calmer pages: plain background, search first, one menu, no empty price, a colour for each game (demo mode).
// Run: node tests/e2e/calm.e2e.mjs   (SHOTS=<dir> saves pictures)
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

async function run(browser, view, opts, lang, theme, game) {
  const page = await (await browser.newContext(opts)).newPage(), say = m => `${view} ${lang} ${game}: ${m}`;
  page.on('pageerror', e => check(false, say('page error ' + e.message)));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  if (!SHOTS) await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(([l, t, g]) => { localStorage.setItem('bh-g', g); localStorage.setItem('bh-lang', l); localStorage.setItem('bh-theme', t); localStorage.setItem('bh-i18n-miss', '1') }, [lang, theme, game]);
  const shot = async n => { if (SHOTS) { await page.waitForTimeout(3500); await page.screenshot({ path: `${SHOTS}/c-${view}-${lang}-${n}.png` }) } };
  const top = q => page.evaluate(q => document.querySelector(q).getBoundingClientRect().top, q);
  const plain = () => page.evaluate(() => getComputedStyle(document.querySelector('#bgs .v1')).opacity === '1' && getComputedStyle(document.querySelector('#bgs .v1')).backgroundColor === getComputedStyle(document.body).backgroundColor);
  const go = async (h, q) => { await page.evaluate(h => { location.hash = h }, h); await page.waitForSelector(q, { timeout: 40000 }) };
  await page.goto(base + '#info/help'); await page.waitForFunction(() => window.BH); await page.waitForTimeout(800);
  check(await plain() && await page.locator('.hs').count() === 0, say('Help is plain and loads no background pictures'));
  await go('cards/popular', '#catGrid .tile'); await page.waitForSelector('.hs.on', { state: 'attached', timeout: 30000 });
  check(await top('.search') < await top('#hero') && await top('#hero') < await top('#cats'), say('search comes first')); await shot('home');
  check(await page.locator('#cats a').count() === 4 && await page.locator('#catSub').count() === 0, say('one menu of four'));
  const col = await page.evaluate(() => { const s = getComputedStyle(document.querySelector('#games .on')), n = c => { const [r, g, b] = c.match(/\d+/g).map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4 }); return .2126 * r + .7152 * g + .0722 * b }, a = n(s.backgroundColor), b = n(s.color); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05) });
  check(col >= 4.5, say(`the game's colour is readable (${col.toFixed(1)})`));
  // below the banner the pictures stay on softly while scrolling: always 16%, and grey text is readable on any picture behind it
  const soft = () => page.evaluate(() => { const x = document.createElement('canvas').getContext('2d', { willReadFrequently: true }), rgb = c => { x.clearRect(0, 0, 1, 1); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data].slice(0, 3) };
    const o = q => +getComputedStyle(document.querySelector(q)).opacity, see = (1 - .84 * o('#bgs .v0')) * (1 - o('#bgs .v1')), L = c => c.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4 }).reduce((s, v, k) => s + v * [.2126, .7152, .0722][k], 0);
    const bg = rgb(getComputedStyle(document.body).backgroundColor), mut = L(rgb(getComputedStyle(document.querySelector('#catGrid .tile .sub')).color));
    return { see, ratio: Math.min(...[0, 255].map(p => { const b = L(bg.map(v => v * (1 - see) + p * see)); return (Math.max(b, mut) + .05) / (Math.min(b, mut) + .05) })) } });
  const at = []; for (const y of [0, 60, 120, 200, 700]) { await page.evaluate(y => scrollTo(0, y), y); await page.waitForTimeout(250); at.push(await soft()) }
  check(at.every(a => Math.abs(a.see - .16) < .01), say(`the pictures stay on softly while scrolling (${at.map(a => a.see.toFixed(2)).join(', ')})`));
  check(at.every(a => a.ratio >= 4.5), say(`grey text is readable on any picture (${Math.min(...at.map(a => a.ratio)).toFixed(1)})`)); await shot('home-down');
  const edge = () => page.evaluate(() => { const m = document.querySelector('main'), f = getComputedStyle(m, '::before'); return { own: getComputedStyle(m).borderTopColor, fade: f.content !== 'none' && /gradient/.test(f.maskImage) } }), clear = c => /, 0\)$|\/ 0\)$/.test(c);
  if (view === 'desktop') { const e = await edge(); check(e.fade && clear(e.own), say('on the home page the outline fades in below the banner')) }
  const box = await page.evaluate(() => { const m = document.querySelector('main'), s = getComputedStyle(m), r = m.getBoundingClientRect(); return { line: parseFloat(s.borderTopWidth), fill: s.backgroundImage !== 'none', left: r.left, right: innerWidth - r.right, wide: document.documentElement.scrollWidth > innerWidth } });
  check(view === 'desktop' ? box.line === 1 && box.fill && box.left >= 20 && box.right >= 20 && !box.wide : !box.line && !box.fill && box.left === 0 && !box.wide, say(view === 'desktop' ? 'a soft outline round the page' : 'no outline on phones'));
  await page.evaluate(() => scrollTo(0, 0));
  await go('cards/all', '#grid .tile'); await page.waitForTimeout(500);
  if (view === 'desktop') { const e = await edge(); check(!e.fade && !clear(e.own), say('other pages have the whole outline')) }
  const key = await page.locator('#grid .tile').first().getAttribute('data-ck');
  await page.locator('#grid .tile').first().click(); await page.waitForSelector('#dNone:not(.hide)');
  check(!(await page.locator('#dFromW').isVisible()) && !/^—$/m.test(await page.locator('.prices').innerText()), say('no offers: a button, not a dash')); await shot('none');
  await page.evaluate(async key => { const B = window.BH, L = { game: document.querySelector('#games .on').dataset.gm, card_key: key, card_name: 'Test Card', condition: 'NM', language: 'EN', quantity: 1, accepts_offers: true };
    await B.signUp({ email: 's@example.test', username: 'anna', password: 'Passw0rd!x9' }); await B.saveProfile({ country_code: 'DE', country: 'Germany' }) ; window.__L = L }, key);
  await page.waitForTimeout(400); await page.click('#dTell'); await page.waitForFunction(() => /✓/.test(document.querySelector('#dTell').textContent)); check(true, say('the button puts the card on the wishlist')); await shot('told');
  await page.locator('#dClose:visible, #dBarX:visible').first().click(); await page.waitForFunction(() => !(history.state && history.state.bhDlg)); await page.waitForTimeout(300);
  await page.evaluate(async () => { const B = window.BH, L = window.__L; await B.addListing({ ...L, price: 9 }); await B.addListing({ ...L, price: 4 }); await B.addLot({ game: L.game, card_name: 'Test lot', condition: 'EX', language: 'EN', price: 20, lot_cards: 50, lot_items: [], photos: ['p.webp'] }) });
  await page.locator('#grid .tile').first().click(); await page.waitForFunction(() => /4[.,]00/.test(document.querySelector('#dFrom').textContent)); check(!(await page.locator('#dNone').isVisible()), say('with offers it shows the cheapest price at once'));
  await page.locator('#dClose:visible, #dBarX:visible').first().click(); await page.waitForFunction(() => !(history.state && history.state.bhDlg)); await page.waitForTimeout(300);
  await go('cards/listed', '#catGrid [data-sec=lots]'); check(await page.locator('#catGrid > .tile').count() >= 3 && await page.locator('#catGrid .empty').count() === 0, say('For sale shows lots and new listings together')); await shot('sale');
  await page.click('[data-sec=lots] a'); await page.waitForFunction(() => location.hash === '#cards/lots' && document.querySelector('#catGrid [data-lot]')); check(await page.locator('#catT').isVisible() && await page.locator('#cats a.on').getAttribute('data-cat') === 'listed', say('See all opens its own page under the same tab')); await shot('lots');
  await go('cards/new', '#catGrid .tile, #catGrid .setc'); await shot('new');
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), say('nothing sticks out sideways'));
  if (lang !== 'en') { const bad = await page.evaluate(() => [...(window.__i18nMiss || [])].filter(x => /^(Popular|New|All cards|See all)$|for sale|Nobody/i.test(x))); check(!bad.length, say('every new text is translated ' + bad.join(' | '))) }
}
const browser = await chromium.launch();
const P = devices['Pixel 7'], D = { viewport: { width: 1366, height: 900 } };
try { for (const part of [[['desktop', D, 'en', 'dark', 'yugioh'], ['phone', P, 'el', 'light', 'pokemon'], ['phone', P, 'en', 'light', 'magic']], [['phone', P, 'fr', 'light', 'onepiece'], ['phone', P, 'de', 'dark', 'dbsfw'], ['desktop', D, 'es', 'light', 'pokemon'], ['phone', P, 'it', 'dark', 'dbsm']]]) await Promise.all(part.map(a => run(browser, ...a))) }
catch (e) { check(false, e.message.split('\n').slice(0, 5).join(' ')) }
finally { await browser.close(); server.close() }
process.exit(fails ? 1 : 0);
