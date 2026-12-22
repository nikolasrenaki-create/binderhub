// Card pictures: none is left empty when addresses or pictures come late or fail (demo mode, other sites replaced).
// Run: node tests/e2e/pictures.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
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
const PIC = fs.readFileSync(path.join(ROOT, 'icons/icon-192.png'));
let fails = 0;
const check = (ok, m) => { if (ok) console.log('PASS', m); else { console.error('FAIL', m); fails++ } };

async function open(browser, game, { late = 0, other }) {
  const page = await (await browser.newContext({ viewport: { width: 1366, height: 900 } })).newPage(), sheets = new Set(), tried = {};
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.BH_CONFIG={supabaseUrl:"",supabaseAnonKey:"",providers:[],site:{}};' }));
  await page.route('**/img.json', async r => { await new Promise(ok => setTimeout(ok, late)); await r.continue() });
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => { const u = r.request().url().split('?')[0]; tried[u] = (tried[u] || 0) + 1; return other(tried[u]) ? r.fulfill({ contentType: 'image/png', body: PIC }) : r.abort() });
  page.on('request', r => { if (/\/img\/[a-z]+\/.*\.webp/.test(r.url())) sheets.add(r.url()) });
  await page.addInitScript(g => { localStorage.setItem('bh-lang', 'en'); localStorage.setItem('bh-g', g) }, game);
  await page.goto(base + '#cards/popular');
  await page.waitForSelector('#catGrid .tile .art', { timeout: 40000 });
  return { page, sheets };
}
const EMPTY = () => [...document.querySelectorAll('#catGrid .tile:not(.setc) .art')].filter(e => { const r = e.getBoundingClientRect(), i = e.querySelector('img'); return r.top < innerHeight && r.bottom > 0 && !e.querySelector('.spr') && !(i && i.complete && i.naturalWidth) }).length;
const full = page => page.waitForFunction(`(${EMPTY})() === 0`, null, { timeout: 12000 }).then(() => true, () => false);

const browser = await chromium.launch();
try {
  await Promise.all([
    (async () => { const { page, sheets } = await open(browser, 'magic', { late: 4000, other: () => true });
      check(await full(page), 'addresses that come late still fill every card on Most popular');
      await page.waitForTimeout(500); })(),
    (async () => { const { page, sheets } = await open(browser, 'yugioh', { other: () => true });
      check(await full(page), 'every card on Most popular has its picture');
      check(sheets.size === 0, `no 500 KB sheet is loaded for single cards (${sheets.size})`); })(),
    (async () => { const { page } = await open(browser, 'yugioh', { other: n => n > 1 });
      check(await full(page), 'a picture that fails once is tried again'); })(),
    (async () => { const { page } = await open(browser, 'dbsfw', { other: () => false });
      check(await full(page), 'with the picture site down, our own sheets step in'); })(),
  ]);
} finally { await browser.close(); server.close() }
process.exit(fails ? 1 : 0);
