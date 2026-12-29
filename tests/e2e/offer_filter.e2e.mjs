// BH-11 in the real page: search "dragon" in Yu-Gi-Oh (thousands of results), put a demo listing on a card far
// past the first 3,000 results, switch on "For sale" and expect that card to be listed.
// Run: node tests/e2e/offer_filter.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
import { createRequire } from 'node:module';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// Playwright from this project or a global install (require honours NODE_PATH, import does not)
const { chromium } = createRequire(import.meta.url)('playwright');
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css', '.webmanifest': 'application/json' };
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(new URL(req.url, 'http://x').pathname), f = path.join(ROOT, u === '/' ? 'index.html' : u);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end() }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}/`;
const fail = m => { console.error('FAIL', m); process.exitCode = 1 };

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  const failed = []; page.on('response', r => { if (r.status() >= 400 && r.url().startsWith(base)) failed.push(r.status() + ' ' + r.url()) });
  // demo mode: no Supabase project, listings live in this browser
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
  await page.addInitScript(() => { try { if (!sessionStorage.getItem('bh-e2e')) { localStorage.clear(); localStorage.setItem('bh-g', 'yugioh'); sessionStorage.setItem('bh-e2e', '1') } } catch (e) { } window.BH_TEST = {} });
  await page.goto(base + '#cards/all');
  await page.waitForFunction(() => { try { return window.BH_TEST.search().game === 'yugioh' && window.BH_TEST.search().results.length > 0 } catch (e) { return false } }, null, { timeout: 60000 });
  await page.fill('#cq', 'dragon');
  await page.waitForFunction(() => window.BH_TEST.search().results.length > 3000, null, { timeout: 30000 });
  const total = await page.evaluate(() => window.BH_TEST.search().results.length);
  const pos = Math.min(total - 1, Math.max(3500, Math.floor(total * 0.9)));
  // a seller lists the card at that position (and nothing else is listed)
  const card = await page.evaluate(p => {
    const s = window.BH_TEST.search(), i = s.results[p], key = s.key(i), c = s.card(i);
    const db = { seq: 10, users: [{ id: 'seller1', username: 'seller1', email: 's@example.test', created_at: new Date().toISOString() }], listings: [
      { id: 1, seller_id: 'seller1', game: 'yugioh', card_key: key, card_name: c[0], condition: 'NM', language: 'EN', price: 2.5, quantity: 1, status: 'active', accepts_offers: true, created_at: new Date().toISOString() }], wishlist: [], orders: [] };
    localStorage.setItem('bh-demo-db', JSON.stringify(db));
    return { i, key, name: c[0] };
  }, pos);
  console.log(`"dragon": ${total} results; listing on result ${pos + 1}: ${card.name} (${card.key})`);
  // Escape closes the suggestions; pressed before they open, it would empty the search box instead
  await page.waitForSelector('#cq[aria-expanded="true"]', { timeout: 30000 });
  await page.keyboard.press('Escape'); await page.locator('#cq').blur(); await page.waitForTimeout(200);
  // the first lookup fails (network down): the page says so with Try again, and caches nothing
  await page.evaluate(() => { const real = window.BH.offerIndex.bind(window.BH); let n = 0;
    window.BH.offerIndex = g => ++n === 1 ? Promise.reject(new Error('Network error (test)')) : real(g) });
  await page.click('#chips [data-fo]');
  await page.waitForSelector('#grid [data-foretry]', { timeout: 30000 });
  const err = await page.evaluate(() => window.BH_TEST.search());
  if (err.results.length || !/Network error/.test(err.error || '')) fail(`failed lookup: ${JSON.stringify({ n: err.results.length, e: err.error })}`);
  else console.log('PASS a failed lookup is shown with Try again, not as "nothing for sale"');
  await page.click('#grid [data-foretry]');
  await page.waitForFunction(() => !window.BH_TEST.search().wait && !window.BH_TEST.search().error, null, { timeout: 30000 });
  const got = await page.evaluate(() => window.BH_TEST.search().results);
  if (got.length !== 1 || got[0] !== card.i) fail(`"For sale" shows ${JSON.stringify(got.slice(0, 5))} (${got.length}), expected only result ${card.i}`);
  else console.log('PASS "For sale" shows the listed card at position', pos + 1);
  const tile = await page.locator(`#grid .tile[data-i="${card.i}"]`).count();
  if (tile !== 1) fail('the tile is not on screen'); else console.log('PASS the tile is drawn');
  const seen = q => page.locator(q).first().isVisible();
  if (await seen('#chips [data-ao]') || !await seen('#chips [data-fo]')) throw new Error('closed filters should show only "For sale"');
  await page.click('#fBtn');
  await page.click('#chips [data-ao]');
  await page.waitForFunction(() => !window.BH_TEST.search().wait, null, { timeout: 30000 });
  if ((await page.evaluate(() => window.BH_TEST.search().results.length)) !== 1) fail('"Accepts offers" lost the card'); else console.log('PASS "Accepts offers" keeps it');
  if (errors.length) fail('page errors: ' + errors.join(' | '));
  // no avoidable failed requests to the site itself (BH-09); missing card pictures are not the site's files
  const own = failed.filter(u => !/\/data\/img\//.test(u));
  if (own.length) fail('failed requests: ' + own.join(' | ')); else console.log('PASS no failed requests to the site');
} finally { await browser.close(); server.close() }
