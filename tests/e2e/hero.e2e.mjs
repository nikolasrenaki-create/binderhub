// The background slideshow, on a desktop and a phone screen (demo mode, other sites blocked, so the picture sheets show).
// Run: node tests/e2e/hero.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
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
const base = `http://127.0.0.1:${server.address().port}/`;
let fails = 0;
const check = (ok, m) => { if (ok) console.log('PASS', m); else { console.error('FAIL', m); fails++ } };
const setName = g => JSON.parse(fs.readFileSync(path.join(ROOT, 'data', g, 'first.json'))).info[1];

async function open(browser, view, reducedMotion) {
  const ctx = await browser.newContext({ ...(view === 'phone' ? devices['Pixel 7'] : { viewport: { width: 1366, height: 900 } }), reducedMotion });
  const page = await ctx.newPage(), errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(() => { if (!localStorage.getItem('bh-g')) { localStorage.setItem('bh-lang', 'en'); localStorage.setItem('bh-g', 'dbsfw') } });
  await page.goto(base);
  return { ctx, page, errors };
}
const showing = (page, name) => page.waitForFunction(n => document.querySelector('#heroCap b').textContent === n && document.querySelectorAll('.hs.on').length === 1, name, { timeout: 30000 }).then(() => true, () => false);

const browser = await chromium.launch();
try {
  await Promise.all(['desktop', 'phone'].map(async view => {
    const { ctx, page, errors } = await open(browser, view, 'no-preference');
    check(await showing(page, setName('dbsfw')), `${view}: starts with the chosen game's newest set`);
    check(await page.evaluate(() => { const c = document.querySelector('.hs.on canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 400) if (d[i]) n++; return n > d.length / 400 * .7 }), `${view}: picture sheets stand in for blocked pictures`);
    check(await page.evaluate(() => !document.getAnimations().some(a => a.effect.target && a.effect.target.closest('#bgs') && a.effect.getTiming().iterations === Infinity) && document.querySelectorAll('#bgs img').length === 0), `${view}: the background holds still between slides`);
    check(await showing(page, setName('dbsm')), `${view}: turns to the next game by itself`);
    await page.click('#games [data-gm=onepiece]');
    check(await showing(page, setName('onepiece')), `${view}: picking a game shows its newest set`);
    await page.click('#heroDots [data-g=pokemon]');
    check(await showing(page, setName('pokemon')), `${view}: a dot shows its slide`);
    await page.click('#heroCap');
    await page.waitForFunction(() => location.hash === '#cards/all', null, { timeout: 30000 });
    check(await page.locator('#cT').innerText() === setName('pokemon') && await page.locator('#games .on').getAttribute('data-gm') === 'pokemon', `${view}: the set name opens the set in its own game`);
    check(!await page.locator('#hero').isVisible() && await page.locator('.hs.on').count() === 1 && !await page.locator('#bgs.top0').count(), `${view}: other pages keep the background, under the thick veil`);
    check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${view}: no sideways scrolling`);
    check(!errors.length, `${view}: no page errors ${errors.join(' | ')}`);
    await ctx.close();
  }).concat((async () => {
    const { ctx, page } = await open(browser, 'phone', 'reduce');
    await showing(page, setName('dbsfw')); await page.waitForTimeout(8000);
    check(await page.locator('#heroCap b').innerText() === setName('dbsfw'), 'Reduce motion: does not turn by itself');
    await ctx.close();
  })()));
} finally { await browser.close(); server.close() }
process.exit(fails ? 1 : 0);
