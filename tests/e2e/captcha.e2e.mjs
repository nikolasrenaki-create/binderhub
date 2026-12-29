// The security check on sign-up, sign-in and password reset, with stand-ins for Cloudflare and Supabase.
// Run: node tests/e2e/captcha.e2e.mjs   (needs Playwright with Chromium; serves the repository itself)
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
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*', 'Access-Control-Expose-Headers': '*' };
const TURNSTILE = `(() => { let n = 0, o; const go = () => { if (window.capStuck) return; setTimeout(() => o.callback('token-' + ++n), 300) };
  window.turnstile = { render(el, x) { o = x; window.capOpts = { sitekey: x.sitekey, language: x.language, size: x.size }; document.querySelector(el).textContent = 'check'; go(); return 'w1' }, reset() { go() } } })()`;
async function open(browser, lang, key, blocked, viewport) {
  const page = await (await browser.newContext(viewport ? { viewport } : {})).newPage(), sent = [], hits = [];
  page.on('pageerror', e => check(false, lang + ' page error ' + e.message));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => {
    const u = r.request().url();
    if (u.includes('challenges.cloudflare.com')) { hits.push(u); return blocked ? r.abort() : r.fulfill({ contentType: 'text/javascript', body: TURNSTILE }) }
    if (!u.includes('supabase.co')) return r.abort();
    if (r.request().method() === 'OPTIONS') return r.fulfill({ status: 200, headers: CORS });
    if (/\/auth\/v1\/(signup|token|recover)/.test(u)) { const b = r.request().postDataJSON(); sent.push([u.match(/v1\/(\w+)/)[1], b.gotrue_meta_security?.captcha_token]);
      if (u.includes('/token')) return r.fulfill({ status: 400, headers: CORS, json: { code: 400, error_code: sent.length > 2 ? 'invalid_credentials' : 'captcha_failed', msg: sent.length > 2 ? 'Invalid login credentials' : 'captcha protection: request disallowed (invalid-input-response)' } });
      return r.fulfill({ headers: CORS, json: u.includes('/signup') ? { id: '00000000-0000-0000-0000-000000000001', email: b.email, identities: [{}], user_metadata: {} } : {} }) }
    return r.fulfill({ headers: CORS, json: [] });
  });
  await page.route('**/config.js', r => r.fulfill({ contentType: 'text/javascript', body: `window.BH_CONFIG={supabaseUrl:"https://test.supabase.co",supabaseAnonKey:"k",providers:[],turnstileSiteKey:"${key}",site:{}};` }));
  await page.addInitScript(l => localStorage.setItem('bh-lang', l), lang);
  await page.goto(base + '#info/privacy'); await page.waitForFunction(() => window.BH && !document.documentElement.classList.contains('i18n-wait'));
  return { page, sent, hits, say: async re => page.waitForFunction(s => new RegExp(s).test(document.querySelector('#aErr').textContent), re.source, { timeout: 15000 }).then(() => true, () => false) };
}
const auth = (page, m) => page.evaluate(m => openAuth(m), m);
const fill = async page => { await page.fill('#aEmail', 'a@example.test'); if (await page.locator('#aPass').isVisible()) await page.fill('#aPass', 'Passw0rd!x9') };
const browser = await chromium.launch();
await Promise.all([
  (async () => {
    const { page, sent, hits, say } = await open(browser, 'en', 'site-key', false);
    check(!hits.length, 'nothing loads from Cloudflare before the form opens');
    check(await page.locator('#pvCap').evaluate(e => !e.classList.contains('hide')), 'the Privacy page mentions the check');
    await auth(page, 'signup'); await page.fill('#aUser', 'newbie'); await fill(page); await page.click('#aGo');
    check(await say(/Almost done/) && sent[0][1] === 'token-1', 'sign-up waits for the check and sends its token');
    await page.click('[data-am=signin]'); await fill(page); await page.click('#aGo');
    check(await say(/security check did not pass/), 'a refused check is explained');
    await page.click('#aGo'); check(await say(/Wrong email or password/) && new Set(sent.map(x => x[1])).size === 3 && sent[2][1], 'every attempt sends a new token');
    await page.click('[data-am=reset]'); await page.click('#aGo');
    check(await say(/reset link/) && sent[3][0] === 'recover' && !!sent[3][1], 'password reset sends one too');
    await page.waitForTimeout(500); await page.evaluate(() => { window.capStuck = true }); await page.click('#aGo'); await page.waitForTimeout(500); const n = sent.length;
    await page.click('#aGo'); check(await say(/Finish the security check/) && sent.length === n, 'without a token nothing is sent');
    await auth(page, 'newpass'); check(await page.locator('#aCap').isHidden(), 'choosing a new password does not ask for it');
  })(),
  (async () => {
    const { page, sent, say } = await open(browser, 'de', 'site-key', true);
    await auth(page, 'signin'); await fill(page); await page.click('#aGo');
    check(await say(/Sicherheitsprüfung konnte nicht geladen/) && !sent.length, 'blocked by an ad blocker: explained, in German');
  })(),
  (async () => {
    const { page, sent, hits, say } = await open(browser, 'en', '', false);
    await auth(page, 'signup'); await page.fill('#aUser', 'newbie'); await fill(page); await page.click('#aGo');
    check(await say(/Almost done/) && !sent[0][1] && !hits.length && await page.locator('#aCap').isHidden(), 'without a site key everything works as before');
  })(),
  (async () => {
    const { page } = await open(browser, 'el', 'site-key', false, { width: 360, height: 740 });
    await auth(page, 'signup'); await page.waitForFunction(() => window.capOpts);
    check(await page.evaluate(() => capOpts.language === 'el' && capOpts.size === 'flexible' && document.querySelector('#aCap').clientWidth >= 300 && document.querySelector('#authDlg .dbox').scrollWidth <= document.querySelector('#authDlg .dbox').clientWidth), 'on a small phone the check has room and is in Greek');
    if (process.env.SHOTS) await page.screenshot({ path: process.env.SHOTS + '/captcha-el.png' });
  })(),
].map(p => p.catch(e => check(false, e.message.split('\n')[0]))));
await browser.close(); server.close();
console.log(fails ? fails + ' failed' : 'all passed'); process.exit(fails ? 1 : 0);
