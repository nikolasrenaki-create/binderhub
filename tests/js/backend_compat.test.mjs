// BH-08 / BH-09: the site against an older database (binderhub_setup.sql not run again) and against a current one.
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadBackend } from './load_backend.mjs';
// values made inside the sandbox have its own Object/Array prototypes: compare them as plain JSON
const same = (a, b) => assert.deepEqual(JSON.parse(JSON.stringify(a)), b);

const R10 = /\b(pro|pickup|pickup_info|lot|lot_cards|lot_items)\b/;
const NEW_TABLES = new Set(['shop_events', 'buy_prefs', 'notify_prefs', 'addresses', 'order_problems', 'offers', 'messages', 'follows', 'buyer_reviews', 'blocks', 'saved_searches']);
const NEW_FUNCS = new Set(['offer_index', 'make_offer', 'send_message', 'is_admin', 'report_listing', 'save_search', 'buyer_stats', 'read_messages']);
const filters = req => req.ops.filter(o => ['eq', 'contains'].includes(o[0])).map(o => o[1]).join(',');

// what PostgREST answers on the audited production schema
function oldDb(listings = [{ id: 1, card_key: 'K1', price: '2.50', quantity: 1, accepts_offers: true, seller: { username: 's', country: 'GR' } }]) {
  return req => {
    if (req.rpc && NEW_FUNCS.has(req.rpc)) return { error: { code: 'PGRST202', message: `Could not find the function public.${req.rpc} in the schema cache` } };
    if (NEW_TABLES.has(req.table)) return { error: { code: 'PGRST205', message: `Could not find the table 'public.${req.table}' in the schema cache` } };
    if (R10.test(req.cols || '') || R10.test(filters(req))) return { error: { code: '42703', message: 'column profiles_1.pro does not exist' } };
    if (req.table === 'listings') return { data: listings };
    return { data: [] };
  };
}

test('old schema: card offers still load, and the unsupported columns are asked for only once', async () => {
  const { BH, log } = loadBackend(oldDb());
  await BH.init(() => { });
  for (let i = 0; i < 5; i++) assert.equal((await BH.cardListings('yugioh', 'PHRA|PHRA-EN045|Secret Rare')).length, 1);
  const failed = log.filter(r => r.table === 'listings' && R10.test(r.cols));
  assert.equal(failed.length, 1, 'only the first card should try the newer columns');
});

test('old schema: lots report "not available" (null), not an empty marketplace', async () => {
  const { BH } = loadBackend(oldDb());
  await BH.init(() => { });
  assert.equal(await BH.lots('yugioh'), null);
  await assert.rejects(BH.addLot({ game: 'yugioh', card_name: 'Big lot', lot_cards: 10, lot_items: ['A'], price: 5, photos: ['p.webp'] }), /next site update/);
});

test('current schema: lots come back, and an empty list is an empty marketplace', async () => {
  const { BH } = loadBackend(() => ({ data: [] }));
  await BH.init(() => { });
  same(await BH.lots('yugioh'), []);
});

test('a genuine failure is not mistaken for a missing feature', async () => {
  const { BH } = loadBackend(req => req.table === 'listings' ? { error: { code: '42501', message: 'permission denied for table listings' } } : { data: [] });
  await BH.init(() => { });
  await assert.rejects(BH.lots('yugioh'), /permission denied/);
  await assert.rejects(BH.cardListings('yugioh', 'X'), /permission denied/);
});

test('permission errors on a function are shown, not turned into "next site update"', async () => {
  const { BH } = loadBackend(req => req.rpc === 'make_offer' ? { error: { code: '42501', message: 'permission denied for function make_offer' } } : { data: [] });
  await BH.init(() => { });
  await assert.rejects(BH.makeOffer(1, 1, 1), /permission denied for function make_offer/);
});

test('missing functions without special handling explain themselves', async () => {
  const { BH } = loadBackend(oldDb());
  await BH.init(() => { });
  await assert.rejects(BH.makeOffer(1, 1, 1), e => /next site update/.test(e.message) && e.notYet === true);
  await assert.rejects(BH.sendMessage(1, 'hi'), /next site update/);
});

test('missing tables give the documented fallbacks, each asked for once', async () => {
  const { BH, log } = loadBackend(oldDb());
  await BH.init(() => { });
  same(await BH.events(), []);
  same(await BH.events(), []);
  assert.equal(await BH.address(), undefined);
  assert.equal(await BH.savedSearches(), undefined);
  assert.equal(await BH.blocks(), undefined);
  assert.equal(await BH.isAdmin(), false);
  same(await BH.unreadMessages(), {});
  assert.equal(log.filter(r => r.table === 'shop_events').length, 1);
});

test('offerIndex: one call on a current database, listings paged on an old one', async () => {
  const cur = loadBackend(req => req.rpc === 'offer_index' ? { data: [{ card_key: 'K1', min_price: '1.20', offers: 2, copies: 3, offerable: 1 }] } : { data: [] });
  await cur.BH.init(() => { });
  same(await cur.BH.offerIndex('yugioh'), { K1: { min: 1.2, offers: 2, copies: 3, ao: 1 } });
  const old = loadBackend(oldDb([{ id: 1, card_key: 'K1', price: '2.00', quantity: 2, accepts_offers: false }, { id: 2, card_key: 'K1', price: '1.50', quantity: 1, accepts_offers: true }]));
  await old.BH.init(() => { });
  same(await old.BH.offerIndex('yugioh'), { K1: { min: 1.5, offers: 2, copies: 3, ao: 1 } });
  await old.BH.offerIndex('yugioh');
  assert.equal(old.log.filter(r => r.rpc === 'offer_index').length, 1, 'the missing function is asked for once');
});
