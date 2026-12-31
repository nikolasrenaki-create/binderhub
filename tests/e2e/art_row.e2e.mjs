// The small row of printings on the card page: alternate and extended artworks carry a short tag (demo mode).
// Run: node tests/e2e/art_row.e2e.mjs   (SHOTS=<dir> saves pictures)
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
const COLS = [...fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8').match(/const GAMES=\[(.*)/)[1].matchAll(/\['\w+','[^']+','(#\w+)'/g)].map(m => m[1]);   // each game's text colour
let fails = 0;
const check = (ok, m) => { if (ok) console.log('PASS', m); else { console.error('FAIL', m); fails++ } };

const open = async (page, q, sel) => { await page.fill('#cq', q); await page.waitForSelector(sel, { timeout: 40000 }); await page.locator('#cq').blur(); await page.waitForTimeout(400); await page.locator(sel).first().click(); await page.waitForSelector('#dbox .prow button'); await page.waitForTimeout(600) };
async function run(browser, view, opts, lang, theme) {
  const page = await (await browser.newContext(opts)).newPage(), say = m => `${view} ${lang} ${theme}: ${m}`;
  page.on('pageerror', e => check(false, say('page error ' + e.message)));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  if (!SHOTS) await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(([l, t]) => { localStorage.setItem('bh-g', 'yugioh'); localStorage.setItem('bh-lang', l); localStorage.setItem('bh-theme', t); localStorage.setItem('bh-i18n-miss', '1') }, [lang, theme]);
  await page.goto(base + '#cards/all'); await page.waitForSelector('#grid .tile', { timeout: 40000 }); await page.waitForTimeout(500);
  await open(page, 'dark magician', '#grid .tile[data-ck^="RA05|RA05-EN083|"], #grid .tile[data-ck*="RA05-EN083|"]');
  const row = () => page.evaluate(() => [...document.querySelectorAll('#dbox .prow button')].map(b => { const t = b.querySelector('.tag'); return { title: b.title, tag: t ? t.textContent : '', cut: !!t && t.scrollWidth > t.clientWidth + 1 } }));
  const r = await row(), dict = lang === 'en' ? {} : JSON.parse(fs.readFileSync(path.join(ROOT, `i18n/${lang}.json`))), alt = dict['Alt art'] || 'Alt art';
  const n = r.filter(x => x.tag === alt).length;
  check(n > 5 && n < r.length, say(`${n} of ${r.length} printings carry "${alt}"`));
  check(r.every(x => !x.cut), say('no tag is cut off'));
  if (lang === 'en') check(r.every(x => x.tag === (/Alternate art/i.test(x.title) ? 'Alt art' : /Extended art/i.test(x.title) ? 'Ext. art' : '')), say('each tag matches the printing'));
  // the tag's text on its own background (both painted on a canvas, so any colour notation works), in every game's colour
  const worst = await page.evaluate(cols => { const x = document.createElement('canvas').getContext('2d', { willReadFrequently: true }), tag = document.querySelector('#dbox .prow .tag');
    const paint = cs => { x.clearRect(0, 0, 1, 1); for (const c of cs) { x.fillStyle = c; x.fillRect(0, 0, 1, 1) } return [...x.getImageData(0, 0, 1, 1).data].slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4 }).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0) };
    tag.style.transition = 'none'; const page = getComputedStyle(document.body).backgroundColor, out = [];
    for (const c of cols) { tag.style.setProperty('--gc', c); const s = getComputedStyle(tag), b = paint([page, s.backgroundColor]), f = paint([page, s.backgroundColor, s.color]); out.push((Math.max(b, f) + .05) / (Math.min(b, f) + .05)) }
    tag.style.removeProperty('--gc'); return out }, COLS);
  check(COLS.length === 6 && Math.min(...worst) >= 4.5, say(`the tag is readable in every game's colour (${worst.map(w => w.toFixed(1)).join(', ')})`));
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), say('nothing sticks out sideways'));
  if (SHOTS) { await page.evaluate(() => { const s = document.querySelector('#dbox .prow'); let e = s.parentElement; while (e && !(e.scrollHeight > e.clientHeight + 5 && /auto|scroll/.test(getComputedStyle(e).overflowY))) e = e.parentElement; (e || document.scrollingElement).scrollTop += s.getBoundingClientRect().top - 330 }); await page.waitForTimeout(3500); await page.screenshot({ path: `${SHOTS}/row-${view}-${lang}.png` }) }
  await page.context().close();
}
// Recently viewed: every card has the same width, also one with a very long version name
async function recent(browser, view, opts) {
  const page = await (await browser.newContext(opts)).newPage(), say = m => `${view}: ${m}`;
  page.on('pageerror', e => check(false, say('page error ' + e.message)));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(() => { localStorage.setItem('bh-g', 'dbsm'); localStorage.setItem('bh-lang', 'en'); localStorage.setItem('bh-i18n-miss', '1') });
  await page.goto(base + '#cards/all'); await page.waitForSelector('#grid .tile', { timeout: 40000 });
  const keys = [];
  for (const no of ['P-590', 'BT32-156']) { await page.fill('#cq', no); const s = `#grid .tile[data-ck*="|${no}|"]`; await page.waitForSelector(s, { timeout: 40000 }); keys.push(await page.locator(s).first().getAttribute('data-ck')) }
  await page.evaluate(ks => localStorage.setItem('bh-recent', JSON.stringify(ks.map(k => ({ g: 'dbsm', k })))), keys);
  await page.evaluate(() => { document.querySelector('#cq').value = ''; location.hash = 'cards/popular' }); await page.waitForSelector('.rrow .tile', { timeout: 40000 });
  const r = await page.evaluate(() => [...document.querySelectorAll('.rrow .tile')].map(x => ({ w: Math.round(x.getBoundingClientRect().width), long: Math.max(0, ...[...x.querySelectorAll('.tag')].map(t => t.textContent.length)) })));
  check(r.length === 2 && r.some(x => x.long > 30) && r.every(x => x.w === (view === 'phone' ? 140 : 160)), say(`recently viewed cards are all one size (${r.map(x => x.w).join(', ')})`));
  await page.context().close();
}
const browser = await chromium.launch();
try {
  const phone = devices['Pixel 7'], desk = { viewport: { width: 1366, height: 900 } };
  await Promise.all([['phone', phone, 'en', 'light'], ['desktop', desk, 'en', 'dark'], ['phone', phone, 'el', 'dark']].map(a => run(browser, ...a)));
  await Promise.all([['phone', phone], ['desktop', desk]].map(a => recent(browser, ...a)));
  await Promise.all([['phone', phone, 'de', 'light'], ['desktop', desk, 'fr', 'light'], ['phone', phone, 'it', 'dark'], ['phone', phone, 'es', 'light']].map(a => run(browser, ...a)));
} finally { await browser.close(); server.close() }
process.exit(fails ? 1 : 0);
