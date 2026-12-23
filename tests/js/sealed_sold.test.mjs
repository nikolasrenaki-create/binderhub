// Boxes and packs (lot_kind) and prices from real sales: against older databases, a current one, and demo mode.
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadBackend } from './load_backend.mjs';
const same = (a, b) => assert.deepEqual(JSON.parse(JSON.stringify(a)), b);
const BOX = { game: 'magic', card_name: 'Booster box', set_name: 'Foundations', lot_kind: 'box', lot_cards: 350, condition: 'PO', price: 90, photos: ['p.webp'] };
const LOT = { game: 'magic', card_name: 'Bulk lot', lot_cards: 100, price: 5, photos: ['p.webp'] };
const row = req => (req.ops.find(o => o[0] === 'insert') || [])[1];
const usesKind = req => req.ops.some(o => o[1] === 'lot_kind') || 'lot_kind' in (row(req) || {});
// a database with lots but without lot_kind and sold_prices
const oldDb = req => req.rpc === 'sold_prices' ? { error: { code: 'PGRST202', message: 'Could not find the function' } }
  : usesKind(req) ? { error: { code: row(req) ? 'PGRST204' : '42703', message: 'column listings.lot_kind does not exist' } } : { data: row(req) ? row(req) : [{ id: 1 }] };

test('older database: lots keep working, sealed products and sold prices are "not available" (null)', async () => {
  const { BH, log } = loadBackend(oldDb); await BH.init(() => { });
  same(await BH.lots('magic'), [{ id: 1 }]); same(await BH.lots('magic'), [{ id: 1 }]);
  assert.equal(log.filter(usesKind).length, 1, 'the missing column is asked for once');
  assert.equal(await BH.sealed('magic'), null); assert.equal(await BH.soldPrices('magic', 'K'), null);
  await assert.rejects(BH.addLot(BOX), /Boxes and packs start with the next site update/);
  assert.ok(!('lot_kind' in await BH.addLot(LOT)));
});

test('a database without lots at all answers null for both', async () => {
  const { BH } = loadBackend(req => req.table === 'listings' ? { error: { code: '42703', message: 'column listings.lot does not exist' } } : { data: [] }); await BH.init(() => { });
  assert.equal(await BH.lots('magic'), null); assert.equal(await BH.sealed('magic'), null);
});

test('current database: lots leave sealed products out, a box is saved as Mint', async () => {
  const { BH, log } = loadBackend(req => ({ data: row(req) || (req.rpc ? { n: 1, copies: 1, avg: null, last: [] } : []) })); await BH.init(() => { });
  await BH.lots('magic'); assert.ok(log.at(-1).ops.some(o => o[0] === 'is' && o[1] === 'lot_kind' && o[2] === null));
  await BH.sealed('magic'); assert.ok(log.at(-1).ops.some(o => o[0] === 'not' && o[1] === 'lot_kind'));
  const b = await BH.addLot(BOX); assert.deepEqual([b.lot, b.lot_kind, b.set_name, b.lot_cards, b.condition], [true, 'box', 'Foundations', 350, 'MT']);
  same(await BH.soldPrices('magic', 'K'), { n: 1, copies: 1, avg: null, last: [] });
  await assert.rejects(BH.addLot({ ...BOX, lot_cards: 1001 }), /weight/); await assert.rejects(BH.addLot({ ...BOX, lot_kind: 'crate' }));
});

test('demo mode: sealed products and sold prices follow the same rules', async () => {
  const { BH, store } = loadBackend(() => ({ data: [] }), { demo: true });
  const ago = d => new Date(Date.now() - d * 864e5).toISOString(), u = id => ({ id, username: id, created_at: ago(9) });
  const o = (id, buyer_id, x) => ({ id, buyer_id, seller_id: 'me', game: 'magic', card_key: 'K', card_name: 'C', condition: 'NM', language: 'EN', foil: false, unit_price: 10, quantity: 1, total: 10, status: 'shipped', shipping: 3, created_at: ago(1), ...x });
  store.set('bh-demo-db', JSON.stringify({ seq: 100, users: ['me', 'a', 'b', 'c'].map(u), listings: [], wishlist: [], orders: [o(1, 'a'), o(2, 'b', { card_key: 'OLD', created_at: ago(2) }), o(3, 'c', { unit_price: 20, quantity: 2, created_at: ago(3) }),
    o(4, 'c', { status: 'placed' }), o(5, 'c', { refunded: 1 }), o(6, 'c', { lot: true }), o(7, 'c', { created_at: ago(91) }), o(8, 'c', { signed: true }), o(9, 'a', { card_key: 'K2' }), o(10, 'a', { card_key: 'K2' }), o(11, 'a', { card_key: 'K2' })] }));
  store.set('bh-demo-session', 'me'); await BH.usernameFree('x'); await BH.init(() => { }); BH.setAliases('magic', { OLD: 'K' });
  const s = await BH.soldPrices('magic', 'OLD'); assert.deepEqual([s.n, s.copies, s.avg], [3, 4, 15]);
  same(s.last[2], { day: ago(3).slice(0, 10), price: 20, qty: 2, condition: 'NM', language: 'EN', foil: false });
  assert.deepEqual([(await BH.soldPrices('magic', 'K2')).n, (await BH.soldPrices('magic', 'K2')).avg], [3, null]);
  await BH.addLot(BOX); await BH.addLot(LOT);
  assert.deepEqual([(await BH.lots('magic')).map(l => l.card_name).join(), (await BH.sealed('magic')).map(l => l.lot_kind).join()], ['Bulk lot', 'box']);
  assert.equal((await BH.myListings()).filter(l => l.lot_kind === 'box').length, 1);
});
