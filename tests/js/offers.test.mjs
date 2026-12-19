// BH-11: the "For sale" / "Accepts offers" filters must see every matching card.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const { filter, createIndex } = createRequire(import.meta.url)('../../js/offers.js');

// 5,000 matching records; only the one at position 4,500 has an available listing
const N = 5000, HIT = 4500;
const keys = Array.from({ length: N }, (_, i) => `DRGN|DRGN-EN${String(i).padStart(4, '0')}|Common`);
const idx = keys.map((_, i) => i), keyOf = i => keys[i];

test('a listing at position 4,500 of 5,000 matches is found', async () => {
  const fetches = [];
  const ix = createIndex(async g => { fetches.push(g); return { [keys[HIT]]: { min: 1.5, offers: 1, copies: 1, ao: 1 } } });
  await ix.load('yugioh');
  assert.deepEqual(filter(idx, keyOf, ix.get('yugioh'), false), [HIT]);
  assert.deepEqual(filter(idx, keyOf, ix.get('yugioh'), true), [HIT]);
  assert.equal(fetches.length, 1, 'one request for the whole game, not one per 300 cards');
});

test('"Accepts offers" leaves out listings that refuse price offers', async () => {
  const ix = createIndex(async () => ({ [keys[10]]: { min: 1, offers: 1, copies: 1, ao: 0 }, [keys[HIT]]: { min: 1, offers: 2, copies: 2, ao: 1 } }));
  await ix.load('yugioh');
  assert.deepEqual(filter(idx, keyOf, ix.get('yugioh'), false), [10, HIT]);
  assert.deepEqual(filter(idx, keyOf, ix.get('yugioh'), true), [HIT]);
});

test('a failed lookup is not cached as "no offers"', async () => {
  let fail = true;
  const ix = createIndex(async () => { if (fail) throw new Error('HTTP 503'); return { [keys[HIT]]: { min: 1, offers: 1, copies: 1, ao: 1 } } });
  await assert.rejects(ix.load('yugioh'), /503/);
  assert.equal(ix.get('yugioh'), undefined, 'no index after a failure');
  assert.match(ix.error('yugioh').message, /503/);
  fail = false; ix.clearError('yugioh');
  await ix.load('yugioh');
  assert.equal(ix.error('yugioh'), null);
  assert.deepEqual(filter(idx, keyOf, ix.get('yugioh'), false), [HIT]);
});

test('a stale answer cannot overwrite a newer one', async () => {
  const answers = [];
  const ix = createIndex(() => new Promise(res => answers.push(res)));
  const first = ix.load('yugioh');
  ix.invalidate();                       // a listing changed while the first lookup was running
  const second = ix.load('yugioh');
  await new Promise(r => setImmediate(r)); // both requests are now on their way
  assert.equal(answers.length, 2);
  answers[1]({ [keys[HIT]]: { min: 2, offers: 1, copies: 1, ao: 1 } });
  await second;
  answers[0]({ [keys[1]]: { min: 9, offers: 1, copies: 1, ao: 1 } }); // the old, slower answer arrives last
  await first;
  assert.deepEqual([...ix.get('yugioh').keys()], [keys[HIT]]);
});

test('concurrent loads share one request, and the index expires', async () => {
  let calls = 0, t = 0;
  const ix = createIndex(async () => { calls++; return {} }, 60e3, () => t);
  await Promise.all([ix.load('yugioh'), ix.load('yugioh'), ix.load('yugioh')]);
  assert.equal(calls, 1);
  assert.ok(ix.get('yugioh'));
  t = 61e3; assert.equal(ix.get('yugioh'), undefined, 'older than a minute: fetched again');
});
