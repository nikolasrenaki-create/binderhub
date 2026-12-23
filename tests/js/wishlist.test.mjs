// Wishlist options: against a database without the columns, a current one, and demo mode.
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadBackend } from './load_backend.mjs';
const same = (a, b) => assert.deepEqual(JSON.parse(JSON.stringify(a)), b);
const CARD = { game: 'magic', card_key: 'W1|1|R||0', card_name: 'Wish One' };
const OPTS = /any_print|qty|min_cond|lang/;
const written = req => (req.ops.find(o => ['upsert', 'update'].includes(o[0])) || [])[1];
const oldDb = req => {
  if (req.rpc === 'wish_offers') return { error: { code: 'PGRST202', message: 'Could not find the function public.wish_offers in the schema cache' } };
  if (OPTS.test(Object.keys(written(req) || {}).join())) return { error: { code: 'PGRST204', message: "Could not find the 'any_print' column of 'wishlist' in the schema cache" } };
  return { data: req.table === 'wishlist' && !written(req) ? [{ ...CARD, max_price: 5 }] : [] };
};

test('old database: a plain wish is saved, options are refused with a clear message', async () => {
  const { BH, log } = loadBackend(oldDb); await BH.init(() => { });
  await BH.addWish({ ...CARD, max_price: 5 });
  await BH.addWish({ ...CARD, max_price: 5, any_print: false, qty: 1, min_cond: null, lang: null });
  same(written(log.at(-1)), { game: 'magic', card_key: CARD.card_key, card_name: 'Wish One', max_price: 5, user_id: 'u1' });
  const n = log.length;
  for (const o of [{ any_print: true }, { qty: 2 }, { min_cond: 'NM' }, { lang: 'EN' }]) {
    await assert.rejects(BH.addWish({ ...CARD, ...o }), /Wishlist options start with the next site update/);
    await assert.rejects(BH.updateWish('magic', CARD.card_key, { max_price: 3, ...o }), /next site update/);
  }
  assert.equal(log.length, n, 'nothing is written, not even the price');
  await BH.updateWish('magic', CARD.card_key, { max_price: null });
  same(written(log.at(-1)), { max_price: null });
  same(await BH.wishlist(), [{ any_print: false, qty: 1, min_cond: null, lang: null, ...CARD, max_price: 5 }]);
  assert.equal(await BH.wishOffers(), null);
});

test('old database: the first wish with options is refused too, and a plain save does not hide the missing columns', async () => {
  const { BH } = loadBackend(oldDb); await BH.init(() => { });
  await BH.addWish(CARD);
  await assert.rejects(BH.addWish({ ...CARD, qty: 2 }), /next site update/);
});

test('current database: the options are sent, null clears, offers are keyed by wish', async () => {
  const { BH, log } = loadBackend(req => req.rpc === 'wish_offers' ? { data: [{ game: 'magic', card_key: CARD.card_key, min: null, n: 0, low: '7.00' }] } : { data: [] });
  await BH.init(() => { });
  await BH.addWish({ ...CARD, any_print: true, qty: 3, min_cond: 'EX', lang: 'EN' });
  same(written(log.at(-1)), { ...CARD, any_print: true, qty: 3, min_cond: 'EX', lang: 'EN', user_id: 'u1' });
  await BH.updateWish('magic', CARD.card_key, { max_price: null, min_cond: null, lang: null });
  same(written(log.at(-1)), { max_price: null, min_cond: null, lang: null });
  same(await BH.wishOffers(), { ['magic|' + CARD.card_key]: { min: null, n: 0, low: 7 } });
  for (const o of [{ qty: 0 }, { qty: 100 }, { qty: 1.5 }, { min_cond: 'XX' }, { any_print: 'yes' }, { lang: 'x'.repeat(11) }]) await assert.rejects(BH.addWish({ ...CARD, ...o }));
});

test('a genuine failure is passed on', async () => {
  const { BH } = loadBackend(req => written(req) ? { error: { code: '42501', message: 'permission denied for table wishlist' } } : { data: [] });
  await BH.init(() => { });
  await assert.rejects(BH.addWish({ ...CARD, qty: 2 }), /permission denied/);
});

test('demo mode follows the same rule', async () => {
  const { BH, store } = loadBackend(() => ({ data: [] }), { demo: true });
  const t = new Date().toISOString(), u = (id, x) => ({ id, username: id, created_at: t, ...x });
  const l = (id, seller_id, card_key, x) => ({ id, seller_id, game: 'magic', card_key, card_name: 'Wish One', condition: 'NM', language: 'EN', price: 4, quantity: 1, status: 'active', created_at: t, ...x });
  store.set('bh-demo-db', JSON.stringify({ seq: 100, users: [u('me'), u('shop'), u('gone', { away: true }), u('foe')], orders: [], blocks: [{ blocker_id: 'foe', blocked_id: 'me', created_at: t }],
    wishlist: [{ ...CARD, card_key: 'OLD|1|R||0', card_name: 'Old wish', max_price: null, user_id: 'me', created_at: '2026-01-01' }],
    listings: [l(1, 'shop', 'W3'), l(2, 'shop', 'W3', { condition: 'GD', price: 1 }), l(3, 'shop', 'W3', { language: 'DE', price: 1 }), l(4, 'shop', 'W3', { price: 8 }), l(5, 'me', 'W3', { price: 1 }),
      l(6, 'gone', 'W3', { price: 1 }), l(7, 'foe', 'W3', { price: 1 }), l(8, 'shop', 'lot:1', { lot: true, price: 1 }), l(9, 'shop', 'W2', { price: 3 })] }));
  store.set('bh-demo-session', 'me'); await BH.usernameFree('x');   // reads the data stored above
  await BH.init(() => { });
  await BH.addWish({ ...CARD, max_price: 5, any_print: true, qty: 2, min_cond: 'EX', lang: 'EN' });
  await BH.addWish({ ...CARD, card_key: 'W2' });
  same(await BH.wishOffers(), { ['magic|' + CARD.card_key]: { min: 3, n: 2, low: 3 }, 'magic|W2': { min: 3, n: 1, low: 3 } });
  const d = await BH.digestPreview(); assert.equal(d.wish_total, 2); assert.equal(d.wish.reduce((a, w) => a + w.n, 0), 2, 'each listing once');
  await BH.updateWish('magic', CARD.card_key, { max_price: 2 });
  same((await BH.wishOffers())['magic|' + CARD.card_key], { min: null, n: 0, low: 3 });
  const ws = await BH.wishlist(), old = ws.find(w => w.card_name === 'Old wish'), one = ws.find(w => w.card_key === CARD.card_key);
  assert.deepEqual([old.any_print, old.qty, old.min_cond, old.lang], [false, 1, null, null]);
  assert.deepEqual([one.any_print, one.qty, one.min_cond, one.lang, one.max_price], [true, 2, 'EX', 'EN', 2]);
});
