// BH-01/02/03: listings saved under a retired card key still show on the corrected printing.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { loadBackend } from './load_backend.mjs';

const OLD = 'FB12|FB12-112|C||0', NEW = 'FB12|FB12-120|C||0';
const same = (a, b) => assert.deepEqual(JSON.parse(JSON.stringify(a)), b);

test('the published alias files map the audited keys', () => {
  const fw = JSON.parse(fs.readFileSync('data/dbsfw/aliases.json', 'utf8'));
  assert.equal(fw[OLD], NEW);
  assert.equal(fw['FB10|FB10-068|R||0'], 'FB10|FB10-067|R||0');
  assert.equal(fw['DBSFW_TPR|FB10-068|R|Limited Pack 26-27 WAVE2|0'], 'DBSFW_TPR|FB10-067|R|Limited Pack 26-27 WAVE2|0');
  assert.ok(!('FB10|FB10-068|UC||0' in fw), 'the real FB10-068 (UC) keeps its key');
  const ygo = JSON.parse(fs.readFileSync('data/yugioh/aliases.json', 'utf8'));
  assert.equal(ygo['RA05|RA05-EN002|PLatinum Secret Rare||0'], 'RA05|RA05-EN002|Platinum Secret Rare||0');
  // "Reprint" is not a rarity: the printing is kept with its rarity unconfirmed, not merged into the Rare one (BH-01)
  assert.equal(ygo['WCPP|WCPP-EN009|Reprint||0'], 'WCPP|WCPP-EN009|||0');
  const dm = JSON.parse(fs.readFileSync('data/dbsm/aliases.json', 'utf8'));
  assert.equal(dm['BT24|BT0-043|Uncommon||0'], 'BT24|BT24-043|Uncommon||0');
  assert.equal(fw['FB11|FB11-113|R|Great Ape|0'], 'FB11|FB11-113|R||0');
});

test('demo backend: a listing on the old key counts for the new printing', async () => {
  const { BH, store } = loadBackend(() => ({ data: [] }), { demo: true });
  store.set('bh-demo-db', JSON.stringify({ seq: 5, users: [{ id: 's1', username: 'seller1' }], wishlist: [], orders: [],
    listings: [{ id: 1, seller_id: 's1', game: 'dbsfw', card_key: OLD, card_name: 'Contingency Plan', condition: 'NM', language: 'EN', price: 3, quantity: 2, status: 'active', accepts_offers: true }] }));
  BH.setAliases('dbsfw', { [OLD]: NEW });
  assert.equal((await BH.cardListings('dbsfw', NEW)).length, 1);
  same(await BH.offerSummary('dbsfw', [NEW]), { [NEW]: { min: 3, offers: 1, copies: 2, ao: 1 } });
  same(await BH.offerIndex('dbsfw'), { [NEW]: { min: 3, offers: 1, copies: 2, ao: 1 } });
});

test('supabase backend: old keys are asked for and folded into the new one', async () => {
  const { BH, log } = loadBackend(req => {
    if (req.rpc === 'offer_summary') return { data: [{ card_key: OLD, min_price: '2', offers: 1, copies: 1, offerable: 1 }, { card_key: NEW, min_price: '4', offers: 2, copies: 3, offerable: 0 }] };
    return { data: [] };
  });
  await BH.init(() => { });
  BH.setAliases('dbsfw', { [OLD]: NEW });
  same(await BH.offerSummary('dbsfw', [NEW]), { [NEW]: { min: 2, offers: 3, copies: 4, ao: 1 } });
  assert.deepEqual([...log.find(r => r.rpc === 'offer_summary').args.p_keys], [NEW, OLD]);
  await BH.cardListings('dbsfw', NEW);
  const inOp = log.find(r => r.table === 'listings').ops.find(o => o[0] === 'in');
  assert.deepEqual([...inOp[2]], [NEW, OLD]);
});
