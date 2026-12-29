// A purchase carries the price the buyer saw, so the database can refuse it when the seller has raised it since.
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadBackend } from './load_backend.mjs';

test('buying sends the price the buyer saw', async () => {
  const { BH, log } = loadBackend(req => req.rpc === 'buy_cart' ? { data: { order_ids: [7], shipping: 0 } } : { data: req.table === 'orders' ? { id: 7 } : [] });
  await BH.init(() => { });
  await BH.buy(5, 2, 1.5);
  await BH.buyCart([{ listing_id: 6, qty: 1, price: 3 }, { listing_id: 8, qty: 1 }]);
  const sent = JSON.parse(JSON.stringify(log.filter(r => r.rpc === 'buy_cart').map(r => r.args.p_items)));
  assert.deepEqual(sent, [[{ listing_id: 5, qty: 2, price: 1.5 }], [{ listing_id: 6, qty: 1, price: 3 }, { listing_id: 8, qty: 1 }]]);
});
