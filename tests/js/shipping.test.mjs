// Europe only, and the postage presets of Greece (ELTA) and France (La Poste): prices from their lists, by weight, thickness and country.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
const ship = createRequire(import.meta.url)('../../js/shipping.js');
const data = JSON.parse(fs.readFileSync(new URL('../../data/shipping.json', import.meta.url), 'utf8'));
const quote = (from, to, cards, value = 10, tracked = false) => { const q = ship.quote(data, { country: from, shipping: null }, to, cards, value, tracked); return q.error ? q.error : [q.method, q.cost] };

for (const [name, args, want] of [
  // 3 cards = 14 g and 5 mm, 40 cards = 120 g and 20 mm, 100 cards = 280 g and 30 mm, 350 = 1000 g, 1000 = 2300 g
  ['Greece, 3 cards', ['GR', 'GR', 3], ['gr_economy', 1.2]],
  ['Greece, 3 cards worth €50 go tracked', ['GR', 'GR', 3, 50], ['gr_economy_track', 1.4]],
  ['Greece, a stack over 20 mm is a small packet', ['GR', 'GR', 100], ['gr_economy', 3.2]],
  ['Greece, a box', ['GR', 'GR', 350, 90], ['gr_economy_track', 3.9]],
  ['Greece, over 2 kg is a parcel', ['GR', 'GR', 1000, 90], ['gr_dema', 6]],
  ['Greece to Germany', ['GR', 'DE', 3], ['gr_intl_economy_z1', 2]],
  ['Greece to Germany, tracked', ['GR', 'DE', 3, 50], ['gr_intl_track_z1', 6]],
  ['Greece to Malta is ELTA zone 2', ['GR', 'MT', 3], ['gr_intl_economy_z2', 2.5]],
  ['Greece to Iceland, tracked', ['GR', 'IS', 40, 50], ['gr_intl_track_z2', 10]],
  ['Greece to Cyprus, a box', ['GR', 'CY', 350, 90], ['gr_dema_z1', 17]],
  ['France, 3 cards', ['FR', 'FR', 3], ['fr_verte', 1.67]],
  ['France, 3 cards tracked', ['FR', 'FR', 3, 50], ['fr_verte_suivie', 2.17]],
  ['France to Monaco pays the French price', ['FR', 'MC', 3], ['fr_verte', 1.67]],
  ['France, a box', ['FR', 'FR', 350, 90], ['fr_colissimo', 10.09]],
  ['France, over 2 kg', ['FR', 'FR', 1000, 90], ['fr_colissimo', 18.29]],
  ['France to Greece', ['FR', 'GR', 3], ['fr_intl', 2.45]],
  ['France to Greece, tracked', ['FR', 'GR', 3, 50], ['fr_intl_suivie', 5.25]],
  ['France to Croatia has no full letter tracking: Colissimo', ['FR', 'HR', 3, 50], ['fr_colissimo_ue', 15.79]],
]) test(name, () => assert.deepEqual(quote(...args), want));

const NO = 'Binderhub is for buyers and sellers in Europe only';
const everywhere = { custom: [{ name: 'Flat', zones: ['domestic', 'eu', 'europe', 'world', 'US'], tracked: true, max_cards: 1000, price: 1 }] };
test('Europe only: no buyer or seller elsewhere, even with a seller\'s own "everywhere" method', () => {
  for (const c of ['US', 'CA', 'JP', 'AU', 'NZ', 'XX']) for (const [from, to] of [['GR', c], [c, 'GR'], [c, c]])
    assert.equal(ship.quote(data, { country: from, shipping: everywhere }, to, 3, 10).error, NO, from + ' to ' + to);
  // such a saved method keeps working inside Europe
  assert.equal(ship.quote(data, { country: 'GR', shipping: everywhere }, 'TR', 3, 10).cost, 1);
});
test('Europe only: the country list and the presets', () => {
  const groups = ship.countryGroups(data);
  assert.deepEqual(groups.map(g => g[0]), ['European Union', 'Rest of Europe']);
  assert.equal(groups.flatMap(g => g[1]).length, 44);
  const ok = new Set(['domestic', 'eu', 'europe', ...data.eu, ...data.europe]);
  for (const c of Object.values(data.countries)) for (const m of c.methods) for (const z of [...m.zones, ...(m.except || [])]) assert.ok(ok.has(z), m.id + ' ' + z);
});
