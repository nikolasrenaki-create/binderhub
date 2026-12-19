/* Which printings are for sale: the "For sale" and "Accepts offers" search filters (QA audit BH-11).
   The filters must consider every matching card, so they use one index of all printings of a game that have an
   active listing (BH.offerIndex), not per-card lookups for the first few thousand results.
   - A failed lookup is never kept, so it cannot pass for "no offers"; the caller shows the error instead.
   - Only the newest request for a game may store its answer, so an older, slower one cannot overwrite it.
   Plain functions with no page dependencies, so tests can load this file directly. */
(function (root) {
  // the matching cards (indexes into the catalogue) that have an offer; with acceptsOffers, only those taking price offers
  function filter(idx, keyOf, index, acceptsOffers) {
    const get = index instanceof Map ? k => index.get(k) : k => index[k];
    return idx.filter(i => { const o = get(keyOf(i)); return !!o && (!acceptsOffers || o.ao == null || o.ao > 0) });
  }

  // fetcher(game) -> Promise<{card_key: {min, offers, copies, ao}}>; kept for ttl milliseconds
  function createIndex(fetcher, ttl, now) {
    ttl = ttl || 60e3; now = now || (() => Date.now());
    const S = {};
    const st = g => S[g] || (S[g] = { seq: 0, map: null, t: 0, p: null, err: null });
    return {
      // the index while it is fresh, else undefined
      get(g) { const s = S[g]; return s && s.map && now() - s.t < ttl ? s.map : undefined },
      // the error of the last lookup, while no newer lookup is running or has succeeded
      error(g) { const s = S[g]; return s && !s.p ? s.err : null },
      loading(g) { return !!(S[g] && S[g].p) },
      load(g) {
        const s = st(g); if (s.p) return s.p;
        const seq = ++s.seq; s.err = null;
        const p = Promise.resolve().then(() => fetcher(g)).then(r => {
          if (seq === s.seq) { s.map = new Map(Object.entries(r || {})); s.t = now() }
          return s.map;
        }, e => { if (seq === s.seq) s.err = e; throw e }).finally(() => { if (s.p === p) s.p = null });
        s.p = p; return p;
      },
      // the visitor asks again: forget the last error so the next check fetches afresh
      clearError(g) { if (S[g]) S[g].err = null },
      // after a listing changes: forget every index, and ignore answers to lookups already running
      invalidate() { for (const g in S) { S[g].seq++; S[g].map = null; S[g].p = null; S[g].err = null } },
    };
  }

  const api = { filter, createIndex };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.BHOffers = api;
})(typeof window !== 'undefined' ? window : globalThis);
