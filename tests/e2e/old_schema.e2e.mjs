// BH-09 in the real page: the site talks to a database that is several rounds behind (the audited production
// schema: no pro/pickup/lot columns, no newer tables). Opening card PHRA-EN045 again and again must show its
// offers, and the unsupported columns must be asked for only once. Lots must say "not available yet".
// Run: node tests/e2e/old_schema.e2e.mjs   (Playwright with Chromium; no network: the database is simulated)
import { createRequire } from 'node:module';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(import.meta.url)('playwright');
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json' };
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(new URL(req.url, 'http://x').pathname), f = path.join(ROOT, u === '/' ? 'index.html' : u);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end() }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}/`;
const fail = m => { console.error('FAIL', m); process.exitCode = 1 };
const DB = 'https://bh-test.supabase.co';
const NEW_COLS = /(^|[,(])(pro|pickup|pickup_info|lot|lot_cards|lot_items)([,)]|$)/;
const NEW_TABLES = ['shop_events', 'buy_prefs', 'notify_prefs', 'addresses', 'order_problems', 'offers', 'messages', 'follows', 'buyer_reviews', 'blocks', 'saved_searches'];
const NEW_FUNCS = ['offer_index', 'is_admin', 'buyer_stats', 'read_messages'];

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  const asked = [];
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: `window.BH_CONFIG={supabaseUrl:"${DB}",supabaseAnonKey:"test",providers:[],site:{}};` }));
  await page.route(DB + '/**', async r => {
    const u = new URL(r.request().url()), p = u.pathname, sel = u.searchParams.get('select') || '';
    const json = (status, body) => r.fulfill({ status, contentType: 'application/json', headers: { 'Access-Control-Allow-Origin': '*' }, body: JSON.stringify(body) });
    if (r.request().method() === 'OPTIONS') return r.fulfill({ status: 204, headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*' } });
    asked.push(p + '?' + u.search);
    if (p.startsWith('/auth/')) return json(200, {});
    const t = p.replace('/rest/v1/', '');
    if (t.startsWith('rpc/')) {
      const fn = t.slice(4);
      if (NEW_FUNCS.includes(fn)) return json(404, { code: 'PGRST202', message: `Could not find the function public.${fn} in the schema cache` });
      if (fn === 'offer_summary') return json(200, [{ card_key: 'PHRA|PHRA-EN045|Secret Rare||0', min_price: 4.5, offers: 1, copies: 1, offerable: 1 }]);
      return json(200, []);
    }
    if (NEW_TABLES.includes(t)) return json(404, { code: 'PGRST205', message: `Could not find the table 'public.${t}' in the schema cache` });
    if (NEW_COLS.test(sel) || [...u.searchParams.keys()].some(k => ['lot', 'pro', 'pickup'].includes(k))) return json(400, { code: '42703', message: 'column profiles_1.pro does not exist' });
    if (t === 'listings' && /PHRA-EN045/.test(u.search)) return json(200, [{ id: 7, seller_id: 's1', game: 'yugioh', card_key: 'PHRA|PHRA-EN045|Secret Rare||0', card_name: 'Divine Arsenal AA-ZEUS - Sky Thunder', condition: 'NM', language: 'EN', foil: false, price: 4.5, quantity: 1, status: 'active', accepts_offers: true, seller: { username: 'seller1', country: 'GR' } }]);
    return json(200, []);
  });
  await page.route(/^https?:\/\/(?!127\.0\.0\.1|bh-test\.supabase\.co)/, r => r.abort());
  await page.addInitScript(() => { localStorage.setItem('bh-g', 'yugioh'); window.BH_TEST = {} });
  await page.goto(base + '#cards/all');
  await page.waitForFunction(() => { try { return window.BH_TEST.search().results.length > 0 } catch (e) { return false } }, null, { timeout: 60000 });
  for (let n = 0; n < 3; n++) {
    await page.fill('#cq', 'PHRA-EN045');
    await page.waitForFunction(() => { const s = window.BH_TEST.search(); return s.results.some(i => s.key(i) === 'PHRA|PHRA-EN045|Secret Rare||0') }, null, { timeout: 30000 }).catch(() => { });
    await page.locator('#cq').blur(); await page.mouse.click(5, 5); await page.waitForTimeout(200);
    const i = await page.evaluate(() => { const s = window.BH_TEST.search(); return s.results.find(i => s.key(i) === 'PHRA|PHRA-EN045|Secret Rare||0') });
    if (i == null) { fail('PHRA-EN045 Secret Rare not found'); break }
    await page.click(`#grid .tile[data-i="${i}"]`);
    await page.waitForSelector('#offers', { timeout: 15000 });
    await page.waitForFunction(() => /seller1/.test(document.querySelector('#offers').textContent), null, { timeout: 15000 }).catch(() => { });
    const txt = await page.locator('#offers').textContent();
    if (!/seller1/.test(txt)) fail(`card detail ${n + 1}: the offer is not shown: ${txt.slice(0, 200)}`);
    await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  }
  await page.evaluate(() => { location.hash = 'cards/lots' });
  const lots = await page.waitForFunction(() => /Lots and bundles are not available yet|No lots for sale yet|Could not load lots/.exec(document.body.innerText), null, { timeout: 15000 }).then(h => h.jsonValue()).catch(() => null);
  if (!lots || lots[0] !== 'Lots and bundles are not available yet') fail('lots page shows: ' + (lots && lots[0]));
  else console.log('PASS the lots page says lots are not available yet (not "no lots for sale")');
  const withNew = asked.filter(a => a.includes('/rest/v1/listings') && NEW_COLS.test(new URLSearchParams(a.split('?').slice(1).join('?')).get('select') || ''));
  if (withNew.length > 1) fail(`unsupported columns asked for ${withNew.length} times`);
  else if (!process.exitCode) console.log(`PASS the offer shows on every opening; unsupported columns asked for ${withNew.length} time(s)`);
  if (errors.length) fail('page errors: ' + errors.join(' | '));
} finally { await browser.close(); server.close() }
