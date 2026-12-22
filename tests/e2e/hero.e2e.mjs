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
const cat = g => JSON.parse(fs.readFileSync(path.join(ROOT, 'data', g, 'cat.json'))).sets.map(s => s[1]);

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
    check(await page.locator('.hs.on .hr > div').evaluateAll(x => x.length > 6 && x.every(e => e.style.backgroundImage)), `${view}: picture sheets stand in for blocked pictures`);
    check(await page.evaluate(() => !document.getAnimations().some(a => a.effect.target && a.effect.target.closest('#bgs') && a.effect.getTiming().iterations === Infinity) && document.querySelectorAll('#bgs canvas').length === 0), `${view}: the background holds still between slides`);
    await page.waitForSelector('#heroDots button:nth-child(3)', { timeout: 30000 });
    const names = await page.locator('#heroDots button').evaluateAll(x => x.map(b => b.title));
    check(names[0] === setName('dbsfw') && names.every(n => cat('dbsfw').includes(n)), `${view}: every slide is a set of the chosen game (${names.join(', ')})`);
    check(await showing(page, names[1]), `${view}: turns to that game's next set by itself`);
    await page.click('#games [data-gm=onepiece]');
    check(await showing(page, setName('onepiece')), `${view}: picking a game shows its newest set`);
    check(await page.locator('.hs').count() === 1, `${view}: nothing of the other game is left`);
    await page.waitForSelector('#heroDots button:nth-child(3)', { timeout: 30000 });
    const pick = await page.locator('#heroDots button').nth(2).getAttribute('title');
    await page.locator('#heroDots button').nth(2).click();
    check(cat('onepiece').includes(pick) && await showing(page, pick), `${view}: a dot shows its set`);
    await page.click('#heroCap');
    await page.waitForFunction(() => location.hash === '#cards/all', null, { timeout: 30000 });
    await page.waitForSelector('#hero', { state: 'hidden', timeout: 5000 }).catch(() => {}); // the address changes just before the page
    check(await page.locator('#cT').innerText() === pick && await page.locator('#games .on').getAttribute('data-gm') === 'onepiece', `${view}: the set name opens the set`);
    check(!await page.locator('#hero').isVisible() && await page.locator('.hs.on').count() === 1 && !await page.locator('#bgs.home').count() && await page.locator('#bgs .v1').evaluate(e => +getComputedStyle(e).opacity === 1), `${view}: other pages keep the background, in its faint form`);
    check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${view}: no sideways scrolling`);
    await page.evaluate(() => scrollTo(0, 2600)); await page.waitForTimeout(300);
    check(await page.evaluate(() => { const r = document.querySelector('.hs.on').getBoundingClientRect(); return scrollY > 1500 && r.top === 0 && r.bottom >= innerHeight }), `${view}: the background stands still and fills the screen far down the page`);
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
